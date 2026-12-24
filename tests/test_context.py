import os

import pytest

from asamblea.engine.context import git_commit, is_secret_file, scan_folder, scan_folders


def paths(files):
    return [f.path for f in files]


def test_reads_text_files_in_order(project_folder):
    assert paths(scan_folder(project_folder)) == ["DECISIONS.md", "app.py"]


def test_skips_secret_files(tmp_path):
    for name in [".env", "server.pem", "id_ed25519", "credentials.json", "app.py", ".env.example"]:
        (tmp_path / name).write_text("x = 1\n")
    assert paths(scan_folder(tmp_path)) == [".env.example", "app.py"]


@pytest.mark.parametrize("name", [".ENV", "prod.key", "my_secrets.yaml", "data.sqlite3"])
def test_secret_names(name):
    assert is_secret_file(name)


def test_skips_binaries_big_files_and_tool_folders(tmp_path):
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\x00\x00")
    (tmp_path / "big.txt").write_text("a" * 300_000)
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "lib.js").write_text("x")
    (tmp_path / "ok.py").write_text("print('hola')\n")
    assert paths(scan_folder(tmp_path)) == ["ok.py"]


@pytest.mark.skipif(os.name == "nt", reason="symlinks need admin rights on Windows")
def test_never_follows_symlinks_out_of_the_folder(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.txt").write_text("secreto")
    inside = tmp_path / "project"
    inside.mkdir()
    (inside / "main.py").write_text("pass\n")
    (inside / "link.txt").symlink_to(outside / "private.txt")
    (inside / "linked_dir").symlink_to(outside, target_is_directory=True)
    assert paths(scan_folder(inside)) == ["main.py"]


def test_ignore_patterns(project_folder):
    assert paths(scan_folder(project_folder, ["*.md"])) == ["app.py"]


def test_several_folders_get_a_prefix(tmp_path):
    for name in ("front", "back"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "main.py").write_text("pass\n")
    assert paths(scan_folders([tmp_path / "front", tmp_path / "back"])) == [
        "front/main.py", "back/main.py",
    ]


def test_git_commit_is_read_without_running_git(tmp_path):
    git = tmp_path / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n")
    commit = "a" * 40
    (git / "refs" / "heads" / "main").write_text(commit + "\n")
    assert git_commit(tmp_path) == commit
    assert git_commit(tmp_path / "nothing") is None


def test_git_commit_never_reads_outside_git_or_returns_a_file(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("b" * 40 + "\n")
    git = tmp_path / "repo" / ".git"
    git.mkdir(parents=True)
    # HEAD pointing outside .git is not followed, even at something shaped like a commit.
    (git / "HEAD").write_text("ref: ../../secret.txt\n")
    assert git_commit(tmp_path / "repo") is None
    # A ref that is a link out of .git is not followed either.
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "refs" / "heads" / "main").symlink_to(secret)
    (git / "HEAD").write_text("ref: refs/heads/main\n")
    assert git_commit(tmp_path / "repo") is None
    # And what is not a commit id never comes out.
    (git / "HEAD").write_text("not a commit\n")
    assert git_commit(tmp_path / "repo") is None


def test_folders_with_the_same_name_do_not_collide(tmp_path):
    for parent in ("front", "back"):
        (tmp_path / parent / "app").mkdir(parents=True)
        (tmp_path / parent / "app" / "main.py").write_text("pass\n")
    files = scan_folders([tmp_path / "front" / "app", tmp_path / "back" / "app"])
    assert paths(files) == ["app/main.py", "app-2/main.py"]


@pytest.mark.parametrize(
    "name", [".env.local", "prod.env", "key.p8", "putty.ppk", "my-service-account.json", ".mcp.json"]
)
def test_more_secret_names(name):
    assert is_secret_file(name)


def test_a_private_key_is_left_out_whatever_its_name(tmp_path):
    (tmp_path / "notes.txt").write_text("-----BEGIN OPENSSH " + "PRIVATE KEY-----\nabc\n")
    (tmp_path / "app.py").write_text("x = 1\n")
    assert paths(scan_folder(tmp_path)) == ["app.py"]


def test_folders_of_credentials_and_of_the_assistant_are_never_read(tmp_path):
    for folder in (".ssh", ".aws", ".claude"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "config").write_text("x\n")
    (tmp_path / "app.py").write_text("x = 1\n")
    assert paths(scan_folder(tmp_path)) == ["app.py"]


def test_files_with_keys_or_tokens_are_withheld_and_named(tmp_path):
    from asamblea.engine.context import scan_folder

    key = "-----BEGIN OPENSSH " + "PRIVATE KEY-----"
    (tmp_path / "app.py").write_text("LIMIT = 5\n")
    (tmp_path / "notas.md").write_text("x\n" * 9000 + key + "\nabc\n")  # far past the first 8 KB
    (tmp_path / "deploy.sh").write_text("export AWS_ACCESS_KEY_ID=AKIA" + "ABCDEFGHIJKLMNOP\n")
    (tmp_path / "ci.yml").write_text("token: ghp_" + "a1B2" * 9 + "\n")
    (tmp_path / "client.py").write_text('KEY = "sk-ant-' + "api03-" + "x9" * 20 + '"\n')
    (tmp_path / ".env").write_text("A=1\n")

    withheld: list[str] = []
    found = [f.path for f in scan_folder(tmp_path, withheld=withheld)]
    assert found == ["app.py"]
    assert sorted(withheld) == [".env", "ci.yml", "client.py", "deploy.sh", "notas.md"]


def test_text_that_only_talks_about_tokens_is_still_read(tmp_path):
    from asamblea.engine.context import scan_folder

    (tmp_path / "README.md").write_text(
        "Pon tu clave (empieza por sk-ant-...) en el entorno.\n"
        "Las claves de AWS empiezan por AKIA y las de GitHub por ghp_.\n"
        "AKIAVALUE no es una clave; github_pat_ tampoco. ghp_corto tampoco.\n"
        "Una clave privada empieza por BEGIN y PRIVATE KEY.\n"
    )
    withheld: list[str] = []
    assert [f.path for f in scan_folder(tmp_path, withheld=withheld)] == ["README.md"]
    assert withheld == []


def test_text_files_that_cannot_be_read_are_named_but_binaries_are_not(tmp_path):
    from asamblea.engine import context
    from asamblea.engine.context import scan_folder

    (tmp_path / "app.py").write_text("LIMIT = 5\n")
    (tmp_path / "viejo.py").write_bytes("# código en latin-1: año\n".encode("latin-1"))
    (tmp_path / "volcado.sql").write_text("INSERT INTO t VALUES (1);\n" * (context.MAX_FILE_BYTES // 20))
    (tmp_path / "foto.png").write_bytes(b"\x89PNG\x00\x00" * 10)
    (tmp_path / "video.bin").write_bytes(b"\x00" * (context.MAX_FILE_BYTES + 10))

    unread: list[str] = []
    assert [f.path for f in scan_folder(tmp_path, unread=unread)] == ["app.py"]
    assert sorted(unread) == ["viejo.py", "volcado.sql"]
