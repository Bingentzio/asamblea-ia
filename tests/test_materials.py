import pytest

from asamblea.engine.materials import file_kind, reads_file


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("README.md", "docs"),
        ("docs/architecture/decisions.txt", "docs"),
        ("src/app/web/static/js/main.js", "frontend"),
        ("src/app/web/static/css/app.css", "frontend"),
        ("server/routes.ts", "backend"),
        ("src/app/engine/runner.py", "backend"),
        ("db/migrations/0001_base.sql", "backend"),
        ("android/app/src/Main.kt", "frontend"),
        ("tests/test_runner.py", "tests"),
        ("src/components/Button.test.tsx", "tests"),
        ("Dockerfile", "config"),
        ("docker-compose.prod.yml", "config"),
        (".github/workflows/tests.yml", "config"),
        ("infra/main.tf", "config"),
        ("scripts/deploy.sh", "config"),
        ("pyproject.toml", "config"),
        ("requirements.txt", "config"),
        ("logo.svg", "other"),
        ("data/sample.csv", "other"),
    ],
)
def test_files_are_classified_by_name_and_folder(path, kind):
    assert file_kind(path) == kind


def test_a_profile_reads_only_its_kinds_unless_it_reads_all():
    assert reads_file(["backend", "tests"], "tests/test_api.py")
    assert not reads_file(["backend"], "web/app.js")
    assert reads_file(["all"], "logo.svg")
    assert not reads_file([], "README.md")
    assert not reads_file(["structure"], "README.md")
