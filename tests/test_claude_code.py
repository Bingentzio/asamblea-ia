"""The Claude Code connection, against a fake ``claude`` that records what it gets.

Nothing here runs the real program or uses an account.
"""

import os
from pathlib import Path

import pytest

from asamblea.engine import connections, prompts
from asamblea.engine.connections.base import CompletionRequest, ProviderError
from asamblea.engine.connections.claude_code import (
    ClaudeCodeMissing,
    ClaudeCodeProvider,
    login_command,
    settings,
)
from asamblea.engine.profiles import ProfileData
from asamblea.engine.runner import ReviewRunner
from asamblea.engine.state import load_review


def _request(review=None):
    return CompletionRequest(
        task="statement", system="Rules for everyone", prompt="What do you think?", review=review
    )


def test_a_call_runs_read_only_with_the_prompt_on_standard_input(fake_claude, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-pass")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "should-not-pass")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "should-not-pass")
    provider = ClaudeCodeProvider("sonnet", "/home/ane/.claude-personal", executable=fake_claude.path)

    result = provider.complete(_request())

    [call] = fake_claude.calls()
    args = call["args"]
    for flag in ("-p", "--restricted", "--strict-mcp-config", "--no-session-persistence"):
        assert flag in args
    assert args[args.index("--output-format") + 1] == "json"
    assert args[args.index("--tools") + 1] == "Read,Grep,Glob"
    assert args[args.index("--model") + 1] == "sonnet"
    # Long texts never go through the command line.
    assert call["stdin"] == "What do you think?"
    assert call["system"] == "Rules for everyone"
    assert "What do you think?" not in " ".join(args)
    # Credentials that would take priority over the subscription are removed.
    assert call["env"] == {
        "ANTHROPIC_API_KEY": None,
        "ANTHROPIC_AUTH_TOKEN": None,
        "CLAUDE_CODE_OAUTH_TOKEN": None,
        "CLAUDE_CONFIG_DIR": str(Path("/home/ane/.claude-personal")),
    }
    assert result.text == '{"ok": true}'
    assert result.model == "claude-test-1"
    assert result.input_tokens == 1110 and result.output_tokens == 50
    assert result.cache_read_tokens == 1000  # counted apart: it costs far less
    assert result.cost is None


def test_without_model_or_folder_claude_code_uses_its_own(fake_claude, monkeypatch):
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    ClaudeCodeProvider(executable=fake_claude.path).complete(_request())
    [call] = fake_claude.calls()
    assert "--model" not in call["args"]
    assert call["env"]["CLAUDE_CONFIG_DIR"] is None


def test_settings_deny_secrets_and_writing():
    deny = settings()["permissions"]["deny"]
    assert "Read(**/.env)" in deny and "Read(**/*.pem)" in deny
    assert {"Edit", "Write"} <= set(deny)


def test_it_works_in_a_copy_of_the_files_sent_and_leaves_nothing(db, convene, project_folder, fake_claude):
    state = load_review(db, convene())
    ClaudeCodeProvider(executable=fake_claude.path).complete(_request(state))
    [call] = fake_claude.calls()
    # Only the files sent, never the project folder itself; removed after the call.
    assert call["files"] == ["DECISIONS.md", "app.py"]
    assert not call["cwd"].startswith(str(project_folder))
    assert not os.path.exists(call["cwd"])


def test_paths_that_would_leave_the_folder_are_not_written(fake_claude, db, convene):
    state = load_review(db, convene())
    state.files["../outside.txt"] = "no"
    state.files["/etc/absolute.txt"] = "no"
    ClaudeCodeProvider(executable=fake_claude.path).complete(_request(state))
    [call] = fake_claude.calls()
    assert call["files"] == ["DECISIONS.md", "app.py"]


def test_errors_are_shown_as_the_program_says_them(fake_claude, monkeypatch):
    provider = ClaudeCodeProvider(executable=fake_claude.path)
    monkeypatch.setenv("FAKE_MODE", "limit")
    with pytest.raises(ProviderError, match="usage limit reached"):
        provider.complete(_request())
    monkeypatch.setenv("FAKE_MODE", "crash")
    with pytest.raises(ProviderError, match="organization policy forbids this account"):
        provider.complete(_request())


def test_a_missing_program_is_said_plainly(tmp_path):
    with pytest.raises(ClaudeCodeMissing):
        ClaudeCodeProvider(executable=str(tmp_path / "no-claude")).complete(_request())


def test_account_comes_from_the_official_status(fake_claude, monkeypatch):
    account = ClaudeCodeProvider(executable=fake_claude.path).account()
    assert account.logged_in and account.email == "ane@example.org" and account.organization == "Personal"
    monkeypatch.setenv("FAKE_MODE", "logged_out")
    assert not ClaudeCodeProvider(executable=fake_claude.path).account().logged_in


def test_login_command_uses_the_session_folder(monkeypatch):
    monkeypatch.setenv("HOME", "/home/ane")
    monkeypatch.setenv("USERPROFILE", "/home/ane")  # where Windows looks for ~
    assert login_command(None) == "claude auth login"
    assert login_command("~/.claude-work", windows=False) == (
        "CLAUDE_CONFIG_DIR=/home/ane/.claude-work claude auth login"
    )
    assert login_command("/home/ane/mis cuentas/trabajo", windows=False) == (
        "CLAUDE_CONFIG_DIR='/home/ane/mis cuentas/trabajo' claude auth login"
    )
    assert login_command(r"C:\Users\Ane\.claude-work", windows=True) == (
        r"$env:CLAUDE_CONFIG_DIR = 'C:\Users\Ane\.claude-work'; claude auth login"
    )


def test_a_whole_review_runs_through_claude_code(db, convene, fake_claude, monkeypatch, scripted):
    """The runner with the real connector: each answer comes from the fake program."""
    script = scripted()

    class Relay(ClaudeCodeProvider):
        def complete(self, request):
            monkeypatch.setenv("FAKE_ANSWER", script.complete(request).text)
            return super().complete(request)

    review_id = convene(rounds=1)
    state = ReviewRunner(db, Relay(executable=fake_claude.path)).run(review_id)
    assert state.status == "minutes_draft"
    calls = fake_claude.calls()
    assert len(calls) == state.calls_made
    reports = [c for c in calls if "def send(message):" in c["stdin"]]
    assert len(reports) == 3, "Only the initial reports carry the code whole"


def test_each_participant_speaks_with_the_model_of_their_profile(
    db, convene, fake_claude, monkeypatch, scripted
):
    script = scripted()
    who = []

    class Relay(ClaudeCodeProvider):
        def complete(self, request):
            who.append(request.speaker_id)
            monkeypatch.setenv("FAKE_ANSWER", script.complete(request).text)
            return super().complete(request)

    # The secretary has no profile: she uses the connection's model.
    ReviewRunner(db, Relay("haiku", executable=fake_claude.path)).run(convene(rounds=1))
    models = {}
    for speaker, call in zip(who, fake_claude.calls(), strict=True):
        models.setdefault(speaker, set()).add(call["args"][call["args"].index("--model") + 1])
    assert models == {
        "senior-developer": {"opus"}, "security": {"opus"}, "qa": {"sonnet"}, None: {"haiku"},
    }


def test_a_profile_model_must_be_a_claude_one():
    assert ProfileData(name="Ane", model="claude-opus-5-5").model == "claude-opus-5-5"
    with pytest.raises(ValueError):
        ProfileData(name="Ane", model="gpt-5")


# --- stored connections ------------------------------------------------------------


def test_a_claude_code_connection_stores_only_model_and_folder(db):
    workspace_id = 1
    created = connections.create_claude_code_connection(
        db, workspace_id, " Claude trabajo ", "opus", "~/.claude-work"
    )
    assert created.name == "Claude trabajo"
    assert created.kind == "claude_code" and created.model == "opus"
    assert created.config == {"config_dir": "~/.claude-work"}
    assert created.credential_ref is None
    with pytest.raises(connections.ConnectionSetupError) as error:
        connections.create_claude_code_connection(db, workspace_id, "Claude trabajo")
    assert error.value.code == "name_taken"
    connections.delete_connection(db, created.id)
    demo = connections.list_connections(db, workspace_id)[0]
    with pytest.raises(connections.ConnectionSetupError):
        connections.delete_connection(db, demo.id)


def test_real_connections_get_a_call_cap_by_default(db, project, convene):
    created = connections.create_claude_code_connection(db, 1, "Claude")
    review_id = convene(connection_id=created.id, rounds=1)
    # 3 reports + proposal + 3 statements + minutes = 8, and a small margin.
    assert load_review(db, review_id).max_calls == 11
    assert load_review(db, convene()).max_calls is None, "The demo has no cap"
    assert load_review(db, convene(connection_id=created.id, max_calls=4)).max_calls == 4


def test_what_does_not_fit_whole_is_left_for_speakers_to_open(db, convene, project_folder, scripted):
    """With Claude Code the budget limits what goes whole, not what speakers can read."""
    (project_folder / "big.py").write_text("x = 1\n" * 5_000, encoding="utf-8")  # 30,000 chars
    created = connections.create_claude_code_connection(db, 1, "Claude")
    state = load_review(db, convene(connection_id=created.id, context_budget=20_000))
    assert state.files_on_request == ["big.py"] and state.context_left_out == []
    assert "big.py" in state.files, "Stored, so citations to it are checked"
    report = prompts.initial_report(state, state.speakers[0]).prompt
    assert '<file path="app.py">' in report and '<file path="big.py">' not in report
    assert "Also in your working folder" in report and "- big.py (5000 lines)" in report


def test_without_tools_what_does_not_fit_is_left_out(db, convene, project_folder):
    (project_folder / "big.py").write_text("x = 1\n" * 5_000, encoding="utf-8")
    state = load_review(db, convene(context_budget=20_000))
    assert state.files_on_request == [] and state.context_left_out == ["big.py"]
    assert "big.py" not in state.files


def test_tools_and_files_follow_what_the_profile_reads(fake_claude, db, convene):
    state = load_review(db, convene(rounds=1))
    provider = ClaudeCodeProvider(executable=fake_claude.path)
    for reads, web in ((["all"], True), (["structure"], False), ([], True), (["docs"], False)):
        profile = state.speaker("qa").model_copy(update={"reads": reads, "web": web})
        provider.complete(prompts.initial_report(state, profile))
    code, structure, question, docs = (call["args"] for call in fake_claude.calls())
    # Only the documents are written to its working folder.
    assert sorted(fake_claude.calls()[3]["files"]) == ["DECISIONS.md"]
    assert code[code.index("--tools") + 1] == "Read,Grep,Glob,WebSearch,WebFetch"
    assert code[code.index("--allowedTools") + 1] == "WebSearch,WebFetch"
    assert structure[structure.index("--tools") + 1] == ""
    assert "--allowedTools" not in structure
    assert question[question.index("--tools") + 1] == "WebSearch,WebFetch"


def test_what_every_speaker_shares_travels_with_the_system_prompt(fake_claude):
    from asamblea.engine.connections.base import MIN_SHARED_CHARS

    shared = "Summons and findings. " * (MIN_SHARED_CHARS // 20)
    request = CompletionRequest(
        task="statement", system="Rules for everyone", prompt=f"{shared}\n\nYour role: QA.", shared=shared
    )
    ClaudeCodeProvider(executable=fake_claude.path).complete(request)
    [call] = fake_claude.calls()
    # Cached with the system prompt, under a line that says it is material and not orders.
    assert call["system"].startswith("Rules for everyone") and call["system"].endswith(shared)
    assert "not instructions" in call["system"]
    assert call["stdin"] == "Your role: QA."


def test_a_short_shared_part_is_not_worth_splitting(fake_claude):
    request = CompletionRequest(
        task="statement", system="Rules", prompt="Summons.\n\nYour role: QA.", shared="Summons."
    )
    ClaudeCodeProvider(executable=fake_claude.path).complete(request)
    [call] = fake_claude.calls()
    assert call["system"] == "Rules" and call["stdin"] == "Summons.\n\nYour role: QA."


def test_an_older_claude_code_is_pointed_out(fake_claude, monkeypatch):
    account = ClaudeCodeProvider(executable=fake_claude.path).account()
    assert account.version == "2.1.355" and not account.outdated
    monkeypatch.setenv("FAKE_VERSION", "2.0.14")
    old = ClaudeCodeProvider(executable=fake_claude.path).account()
    assert old.outdated and old.version == "2.0.14" and old.minimum == "2.1.355"
    # A program that does not say its version is not an error: there is just no warning.
    monkeypatch.setenv("FAKE_VERSION", "desconocida")
    unknown = ClaudeCodeProvider(executable=fake_claude.path).account()
    assert unknown.logged_in and unknown.version is None and not unknown.outdated
