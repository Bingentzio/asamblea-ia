"""What goes in each prompt: the code whole once, cited fragments in the rounds."""

from asamblea.engine import prompts
from asamblea.engine.runner import ReviewRunner
from asamblea.engine.state import load_review

CITE_SLEEP = {
    "evidence": [{"basis": "code", "path": "app.py", "line": 8, "quote": "time.sleep(2 ** attempt)"}],
}


def _requests(db, convene, scripted, overrides=None):
    provider = scripted(overrides)
    review_id = convene()
    ReviewRunner(db, provider).run(review_id)
    return review_id, provider.requests


def test_the_code_goes_whole_only_in_the_initial_reports(db, convene, scripted):
    _, requests = _requests(db, convene, scripted)
    reports = [r for r in requests if r.task == "initial_report"]
    statements = [r for r in requests if r.task == "statement"]
    assert reports and statements
    assert all("def send(message):" in r.prompt for r in reports)
    for r in statements:
        assert "def send(message):" not in r.prompt
        assert "- app.py (9 lines)" in r.prompt
    # In the rounds each one is reminded only of its own files: the senior reads everything,
    # security reads code and configuration, not the documents.
    senior = next(r for r in statements if r.speaker_id == "senior-developer")
    security = next(r for r in statements if r.speaker_id == "security")
    assert "- DECISIONS.md (9 lines)" in senior.prompt
    assert "- DECISIONS.md (9 lines)" not in security.prompt


def test_rounds_get_the_fragments_the_debate_cited(db, convene, scripted):
    review_id, requests = _requests(
        db, convene, scripted, {("initial_report", "security", 0): CITE_SLEEP}
    )
    first_round = [r for r in requests if r.task == "statement" and r.round == 1]
    for r in first_round:
        assert '<fragment path="app.py">' in r.prompt
        # The cited line, with a few lines around it and their numbers.
        assert "    8          time.sleep(2 ** attempt)" in r.prompt
        assert "    5  " in r.prompt
        assert "MAX_RETRIES = 5" not in r.prompt.split("<fragment")[1].split("</fragment>")[0]
    state = load_review(db, review_id)
    assert prompts.cited_ranges(state) == {"app.py": [(5, 9)]}


def test_fragments_that_overlap_are_merged_and_the_budget_is_kept(db, convene, scripted):
    other = {"evidence": [{"basis": "code", "path": "app.py", "line": 7, "quote": "for attempt in range"}]}
    review_id, _ = _requests(
        db, convene, scripted,
        {("initial_report", "security", 0): CITE_SLEEP, ("initial_report", "qa", 0): other},
    )
    state = load_review(db, review_id)
    assert prompts.cited_ranges(state) == {"app.py": [(4, 9)]}
    assert prompts.cited_ranges(state, budget=10) == {}


def test_what_is_the_same_for_everyone_goes_first(db, convene, scripted):
    _, requests = _requests(db, convene, scripted)
    reports = [r for r in requests if r.task == "initial_report"]
    # One system prompt for every speaker, so a provider can cache it.
    assert len({r.system for r in reports}) == 1
    # The prompts differ only from the material on (each reads its own kinds of file),
    # and the material goes before the role, so those who read the same share more.
    first = reports[0].prompt
    for r in reports:
        material = r.prompt.index("Files you read")
        assert r.prompt[:material] == first[: first.index("Files you read")]
        assert r.prompt.index("def send(message):") < r.prompt.index("Your role.")


def test_each_review_type_asks_for_what_it_promises(db, convene, scripted):
    """The goal, what a stance means and what the proposal is, per kind of review."""
    from asamblea.engine import reviews

    seen = {}
    every_type = ("validate_decision", "code_review", "assess_idea", "explore_options")
    for review_type in every_type:
        provider = scripted(None)
        agenda = [reviews.AgendaItemInput(title="Reintentos", description="Reintentamos tres veces.")]
        review_id = convene(review_type=review_type, agenda=agenda)
        ReviewRunner(db, provider).run(review_id)
        by_task = {}
        for r in provider.requests:
            by_task.setdefault(r.task, r)
        seen[review_type] = by_task
        assert prompts.REVIEW_GOALS[review_type] in by_task["initial_report"].prompt
        assert prompts.STANCE_MEANING[review_type] in by_task["initial_report"].prompt

    # Validating a decision: the decision itself is the proposal; the call only lists findings.
    assert "proposal" not in seen["validate_decision"] and "findings" in seen["validate_decision"]
    for review_type in ("code_review", "assess_idea", "explore_options"):
        assert prompts.PROPOSAL_FOCUS[review_type] in seen[review_type]["proposal"].prompt
    # An idea is never put to a plain yes or no: what is voted is the cheapest test.
    assert "not a yes or no to the idea" in seen["assess_idea"]["proposal"].prompt
    assert '"idea"' in seen["assess_idea"]["minutes"].prompt
    assert '"idea"' not in seen["code_review"]["minutes"].prompt
    # Exploring options: each brings its own, and the minutes compare them.
    assert "propose one or two concrete options" in seen["explore_options"]["initial_report"].prompt
    assert '"options"' in seen["explore_options"]["minutes"].prompt
    assert '"options"' not in seen["assess_idea"]["minutes"].prompt


def test_each_profile_reads_only_its_material(db, convene):
    state = load_review(db, convene(rounds=1))
    qa = state.speaker("qa")
    code_file = next(p for p in state.files if not p.endswith(".md"))
    line = state.files[code_file].splitlines()[0]

    deep = prompts.initial_report(state, qa)
    assert line in deep.prompt and deep.read_files and not deep.web

    structure = prompts.initial_report(state, qa.model_copy(update={"reads": ["structure"]}))
    assert code_file in structure.prompt and line not in structure.prompt
    assert not structure.read_files

    docs = prompts.initial_report(state, qa.model_copy(update={"reads": ["docs"]}))
    assert line not in docs.prompt and docs.read_files
    assert all(path.endswith(".md") for path in docs.visible_files)

    question = prompts.initial_report(state, qa.model_copy(update={"reads": [], "web": True}))
    assert code_file not in question.prompt and question.web
    assert "search the internet" in question.prompt
    assert "code and documents sent" not in question.prompt
    # It searches with its own focus, a few times, and only in its report.
    focused = qa.model_copy(update={"reads": [], "web": True, "web_focus": "precios de los SMS"})
    assert "Search for: precios de los SMS" in prompts.initial_report(state, focused).prompt
    assert "at most 3 searches" in prompts.initial_report(state, focused).prompt
    # Each one comes with its own question to answer; without one, nothing is said about it.
    assert f"Your assignment, the question you are here to answer: {qa.assignment}" in docs.prompt
    plain = prompts.initial_report(state, qa.model_copy(update={"assignment": ""}))
    assert "Your assignment" not in plain.prompt
    assert f"What you do not accept: {qa.red_line}" in docs.prompt
    assert "What you do not accept" not in prompts.initial_report(
        state, qa.model_copy(update={"red_line": ""})
    ).prompt
    assert not prompts.statement(state, focused, 1).web


def test_exploring_keeps_the_favourite_out_of_the_text_that_is_debated():
    # The debate rewrites the proposal and ends in preferences: a favourite in it goes stale.
    assert "Do not say in this text which one looks best" in prompts.PROPOSAL_FOCUS["explore_options"]


def test_a_round_prompt_starts_with_what_every_speaker_gets_the_same(db, convene, scripted):
    _, requests = _requests(db, convene, scripted)
    last = max(r.round for r in requests if r.task == "statement")
    final = [r for r in requests if r.task == "statement" and r.round == last]
    assert len(final) > 1
    # The last round is blind: everyone reads the same, so the shared part is one text.
    assert len({r.shared for r in final}) == 1
    for request in final:
        assert request.shared and request.prompt.startswith(request.shared)
        own = request.prompt[len(request.shared) :]
        assert "Your role." in own and "Your role." not in request.shared
