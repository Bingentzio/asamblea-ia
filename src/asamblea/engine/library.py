"""Libraries: Markdown and text documents on a topic, in folders the app only links.

* The folder is the source and is edited outside the app; nothing is copied in.
* The index keeps no text: per fragment, only its words (FTS5 ``content=''``) and
  where it is (document, lines and checksum). The text is read from the file when
  it is used, after checking that the fragment has not changed.
* Folders are checked by themselves, with no "refresh" button: when the app opens,
  when the library is shown and before convening. A file whose date and size are
  the same is not opened; otherwise its checksum decides whether it is indexed
  again. A deleted file leaves the index; a moved or renamed one is recognised by
  its checksum and keeps its index and its "obsolete" mark.
* Removing a folder or a library only undoes the link and its index: the files are
  never touched.
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from asamblea.engine.context import SKIPPED_DIRS, holds_secret, walk_files
from asamblea.engine.db import transaction, utc_now
from asamblea.engine.errors import NotFound, UserError

DOCUMENT_SUFFIXES = (".md", ".markdown", ".txt")
# Folders of tools that keep notes (Obsidian) or deleted files, on top of the usual ones.
LIBRARY_SKIPPED_DIRS = SKIPPED_DIRS | {".obsidian", ".trash", ".Trash", ".stfolder", ".stversions"}
MAX_DOCUMENT_BYTES = 2_000_000
# A section longer than this is cut into pieces, so a search brings what matters.
MAX_FRAGMENT_LINES = 40
# Index rows left by deleted fragments before the index is rebuilt from the files.
REBUILD_AFTER_DEAD_ROWS = 5_000

_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_WORD = re.compile(r"[^\W\d_]{4,}", re.UNICODE)
_TEMPORARY = re.compile(r"(^~\$|^\.~lock|~$|\.swp$|\.swx$|\.tmp$|^\.#)")
# Words too common to tell documents apart, in Spanish and English.
_STOPWORDS = frozenset(
    """
    para como pero porque cuando donde desde hasta sobre entre este esta estos estas
    ese esa esos esas aquel cada todo toda todos todas otro otra otros otras mismo
    misma muy más menos también tiene tienen hace hacer puede pueden debe deben sería
    será son está están estar ser fue han hay qué cuál quién cómo dónde cuándo sin con
    del los las una unos unas sus nos nuestro nuestra vamos queremos bien algo nada
    with that this from have what which when where would could should there their
    them they then than these those will your about into only also just more most
    some such very does been being were
    """.split()
)


class LibraryError(UserError):
    """Something the person can fix: a name in use, a folder that does not exist..."""
    area = "library"


class Library(BaseModel):
    id: int
    workspace_id: int
    name: str
    description: str
    folders: list[str]
    documents: int


class LibraryDocument(BaseModel):
    id: int
    library_id: int
    folder: str
    path: str
    title: str
    modified: str  # the file's date, ISO
    size: int
    obsolete: bool


@dataclass(frozen=True)
class Fragment:
    document_id: int
    library: str
    path: str  # shown to the speakers: "<library>/<path in its folder>"
    start_line: int
    end_line: int
    heading: str
    text: str


@dataclass(frozen=True)
class _Piece:
    start: int  # 1-based, inclusive
    end: int
    heading: str


# --- libraries and their folders -------------------------------------------------------


def _library(conn: sqlite3.Connection, row: sqlite3.Row) -> Library:
    folders = [
        r["path"]
        for r in conn.execute(
            "SELECT path FROM library_folder WHERE library_id = ? ORDER BY path", (row["id"],)
        )
    ]
    count = conn.execute(
        "SELECT COUNT(*) FROM library_document d JOIN library_folder f ON f.id = d.folder_id"
        " WHERE f.library_id = ?",
        (row["id"],),
    ).fetchone()[0]
    return Library(
        id=row["id"],
        workspace_id=row["workspace_id"],
        name=row["name"],
        description=row["description"],
        folders=folders,
        documents=count,
    )


def list_libraries(conn: sqlite3.Connection, workspace_id: int) -> list[Library]:
    rows = conn.execute(
        "SELECT * FROM library WHERE workspace_id = ? ORDER BY name COLLATE NOCASE", (workspace_id,)
    ).fetchall()
    return [_library(conn, r) for r in rows]


def get_library(conn: sqlite3.Connection, library_id: int) -> Library:
    row = conn.execute("SELECT * FROM library WHERE id = ?", (library_id,)).fetchone()
    if row is None:
        raise NotFound(library_id)
    return _library(conn, row)


def _check_name(conn: sqlite3.Connection, workspace_id: int, name: str, library_id: int | None) -> str:
    name = name.strip()
    if not name:
        raise LibraryError("name_required")
    taken = conn.execute(
        "SELECT id FROM library WHERE workspace_id = ? AND name = ? AND id IS NOT ?",
        (workspace_id, name, library_id),
    ).fetchone()
    if taken:
        raise LibraryError("name_taken", name)
    return name


def create_library(conn: sqlite3.Connection, workspace_id: int, name: str, description: str = "") -> Library:
    with transaction(conn):
        name = _check_name(conn, workspace_id, name, None)
        library_id = conn.execute(
            "INSERT INTO library (workspace_id, name, description, created_at) VALUES (?, ?, ?, ?)",
            (workspace_id, name, description.strip(), utc_now()),
        ).lastrowid
    return get_library(conn, library_id)


def update_library(conn: sqlite3.Connection, library_id: int, name: str, description: str) -> Library:
    library = get_library(conn, library_id)
    with transaction(conn):
        name = _check_name(conn, library.workspace_id, name, library_id)
        conn.execute(
            "UPDATE library SET name = ?, description = ? WHERE id = ?",
            (name, description.strip(), library_id),
        )
    return get_library(conn, library_id)


def delete_library(conn: sqlite3.Connection, library_id: int) -> None:
    """Undo the library and its index. The files in its folders are not touched."""
    get_library(conn, library_id)
    with transaction(conn):
        _forget_fragments(
            conn,
            "SELECT d.id FROM library_document d JOIN library_folder f"
            " ON f.id = d.folder_id WHERE f.library_id = ?",
            (library_id,),
        )
        conn.execute("DELETE FROM library WHERE id = ?", (library_id,))


def add_folder(conn: sqlite3.Connection, library_id: int, folder: str | Path) -> Library:
    """Link a folder. A folder is in one library only, within a workspace."""
    library = get_library(conn, library_id)
    path = Path(folder).expanduser()
    if not path.is_dir():
        raise LibraryError("folder_missing", str(folder))
    resolved = str(path.resolve())
    owner = conn.execute(
        "SELECT l.name FROM library_folder f JOIN library l ON l.id = f.library_id"
        " WHERE f.path = ? AND l.workspace_id = ?",
        (resolved, library.workspace_id),
    ).fetchone()
    if owner:
        raise LibraryError("folder_in_other_library", owner["name"])
    with transaction(conn):
        conn.execute(
            "INSERT INTO library_folder (library_id, path, created_at) VALUES (?, ?, ?)",
            (library_id, resolved, utc_now()),
        )
    sync_library(conn, library_id)
    return get_library(conn, library_id)


def remove_folder(conn: sqlite3.Connection, library_id: int, folder: str) -> Library:
    """Undo the link and its index. The folder and its files are not touched."""
    row = conn.execute(
        "SELECT id FROM library_folder WHERE library_id = ? AND path = ?", (library_id, folder)
    ).fetchone()
    if row is None:
        raise NotFound(folder)
    with transaction(conn):
        _forget_fragments(conn, "SELECT id FROM library_document WHERE folder_id = ?", (row["id"],))
        conn.execute("DELETE FROM library_folder WHERE id = ?", (row["id"],))
    return get_library(conn, library_id)


# --- documents ---------------------------------------------------------------------------


def _document(row: sqlite3.Row) -> LibraryDocument:
    from datetime import UTC, datetime

    return LibraryDocument(
        id=row["id"],
        library_id=row["library_id"],
        folder=row["folder"],
        path=row["path"],
        title=row["title"] or Path(row["path"]).stem,
        modified=datetime.fromtimestamp(row["mtime"], UTC).isoformat(timespec="seconds"),
        size=row["size"],
        obsolete=bool(row["obsolete"]),
    )


_DOCUMENTS = (
    "SELECT d.*, f.library_id, f.path AS folder FROM library_document d"
    " JOIN library_folder f ON f.id = d.folder_id"
)


def list_documents(conn: sqlite3.Connection, library_id: int) -> list[LibraryDocument]:
    rows = conn.execute(f"{_DOCUMENTS} WHERE f.library_id = ? ORDER BY f.path, d.path", (library_id,))
    return [_document(r) for r in rows]


def set_obsolete(conn: sqlite3.Connection, document_id: int, obsolete: bool) -> LibraryDocument:
    with transaction(conn):
        changed = conn.execute(
            "UPDATE library_document SET obsolete = ? WHERE id = ?", (int(obsolete), document_id)
        ).rowcount
    if not changed:
        raise NotFound(document_id)
    return _document(conn.execute(f"{_DOCUMENTS} WHERE d.id = ?", (document_id,)).fetchone())


# --- reading and cutting a document --------------------------------------------------------


def _is_document(path: Path) -> bool:
    name = path.name
    return (
        path.suffix.lower() in DOCUMENT_SUFFIXES
        and not name.startswith(".")
        and not _TEMPORARY.search(name)
    )


def _walk(root: Path) -> Iterator[Path]:
    """Documents under ``root``: no tool folders, no links, no secrets, nothing outside it."""
    return (path for path in walk_files(root, LIBRARY_SKIPPED_DIRS) if _is_document(path))


def _read(path: Path) -> str | None:
    try:
        if not path.is_file() or path.stat().st_size > MAX_DOCUMENT_BYTES:
            return None
        data = path.read_bytes()
        # A note with a key pasted in it is never indexed nor sent, like a project file.
        return None if holds_secret(data) else data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def cut(text: str) -> list[_Piece]:
    """Sections by Markdown headings; long ones in pieces. Lines are 1-based."""
    lines = text.splitlines()
    starts: list[tuple[int, str]] = [(1, "")]
    trail: list[str] = []
    for number, line in enumerate(lines, start=1):
        match = _HEADING.match(line)
        if match:
            level, title = len(match.group(1)), match.group(2)
            trail = [*trail[: level - 1], title]
            starts.append((number, " > ".join(t for t in trail if t)))
    pieces: list[_Piece] = []
    for index, (start, heading) in enumerate(starts):
        end = starts[index + 1][0] - 1 if index + 1 < len(starts) else len(lines)
        for first in range(start, end + 1, MAX_FRAGMENT_LINES):
            last = min(end, first + MAX_FRAGMENT_LINES - 1)
            if any(lines[n - 1].strip() for n in range(first, last + 1)):
                pieces.append(_Piece(first, last, heading))
    return pieces


def _piece_text(lines: list[str], piece: _Piece) -> str:
    return "\n".join(lines[piece.start - 1 : piece.end])


def _title(text: str, path: str) -> str:
    for line in text.splitlines():
        match = _HEADING.match(line)
        if match and len(match.group(1)) == 1:
            return match.group(2)[:200]
    return Path(path).stem


# --- the index ------------------------------------------------------------------------------


def _forget_fragments(conn: sqlite3.Connection, documents_query: str, params: tuple) -> None:
    """Drop the fragments of some documents. Their index rows stay behind, unreachable."""
    conn.execute(f"DELETE FROM library_fragment WHERE document_id IN ({documents_query})", params)


def _index(conn: sqlite3.Connection, document_id: int, text: str) -> None:
    lines = text.splitlines()
    for piece in cut(text):
        body = _piece_text(lines, piece)
        fragment_id = conn.execute(
            "INSERT INTO library_fragment (document_id, start_line, end_line, heading, sha256)"
            " VALUES (?, ?, ?, ?, ?)",
            (document_id, piece.start, piece.end, piece.heading, _sha(body)),
        ).lastrowid
        conn.execute(
            "INSERT INTO library_fragment_index (rowid, body) VALUES (?, ?)",
            (fragment_id, f"{piece.heading}\n{body}"),
        )


def _dead_rows(conn: sqlite3.Connection) -> int:
    indexed = conn.execute("SELECT COUNT(*) FROM library_fragment_index").fetchone()[0]
    live = conn.execute("SELECT COUNT(*) FROM library_fragment").fetchone()[0]
    return indexed - live


def rebuild_index(conn: sqlite3.Connection) -> None:
    """Index every document again from its file, leaving no stale rows."""
    query = (
        "SELECT d.id, d.path, f.path AS folder FROM library_document d"
        " JOIN library_folder f ON f.id = d.folder_id"
    )

    def read(row: sqlite3.Row) -> str | None:
        return _read(Path(row["folder"]) / row["path"])

    # Read before locking the database: the folders may be slow.
    texts = {row["id"]: read(row) for row in conn.execute(query).fetchall()}
    with transaction(conn):
        conn.execute("INSERT INTO library_fragment_index (library_fragment_index) VALUES ('delete-all')")
        conn.execute("DELETE FROM library_fragment")
        for row in conn.execute(query).fetchall():
            # One indexed by another request meanwhile was not read yet.
            text = texts[row["id"]] if row["id"] in texts else read(row)
            if text is not None:
                _index(conn, row["id"], text)


@dataclass
class SyncReport:
    added: int = 0
    updated: int = 0
    moved: int = 0
    removed: int = 0
    unchanged: int = 0
    missing_folders: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Found:
    """A document seen in a folder; ``text`` is None if its date and size had not changed."""

    path: str
    stat: os.stat_result
    text: str | None


def _known(conn: sqlite3.Connection, folder_id: int) -> dict[str, sqlite3.Row]:
    rows = conn.execute("SELECT * FROM library_document WHERE folder_id = ?", (folder_id,))
    return {r["path"]: r for r in rows}


def _same_stat(row: sqlite3.Row | None, stat: os.stat_result) -> bool:
    return row is not None and row["mtime"] == stat.st_mtime and row["size"] == stat.st_size


def _scan(conn: sqlite3.Connection, folder_id: int, root: Path) -> list[_Found]:
    """Read what is new in a folder. It may be slow (a network disk, a Windows folder
    seen from WSL), so it runs outside any transaction."""
    known = _known(conn, folder_id)
    found: list[_Found] = []
    for path in _walk(root):
        relative = path.relative_to(root).as_posix()
        try:
            stat = path.stat()
        except OSError:
            continue  # Gone since it was listed.
        if _same_stat(known.get(relative), stat):
            found.append(_Found(relative, stat, None))
            continue
        text = _read(path)
        # A known document that cannot be read right now (being saved, locked, too big for
        # a moment) is still there: it keeps its index and its marks, and is read next time.
        if text is not None or relative in known:
            found.append(_Found(relative, stat, text))
    return found


def _sync_folder(
    conn: sqlite3.Connection, folder_id: int, found: list[_Found], report: SyncReport
) -> None:
    """Bring the index up to date with a scan. Reads no files: it holds the write lock."""
    known = _known(conn, folder_id)  # Again: another request may have indexed meanwhile.
    fresh = _update_known(conn, known, found, report)
    seen = {document.path for document in found}
    # Documents gone from their place, by text: several may share it (two empty notes).
    vanished: dict[str, list[sqlite3.Row]] = {}
    for path, row in known.items():
        if path not in seen:
            vanished.setdefault(row["sha256"], []).append(row)
    _add_or_move(conn, folder_id, fresh, vanished, report)
    for row in (r for rows in vanished.values() for r in rows):
        _forget_fragments(conn, "SELECT ?", (row["id"],))
        conn.execute("DELETE FROM library_document WHERE id = ?", (row["id"],))
        report.removed += 1


def _update_known(
    conn: sqlite3.Connection, known: dict[str, sqlite3.Row], found: list[_Found], report: SyncReport
) -> list[_Found]:
    """Reindex the documents already known whose text changed. Returns the ones at a path
    not seen before, which are new or were moved."""
    fresh: list[_Found] = []
    for document in found:
        relative, stat, text = document.path, document.stat, document.text
        row = known.get(relative)
        if text is None or _same_stat(row, stat):
            report.unchanged += 1
            continue
        if row is None:
            fresh.append(document)
            continue
        checksum = _sha(text)
        if row["sha256"] == checksum:
            conn.execute(
                "UPDATE library_document SET mtime = ?, size = ? WHERE id = ?",
                (stat.st_mtime, stat.st_size, row["id"]),
            )
            report.unchanged += 1
            continue
        _forget_fragments(conn, "SELECT ?", (row["id"],))
        conn.execute(
            "UPDATE library_document SET title = ?, mtime = ?, size = ?, sha256 = ?, indexed_at = ?"
            " WHERE id = ?",
            (_title(text, relative), stat.st_mtime, stat.st_size, checksum, utc_now(), row["id"]),
        )
        _index(conn, row["id"], text)
        report.updated += 1
    return fresh


def _add_or_move(
    conn: sqlite3.Connection,
    folder_id: int,
    fresh: list[_Found],
    vanished: dict[str, list[sqlite3.Row]],
    report: SyncReport,
) -> None:
    """Documents at a new path: one whose text vanished from another path was moved or
    renamed, and keeps its row; the rest are indexed as new. A matched row leaves
    ``vanished``, so what stays there is really gone."""
    for document in fresh:
        relative, stat, text = document.path, document.stat, document.text
        checksum = _sha(text)
        same_text = vanished.get(checksum)
        moved = same_text.pop() if same_text else None
        if moved is not None:
            # Same text, so its index and its marks still hold.
            conn.execute(
                "UPDATE library_document SET path = ?, mtime = ?, size = ? WHERE id = ?",
                (relative, stat.st_mtime, stat.st_size, moved["id"]),
            )
            report.moved += 1
            continue
        document_id = conn.execute(
            "INSERT INTO library_document (folder_id, path, title, mtime, size, sha256, indexed_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (folder_id, relative, _title(text, relative), stat.st_mtime, stat.st_size, checksum, utc_now()),
        ).lastrowid
        _index(conn, document_id, text)
        report.added += 1


def sync_folders(conn: sqlite3.Connection, folder_rows: Iterable[sqlite3.Row]) -> SyncReport:
    report = SyncReport()
    missing: list[str] = []
    scans: list[tuple[int, list[_Found]]] = []
    for row in folder_rows:
        root = Path(row["path"])
        if not root.is_dir():
            # A folder that is gone (an unplugged disk) keeps its index until it is back.
            missing.append(row["path"])
            continue
        scans.append((row["id"], _scan(conn, row["id"], root.resolve())))
    with transaction(conn):
        for folder_id, found in scans:
            # The person may have removed the folder while it was being read.
            if conn.execute("SELECT 1 FROM library_folder WHERE id = ?", (folder_id,)).fetchone():
                _sync_folder(conn, folder_id, found, report)
    report.missing_folders = tuple(missing)
    if _dead_rows(conn) > REBUILD_AFTER_DEAD_ROWS:
        rebuild_index(conn)
    return report


def sync_library(conn: sqlite3.Connection, library_id: int) -> SyncReport:
    folders = conn.execute(
        "SELECT id, path FROM library_folder WHERE library_id = ?", (library_id,)
    ).fetchall()
    return sync_folders(conn, folders)


def sync_workspace(conn: sqlite3.Connection, workspace_id: int) -> SyncReport:
    folders = conn.execute(
        "SELECT f.id, f.path FROM library_folder f JOIN library l ON l.id = f.library_id"
        " WHERE l.workspace_id = ?",
        (workspace_id,),
    ).fetchall()
    return sync_folders(conn, folders)


# --- what a project uses -----------------------------------------------------------------


class ProjectLibrary(BaseModel):
    library_id: int
    name: str = ""
    whole: bool = True
    document_ids: list[int] = []  # the chosen ones, when not whole


def project_libraries(conn: sqlite3.Connection, project_id: int) -> list[ProjectLibrary]:
    rows = conn.execute(
        "SELECT pl.library_id, pl.whole, l.name FROM project_library pl"
        " JOIN library l ON l.id = pl.library_id"
        " WHERE pl.project_id = ? ORDER BY l.name COLLATE NOCASE",
        (project_id,),
    ).fetchall()
    out = []
    for row in rows:
        chosen = [
            r[0]
            for r in conn.execute(
                "SELECT pd.document_id FROM project_library_document pd"
                " JOIN library_document d ON d.id = pd.document_id"
                " JOIN library_folder f ON f.id = d.folder_id WHERE pd.project_id = ? AND f.library_id = ?"
                " ORDER BY pd.document_id",
                (project_id, row["library_id"]),
            )
        ]
        out.append(
            ProjectLibrary(
                library_id=row["library_id"], name=row["name"], whole=bool(row["whole"]), document_ids=chosen
            )
        )
    return out


def set_project_libraries(conn: sqlite3.Connection, project_id: int, choices: list[ProjectLibrary]) -> None:
    """Link libraries to a project: whole (later documents come in by themselves) or some documents."""
    workspace_id = conn.execute("SELECT workspace_id FROM project WHERE id = ?", (project_id,)).fetchone()
    if workspace_id is None:
        raise NotFound(project_id)
    with transaction(conn):
        conn.execute("DELETE FROM project_library WHERE project_id = ?", (project_id,))
        conn.execute("DELETE FROM project_library_document WHERE project_id = ?", (project_id,))
        for choice in choices:
            library = conn.execute(
                "SELECT id FROM library WHERE id = ? AND workspace_id = ?",
                (choice.library_id, workspace_id[0]),
            ).fetchone()
            if library is None:
                raise LibraryError("library_missing", str(choice.library_id))
            conn.execute(
                "INSERT INTO project_library (project_id, library_id, whole) VALUES (?, ?, ?)",
                (project_id, choice.library_id, int(choice.whole)),
            )
            if not choice.whole:
                for document_id in choice.document_ids:
                    belongs = conn.execute(
                        "SELECT 1 FROM library_document d JOIN library_folder f ON f.id = d.folder_id"
                        " WHERE d.id = ? AND f.library_id = ?",
                        (document_id, choice.library_id),
                    ).fetchone()
                    if belongs:
                        conn.execute(
                            "INSERT OR IGNORE INTO project_library_document (project_id, document_id)"
                            " VALUES (?, ?)",
                            (project_id, document_id),
                        )


def project_documents(conn: sqlite3.Connection, project_id: int) -> list[LibraryDocument]:
    """Every library document the project uses, obsolete ones included (they are marked)."""
    rows = conn.execute(
        f"{_DOCUMENTS} JOIN project_library pl ON pl.library_id = f.library_id AND pl.project_id = ?"
        " WHERE pl.whole = 1"
        " OR d.id IN (SELECT document_id FROM project_library_document WHERE project_id = ?)"
        " ORDER BY f.library_id, d.path",
        (project_id, project_id),
    )
    return [_document(r) for r in rows]


def sync_project(conn: sqlite3.Connection, project_id: int) -> SyncReport:
    folders = conn.execute(
        "SELECT DISTINCT f.id, f.path FROM library_folder f"
        " JOIN project_library pl ON pl.library_id = f.library_id"
        " WHERE pl.project_id = ?",
        (project_id,),
    ).fetchall()
    return sync_folders(conn, folders)


# --- searching ---------------------------------------------------------------------------------


def search_terms(text: str, limit: int = 40) -> list[str]:
    """The words worth looking for in ``text``: no short or common ones, no repeats."""
    seen: list[str] = []
    for word in _WORD.findall(text.casefold()):
        if word not in _STOPWORDS and word not in seen:
            seen.append(word)
        if len(seen) >= limit:
            break
    return seen


def _match_query(terms: list[str]) -> str:
    # A prefix match catches plurals and other endings: "notificaciones" finds
    # "notificación" through "notificaci*". Accents are ignored by the index.
    parts = []
    for term in terms:
        stem = term[:-2] if len(term) > 6 else term
        parts.append(f'"{stem}"*')
    return " OR ".join(parts)


def search(
    conn: sqlite3.Connection,
    project_id: int,
    text: str,
    max_chars: int,
    excluded: Iterable[int] = (),
) -> list[Fragment]:
    """The project's library fragments that best match ``text``, read from their
    files, up to ``max_chars``. Obsolete or excluded documents are left out. A
    fragment whose file changed since it was indexed is indexed again first and
    never sent stale."""
    terms = search_terms(text)
    if not terms:
        return []
    allowed = {d.id for d in project_documents(conn, project_id) if not d.obsolete} - set(excluded)
    if not allowed:
        return []
    marks = ",".join("?" * len(allowed))
    rows = conn.execute(
        "SELECT fr.id, fr.document_id, fr.start_line, fr.end_line, fr.heading, fr.sha256,"
        " d.path, d.sha256 AS doc_sha, f.path AS folder, l.name AS library"
        " FROM library_fragment_index ix"
        " JOIN library_fragment fr ON fr.id = ix.rowid"
        " JOIN library_document d ON d.id = fr.document_id"
        " JOIN library_folder f ON f.id = d.folder_id JOIN library l ON l.id = f.library_id"
        f" WHERE library_fragment_index MATCH ? AND fr.document_id IN ({marks})"
        " ORDER BY bm25(library_fragment_index) LIMIT 200",
        (_match_query(terms), *allowed),
    ).fetchall()
    found: list[Fragment] = []
    used = 0
    texts: dict[int, list[str] | None] = {}
    for row in rows:
        if row["document_id"] not in texts:
            texts[row["document_id"]] = _fresh_lines(conn, row)
        lines = texts[row["document_id"]]
        if lines is None:
            continue
        body = "\n".join(lines[row["start_line"] - 1 : row["end_line"]])
        if _sha(body) != row["sha256"]:
            continue  # the document was indexed again and this fragment is gone
        if used + len(body) > max_chars:
            continue
        used += len(body)
        found.append(
            Fragment(
                document_id=row["document_id"],
                library=row["library"],
                path=f"{row['library']}/{row['path']}",
                start_line=row["start_line"],
                end_line=row["end_line"],
                heading=row["heading"],
                text=body,
            )
        )
    return found


def _fresh_lines(conn: sqlite3.Connection, row: sqlite3.Row) -> list[str] | None:
    """The document's lines. If it changed since it was indexed, it is indexed again
    first; None if it cannot be read now."""
    text = _read(Path(row["folder"]) / row["path"])
    if text is None:
        return None
    if _sha(text) == row["doc_sha"]:
        return text.splitlines()
    folder = conn.execute("SELECT id, path FROM library_folder WHERE path = ?", (row["folder"],)).fetchall()
    sync_folders(conn, folder)
    # Indexed again: its pieces that did not change still match their checksum and are sent;
    # the ones that changed do not, and are left out. Never a stale piece.
    text = _read(Path(row["folder"]) / row["path"])
    return text.splitlines() if text is not None else None


def as_review_files(
    fragments: list[Fragment], taken: Iterable[str] = ()
) -> list[tuple[str, str, list[list[int]]]]:
    """Fragments grouped by document as (path, content, line ranges). The content
    keeps each fragment on its own lines and leaves the rest blank, so citations
    point to the same lines as in the file that day. ``taken`` are paths already in
    use in the review: a document never takes the path of another file."""
    # By document, not by path: two folders of a library may both have a README.md.
    by_document: dict[int, list[Fragment]] = {}
    for fragment in fragments:
        by_document.setdefault(fragment.document_id, []).append(fragment)
    out = []
    taken = set(taken)
    for document_id, pieces in by_document.items():
        path = pieces[0].path
        if path in taken:
            stem, dot, ext = path.rpartition(".")
            path = f"{stem} ({document_id}).{ext}" if dot else f"{path} ({document_id})"
        taken.add(path)
        pieces.sort(key=lambda f: f.start_line)
        last = max(f.end_line for f in pieces)
        lines = [""] * last
        for piece in pieces:
            lines[piece.start_line - 1 : piece.end_line] = piece.text.split("\n")
        out.append((path, "\n".join(lines), [[f.start_line, f.end_line] for f in pieces]))
    return out
