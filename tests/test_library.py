import os
import time

import pytest

from asamblea.engine import library, workspaces
from asamblea.engine.db import connect, transaction
from asamblea.engine.library import LibraryError, ProjectLibrary

NOTIFICATIONS = """# Notificaciones

Cómo avisamos a los socios.

## Correo

Los recordatorios se envían por correo electrónico tres días antes del vencimiento.

## Mensajes de texto

No enviamos SMS: cuestan dinero y piden guardar el teléfono de cada socio.
"""

LOANS = """# Préstamos

Un préstamo dura tres semanas y se puede renovar una vez.
"""


@pytest.fixture
def docs(tmp_path):
    folder = tmp_path / "vault"
    folder.mkdir()
    (folder / "notificaciones.md").write_text(NOTIFICATIONS, encoding="utf-8")
    (folder / "prestamos.md").write_text(LOANS, encoding="utf-8")
    # Never indexed: tool folders, temporary files, secrets, other kinds of file.
    (folder / ".obsidian").mkdir()
    (folder / ".obsidian" / "workspace.md").write_text("# Ajustes\nnotificaciones", encoding="utf-8")
    (folder / "~$borrador.md").write_text("notificaciones", encoding="utf-8")
    (folder / "secret.md").write_text("notificaciones", encoding="utf-8")
    (folder / "foto.png").write_bytes(b"\x89PNG")
    return folder


@pytest.fixture
def shelf(db, docs):
    workspace = workspaces.list_workspaces(db)[0]
    created = library.create_library(db, workspace.id, "Biblioteca de barrio")
    return library.add_folder(db, created.id, docs)


def _touch_later(path, text):
    """Write and make sure the date changes, as an editor would."""
    path.write_text(text, encoding="utf-8")
    later = time.time() + 5
    os.utime(path, (later, later))


def test_a_folder_is_indexed_without_keeping_the_text(db, shelf):
    assert shelf.documents == 2
    titles = {d.title for d in library.list_documents(db, shelf.id)}
    assert titles == {"Notificaciones", "Préstamos"}
    # The index has the words, never the text: FTS5 without content.
    sql = db.execute("SELECT sql FROM sqlite_master WHERE name = 'library_fragment_index'").fetchone()[0]
    assert "content = ''" in sql
    assert db.execute("SELECT body FROM library_fragment_index LIMIT 1").fetchone()[0] is None


def test_documents_are_cut_by_sections(db, shelf):
    pieces = library.cut(NOTIFICATIONS)
    assert [p.heading for p in pieces] == ["Notificaciones", "Notificaciones > Correo",
                                           "Notificaciones > Mensajes de texto"]
    assert pieces[2].start == 9


def test_a_search_finds_the_fragment_and_reads_it_from_the_file(db, shelf, project):
    library.set_project_libraries(db, project.id, [ProjectLibrary(library_id=shelf.id, name="", whole=True,
                                                                  document_ids=[])])
    found = library.search(db, project.id, "¿Enviamos los recordatorios por SMS al teléfono?", 10_000)
    assert found and found[0].heading == "Notificaciones > Mensajes de texto"
    assert "No enviamos SMS" in found[0].text
    assert found[0].path == "Biblioteca de barrio/notificaciones.md"
    # Without accents and with other endings: «telefonos» finds «teléfono».
    assert library.search(db, project.id, "telefonos", 10_000)


def test_a_changed_file_is_indexed_again_and_never_sent_stale(db, shelf, project, docs):
    library.set_project_libraries(db, project.id, [ProjectLibrary(library_id=shelf.id, name="", whole=True,
                                                                  document_ids=[])])
    _touch_later(docs / "prestamos.md", "# Préstamos\n\nAhora un préstamo dura cuatro semanas.\n")
    # Changed after the last check: the search notices, indexes it again and sends the new text.
    found = library.search(db, project.id, "cuánto dura un préstamo semanas", 10_000)
    assert all("tres semanas" not in f.text for f in found)
    report = library.sync_library(db, shelf.id)
    assert report.updated + report.unchanged == 2
    found = library.search(db, project.id, "cuánto dura un préstamo semanas", 10_000)
    assert any("cuatro semanas" in f.text for f in found)


def test_a_moved_file_keeps_its_index_and_its_mark_and_a_deleted_one_leaves(db, shelf, docs):
    loans = next(d for d in library.list_documents(db, shelf.id) if d.title == "Préstamos")
    library.set_obsolete(db, loans.id, True)
    (docs / "archivo").mkdir()
    (docs / "prestamos.md").rename(docs / "archivo" / "prestamos-2025.md")
    (docs / "notificaciones.md").unlink()
    report = library.sync_library(db, shelf.id)
    assert (report.moved, report.removed) == (1, 1)
    [moved] = library.list_documents(db, shelf.id)
    assert (moved.id, moved.path, moved.obsolete) == (loans.id, "archivo/prestamos-2025.md", True)


def test_an_unchanged_file_is_not_opened(db, shelf, docs, monkeypatch):
    opened = []
    real = library._read
    monkeypatch.setattr(library, "_read", lambda path: opened.append(path) or real(path))
    report = library.sync_library(db, shelf.id)
    assert report.unchanged == 2 and opened == []


def test_obsolete_and_unchosen_documents_are_not_sent(db, shelf, project):
    notes = next(d for d in library.list_documents(db, shelf.id) if d.title == "Notificaciones")
    loans = next(d for d in library.list_documents(db, shelf.id) if d.title == "Préstamos")
    # Only one document of the library.
    library.set_project_libraries(db, project.id, [ProjectLibrary(library_id=shelf.id, name="", whole=False,
                                                                  document_ids=[loans.id])])
    assert library.search(db, project.id, "SMS teléfono socios", 10_000) == []
    library.set_project_libraries(db, project.id, [ProjectLibrary(library_id=shelf.id, name="", whole=True,
                                                                  document_ids=[])])
    library.set_obsolete(db, notes.id, True)
    assert library.search(db, project.id, "SMS teléfono socios", 10_000) == []
    # Unticked when convening.
    library.set_obsolete(db, notes.id, False)
    assert library.search(db, project.id, "SMS teléfono socios", 10_000, excluded=[notes.id]) == []


def test_removing_a_folder_or_a_library_never_touches_the_files(db, shelf, docs):
    library.remove_folder(db, shelf.id, str(docs.resolve()))
    assert library.get_library(db, shelf.id).documents == 0
    library.delete_library(db, shelf.id)
    assert (docs / "notificaciones.md").read_text(encoding="utf-8") == NOTIFICATIONS


def test_a_folder_is_in_one_library_only(db, shelf, docs):
    other = library.create_library(db, shelf.workspace_id, "Otra")
    with pytest.raises(LibraryError, match="folder_in_other_library"):
        library.add_folder(db, other.id, docs)
    with pytest.raises(LibraryError, match="name_taken"):
        library.create_library(db, shelf.workspace_id, "Otra")


def test_a_linked_folder_that_is_gone_keeps_its_index(db, shelf, docs, tmp_path):
    docs.rename(tmp_path / "desenchufado")
    report = library.sync_library(db, shelf.id)
    assert report.missing_folders and library.get_library(db, shelf.id).documents == 2


def test_the_index_is_rebuilt_when_dead_rows_pile_up(db, shelf, docs, monkeypatch):
    monkeypatch.setattr(library, "REBUILD_AFTER_DEAD_ROWS", 0)
    _touch_later(docs / "prestamos.md", "# Préstamos\n\nOtro texto.\n")
    library.sync_library(db, shelf.id)
    assert library._dead_rows(db) == 0


def test_sent_fragments_keep_their_line_numbers():
    fragment = library.Fragment(document_id=1, library="B", path="B/a.md", start_line=3, end_line=4,
                                heading="", text="tres\ncuatro")
    [(path, content, ranges)] = library.as_review_files([fragment])
    assert content.splitlines()[2:4] == ["tres", "cuatro"] and ranges == [[3, 4]]


def test_a_review_gets_the_matching_fragments_with_their_lines(db, shelf, project, convene):
    from asamblea.engine.citations import check_evidence
    from asamblea.engine.prompts import initial_report
    from asamblea.engine.schemas import Evidence
    from asamblea.engine.state import load_review

    library.set_project_libraries(db, project.id, [ProjectLibrary(library_id=shelf.id, name="", whole=True,
                                                                  document_ids=[])])
    review_id = convene(question="¿Mandamos los avisos por SMS al teléfono de cada socio?",
                        speaker_ids=["senior-developer", "end-user", "architect"])
    state = load_review(db, review_id)
    path = "bibliotecas/Biblioteca de barrio/notificaciones.md"
    assert state.file_fragments[path]
    # Whoever reads documents gets the piece, with the line numbers of the file.
    senior = initial_report(state, state.speaker("senior-developer")).prompt
    assert "   11  No enviamos SMS" in senior and "Préstamos" not in senior
    # Whoever reads only the question does not.
    assert "No enviamos SMS" not in initial_report(state, state.speaker("end-user")).prompt
    # A citation of it is checked against what was sent that day.
    quote = Evidence(basis="document", path=path, line=11, quote="No enviamos SMS")
    assert check_evidence(quote, state.files).status == "verified"


def test_a_review_without_readers_of_documents_does_not_search(db, shelf, project, convene, monkeypatch):
    library.set_project_libraries(db, project.id, [ProjectLibrary(library_id=shelf.id, name="", whole=True,
                                                                  document_ids=[])])
    monkeypatch.setattr(library, "search", lambda *a, **k: pytest.fail("searched"))
    convene(speaker_ids=["end-user", "alternatives"], review_type="assess_idea")


def test_two_readmes_of_one_library_are_two_files_in_the_review():
    one = library.Fragment(document_id=1, library="B", path="B/README.md", start_line=1, end_line=1,
                           heading="", text="uno")
    two = library.Fragment(document_id=2, library="B", path="B/README.md", start_line=2, end_line=2,
                           heading="", text="dos")
    files = library.as_review_files([one, two])
    assert [f[0] for f in files] == ["B/README.md", "B/README (2).md"]
    assert files[1][1].splitlines()[1] == "dos" and files[1][2] == [[2, 2]]


def test_deleted_words_never_stay_on_a_new_fragment(db, shelf, project, docs):
    library.set_project_libraries(db, project.id, [ProjectLibrary(library_id=shelf.id, name="", whole=True,
                                                                  document_ids=[])])
    _touch_later(docs / "prestamos.md", "# Préstamos\n\nUna pera distinta.\n")
    library.sync_library(db, shelf.id)
    # The old words («semanas») are gone from the index, not attached to the new fragment.
    assert library.search(db, project.id, "semanas renovar", 10_000) == []
    assert library.search(db, project.id, "pera", 10_000)


def test_identical_files_deleted_together_all_leave(db, shelf, docs):
    (docs / "x.md").write_text("# Igual\n", encoding="utf-8")
    (docs / "y.md").write_text("# Igual\n", encoding="utf-8")
    library.sync_library(db, shelf.id)
    (docs / "x.md").unlink()
    (docs / "y.md").unlink()
    library.sync_library(db, shelf.id)
    assert {d.path for d in library.list_documents(db, shelf.id)} == {"notificaciones.md", "prestamos.md"}


def test_a_document_changed_just_before_convening_is_indexed_again_and_sent(db, shelf, project, docs):
    library.set_project_libraries(db, project.id, [ProjectLibrary(library_id=shelf.id, name="", whole=True,
                                                                  document_ids=[])])
    # Changed without the date moving: only the checksum tells, when the fragment is read.
    stat = (docs / "notificaciones.md").stat()
    text = NOTIFICATIONS.replace("Cómo avisamos a los socios.", "Cómo avisamos ahora.")
    (docs / "notificaciones.md").write_text(text, encoding="utf-8")
    os.utime(docs / "notificaciones.md", (stat.st_atime, stat.st_mtime))
    found = library.search(db, project.id, "No enviamos SMS teléfono", 10_000)
    assert any("No enviamos SMS" in f.text for f in found)


@pytest.mark.parametrize("action", [library.sync_library, lambda conn, _: library.rebuild_index(conn)])
def test_a_slow_folder_does_not_lock_the_database(db, tmp_path, docs, shelf, monkeypatch, action):
    """Reading files happens before the write lock: others can write meanwhile."""
    _touch_later(docs / "prestamos.md", LOANS + "\nOtra línea.\n")
    other = connect(tmp_path / "test.db")
    other.execute("PRAGMA busy_timeout = 0")
    read, reads = library._read, []

    def read_while_someone_writes(path):
        with transaction(other):
            reads.append(path)
        return read(path)

    monkeypatch.setattr(library, "_read", read_while_someone_writes)
    action(db, shelf.id)
    other.close()
    assert reads


def test_two_syncs_at_once_index_a_document_once(db, tmp_path, docs, shelf, monkeypatch):
    (docs / "nuevo.md").write_text("# Nuevo\n\nHorario de verano.\n", encoding="utf-8")
    other = connect(tmp_path / "test.db")
    read = library._read

    def read_while_another_syncs(path):
        monkeypatch.setattr(library, "_read", read)
        library.sync_library(other, shelf.id)
        return read(path)

    monkeypatch.setattr(library, "_read", read_while_another_syncs)
    report = library.sync_library(db, shelf.id)
    other.close()
    assert (report.added, report.unchanged) == (0, 3)
    assert len(library.list_documents(db, shelf.id)) == 3


def test_a_folder_removed_while_it_is_read_is_not_indexed(db, tmp_path, docs, shelf, monkeypatch):
    (docs / "nuevo.md").write_text("# Nuevo\n", encoding="utf-8")
    other = connect(tmp_path / "test.db")
    read = library._read

    def read_while_removed(path):
        monkeypatch.setattr(library, "_read", read)
        library.remove_folder(other, shelf.id, str(docs.resolve()))
        return read(path)

    monkeypatch.setattr(library, "_read", read_while_removed)
    library.sync_library(db, shelf.id)
    other.close()
    assert library.list_documents(db, shelf.id) == []


def test_a_document_with_a_key_in_it_is_never_indexed_nor_sent(db, shelf, project, docs):
    library.set_project_libraries(db, project.id, [ProjectLibrary(library_id=shelf.id, name="", whole=True,
                                                                  document_ids=[])])
    key = "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIB\n"
    note = "# Servidor\n\nAcceso al servidor de préstamos.\n\n" + key
    (docs / "servidor.md").write_text(note, encoding="utf-8")
    library.sync_library(db, shelf.id)
    assert "Servidor" not in {d.title for d in library.list_documents(db, shelf.id)}

    # A key pasted later into a document already indexed: its text is not sent either.
    _touch_later(docs / "prestamos.md", LOANS + "\n" + key)
    found = library.search(db, project.id, "cuánto dura un préstamo semanas", 10_000)
    assert all("PRIVATE KEY" not in f.text and "tres semanas" not in f.text for f in found)
