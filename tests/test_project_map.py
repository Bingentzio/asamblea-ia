"""The map of the code sent: worked out by reading, never by running anything."""

from asamblea.engine import project_map
from asamblea.engine.runner import ReviewRunner

FILES = {
    "app/__init__.py": "",
    "app/db.py": "def connect():\n    return None\n",
    "app/mail.py": (
        "def send(to):\n    return to\n\n\ndef due_reminders():\n    return []  # TODO: time zone\n"
    ),
    "app/bookings.py": (
        "from app import mail\nfrom app.db import connect\n\n\n"
        "def create_booking(slot):\n    connect()\n    mail.send(slot)\n"
    ),
    "static/calendar.js": "import { draw } from './grid.js';\nexport function refresh() { draw(); }\n",
    "static/grid.js": "export const draw = () => 1;\n",
    "tests/test_bookings.py": (
        "from app.bookings import create_booking\n\n\ndef test_it():\n    create_booking(1)\n"
    ),
    "README.md": "# Notes\n",
}


def test_it_finds_what_imports_what_in_python_and_javascript():
    found = project_map.build(FILES)
    assert found.imports["app/bookings.py"] == ["app/mail.py", "app/db.py"]
    assert found.imports["static/calendar.js"] == ["static/grid.js"]
    assert found.imports["tests/test_bookings.py"] == ["app/bookings.py"]


def test_it_lists_what_no_test_names():
    found = project_map.build(FILES)
    assert found.test_files == ["tests/test_bookings.py"]
    # No name of these files appears in a test, nor the module itself.
    assert set(found.untested_files) == {"app/db.py", "app/mail.py", "static/calendar.js", "static/grid.js"}
    assert "app/bookings.py" not in found.untested_files
    assert found.todos == {"app/mail.py": 1}


def test_without_tests_it_says_so_instead_of_listing_everything():
    files = {path: text for path, text in FILES.items() if not path.startswith("tests/")}
    found = project_map.build(files)
    assert found.untested == [] and found.untested_files == []
    assert "No test files were sent" in project_map.render(found)


def test_code_is_parsed_and_never_run(tmp_path):
    marker = tmp_path / "ran"
    files = {"evil.py": f"open({str(marker)!r}, 'w').write('x')\n\n\ndef f():\n    pass\n"}
    found = project_map.build(files)
    assert [d.name for d in found.definitions] == ["f"]
    assert not marker.exists()


def test_a_file_that_does_not_parse_is_left_out_not_fatal():
    found = project_map.build({"broken.py": "def (:\n", "ok.py": "def fine():\n    pass\n"})
    assert found.skipped == ["broken.py"]
    assert [d.name for d in found.definitions] == ["fine"]


def test_documents_alone_give_no_map():
    assert project_map.render(project_map.build({"README.md": "# Notes\n"})) == ""


def test_the_reader_of_a_large_project_gets_the_map(db, convene, scripted, project_folder):
    for n in range(project_map.MIN_CODE_FILES):
        (project_folder / f"module_{n}.py").write_text(f"def work_{n}():\n    return {n}\n", encoding="utf-8")
    provider = scripted()
    ReviewRunner(db, provider).run(convene(deep_reading=True))
    [request] = provider.requests
    assert "Project map, worked out by the app without AI" in request.prompt
    assert "No test files were sent" in request.prompt


def test_a_small_project_sent_whole_gets_no_map(db, convene, scripted):
    """It is read at a glance: the map would only add tokens."""
    provider = scripted()
    ReviewRunner(db, provider).run(convene(deep_reading=True))
    [request] = provider.requests
    assert "Project map" not in request.prompt
