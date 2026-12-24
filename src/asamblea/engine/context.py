"""Read-only access to the project folders.

Rules, in every connector:

* Never leave the project folders. Symbolic links are skipped altogether, so
  they cannot point outside.
* Never read files that usually hold secrets (``.env``, keys, certificates...).
* Only text files are read; binaries and very large files are skipped.
* Nothing here writes to the folders or runs anything in them.
"""

from __future__ import annotations

import fnmatch
import hashlib
import os
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

MAX_FILE_BYTES = 200_000
# Characters of code and documents sent whole in each initial report, by
# default. Our own limit, not the model's: more text costs more, takes longer
# and the model attends worse to each part. The person can change it when
# convening, between the two bounds below.
MAX_CONTEXT_CHARS = 120_000
MIN_CONTEXT_BUDGET = 20_000
MAX_CONTEXT_BUDGET = 800_000
# With a connection that can open files (Claude Code), the ticked files that do
# not fit whole are still copied to the working folder, up to this much.
MAX_ON_REQUEST_CHARS = 4_000_000

SKIPPED_DIRS = frozenset({
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", "dist", "build",
    ".idea", ".vscode", ".gradle", "target",
    # Where tools keep keys and sessions, and the analysed project's own assistant settings:
    # copied next to a connector that reads files, they would stop being data.
    ".ssh", ".aws", ".gnupg", ".kube", ".docker", ".azure", ".claude",
})

# Matched against the file name, case-insensitively.
SECRET_FILE_PATTERNS = (
    ".env", ".env*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore", "*.p8", "*.ppk",
    "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*", "*.crt", "*.cer", "*.der",
    "*service-account*.json", "*service_account*.json", "token.json", "tokens.json",
    ".netrc", ".npmrc", ".pypirc", "credentials*", "*credentials*", "*secret*", "*.kdbx",
    "*.sqlite", "*.sqlite3", "*.db",
    ".envrc", "*.tfvars", "*.tfvars.json", "*.tfstate", "*.tfstate.*", ".pgpass", ".htpasswd",
    ".dockercfg", "kubeconfig*", "*.ovpn", "*.gpg", "*.asc", ".mcp.json",
)
# A private key under any name. Written in two parts so this file does not match itself.
_PRIVATE_KEY = re.compile(rb"-----BEGIN [A-Z0-9 ]*" + rb"PRIVATE KEY-----")
# Tokens whose shape gives them away, wherever they are written: an AWS access key id,
# a GitHub token, an Anthropic key. Long enough tails that a word in prose or a
# shortened example ("sk-ant-...") does not match.
_TOKEN = re.compile(
    rb"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"
    rb"|\bgh[pousr]_[A-Za-z0-9]{36,}"
    rb"|\bgithub_pat_[A-Za-z0-9_]{40,}"
    rb"|\bsk-ant-[A-Za-z0-9_-]{32,}"
)


def holds_secret(data: bytes) -> bool:
    """Whether a file carries a private key or a recognisable token, under any name
    and anywhere in it. Such a file is never sent to a model."""
    return bool(_PRIVATE_KEY.search(data) or _TOKEN.search(data))


def is_secret_file(name: str) -> bool:
    lowered = name.lower()
    if lowered == ".env.example":
        return False
    return any(fnmatch.fnmatch(lowered, pattern) for pattern in SECRET_FILE_PATTERNS)


def is_ignored(relative: str, patterns: Sequence[str]) -> bool:
    """``patterns`` are glob patterns such as ``docs/old/*`` or ``*.lock``."""
    name = PurePosixPath(relative).name
    return any(fnmatch.fnmatch(relative, p) or fnmatch.fnmatch(name, p) for p in patterns)


@dataclass(frozen=True)
class SourceFile:
    """A text file read from a project folder. ``path`` is what prompts and citations use."""

    path: str
    content: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()

    @property
    def is_document(self) -> bool:
        return is_document_path(self.path)


def is_document_path(path: str) -> bool:
    return path.lower().endswith((".md", ".markdown", ".txt"))


def _read_text(
    path: Path, withheld: list[str] | None = None, name: str = "", unread: list[str] | None = None
) -> str | None:
    """The text of a file, or None if it is not one to send. A text file left out
    because it is too big or not UTF-8 goes to ``unread``: unlike an image, the person
    would expect it to have been read."""
    try:
        # Only regular files: reading a named pipe or a device would never end.
        if not path.is_file():
            return None
        too_big = path.stat().st_size > MAX_FILE_BYTES
        with open(path, "rb") as handle:
            data = handle.read(8192) if too_big else handle.read()
    except OSError:
        return None
    if b"\x00" in data[:8192]:
        return None  # a binary file: nobody expects it to be read
    if too_big:
        if unread is not None:
            unread.append(name)
        return None
    if holds_secret(data):
        if withheld is not None:
            withheld.append(name)
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        if unread is not None:
            unread.append(name)
        return None


def walk_files(
    root: Path, skipped_dirs: frozenset[str] = SKIPPED_DIRS, withheld: list[Path] | None = None
) -> Iterator[Path]:
    """The files under ``root`` that may be read, in order: the one walk every reader of a
    linked folder uses. No tool folders, no symbolic links (so nothing outside ``root``)
    and no file that usually holds secrets; those go to ``withheld``, to tell the person.
    ``root`` must be resolved."""
    for current, dirs, files in os.walk(root, followlinks=False):
        here = Path(current)
        dirs[:] = sorted(d for d in dirs if d not in skipped_dirs and not (here / d).is_symlink())
        for name in sorted(files):
            path = here / name
            if path.is_symlink():
                continue
            if is_secret_file(name):
                if withheld is not None:
                    withheld.append(path)
                continue
            # Defence in depth: the resolved file must still be inside the folder.
            if path.resolve().is_relative_to(root):
                yield path


def scan_folder(
    folder: Path | str,
    ignore_patterns: Sequence[str] = (),
    prefix: str = "",
    withheld: list[str] | None = None,
    unread: list[str] | None = None,
) -> list[SourceFile]:
    """All readable text files under ``folder``, sorted by path.

    ``prefix`` is put in front of every path, to tell apart files of several folders.
    ``withheld`` receives the paths left out because they hold secrets, by their name
    or by what is in them, and ``unread`` those that look like text and cannot be
    read (too big, not UTF-8): the person is told, so they do not think it was all read.
    """
    root = Path(folder).resolve()
    if not root.is_dir():
        raise NotADirectoryError(str(folder))
    found: list[SourceFile] = []
    by_name: list[Path] = []
    for path in walk_files(root, withheld=by_name):
        relative = path.relative_to(root).as_posix()
        if is_ignored(relative, ignore_patterns):
            continue
        content = _read_text(path, withheld, f"{prefix}{relative}", unread)
        if content is not None:
            found.append(SourceFile(f"{prefix}{relative}", content))
    if withheld is not None:
        withheld.extend(
            f"{prefix}{relative}"
            for relative in (p.relative_to(root).as_posix() for p in by_name)
            if not is_ignored(relative, ignore_patterns)
        )
    return found


def scan_folders(
    folders: list[Path | str],
    ignore_patterns: Sequence[str] = (),
    withheld: list[str] | None = None,
    unread: list[str] | None = None,
) -> list[SourceFile]:
    """Like ``scan_folder``; with several folders each path starts with the folder name.

    Two folders with the same name (``front/app`` and ``back/app``) get ``app/``
    and ``app-2/``, so paths never collide.
    """
    if len(folders) == 1:
        return scan_folder(folders[0], ignore_patterns, withheld=withheld, unread=unread)
    files: list[SourceFile] = []
    used: set[str] = set()
    for folder in folders:
        name = Path(folder).resolve().name
        # A folder really called "app-2" must not collide with the second "app".
        label, number = name, 1
        while label in used:
            number += 1
            label = f"{name}-{number}"
        used.add(label)
        files.extend(
            scan_folder(folder, ignore_patterns, prefix=f"{label}/", withheld=withheld, unread=unread)
        )
    return files


@dataclass(frozen=True)
class ContextSelection:
    # Sent whole in the initial reports.
    included: list[SourceFile]
    # Paths not sent at all.
    left_out: list[str]
    # Not sent whole, but in the working folder for speakers who can open files.
    on_request: list[SourceFile] = field(default_factory=list)


def fit_to_budget(
    files: list[SourceFile], budget: int = MAX_CONTEXT_CHARS, on_request_budget: int = 0
) -> ContextSelection:
    """Keep files in order while they fit; a file too big for what is left is skipped.

    With ``on_request_budget``, a skipped file goes to ``on_request`` while that
    budget lasts, instead of being left out.
    """
    included, on_request, left_out = [], [], []
    used = extra = 0
    for source in files:
        size = len(source.content)
        if used + size <= budget:
            included.append(source)
            used += size
        elif extra + size <= on_request_budget:
            on_request.append(source)
            extra += size
        else:
            left_out.append(source.path)
    return ContextSelection(included, left_out, on_request)


_COMMIT_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_REF_NAME = re.compile(r"refs/[\w./-]+")


def _commit_id(text: str) -> str | None:
    """Only something that looks like a commit is ever returned: never a file's content."""
    text = text.strip()
    return text if _COMMIT_ID.fullmatch(text) else None


def git_commit(folder: Path | str) -> str | None:
    """Commit checked out in ``folder``, read from ``.git`` without running git.

    The analysed folder is data: a ``HEAD`` written to point outside ``.git`` is not
    followed, and nothing but a commit id comes out of here."""
    git_dir = Path(folder) / ".git"
    try:
        head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return _commit_id(head)
        ref = head.removeprefix("ref: ").strip()
        if not _REF_NAME.fullmatch(ref) or ".." in ref:
            return None
        ref_file = git_dir / ref
        if ref_file.is_file():
            if not ref_file.resolve().is_relative_to(git_dir.resolve()):
                return None
            return _commit_id(ref_file.read_text(encoding="utf-8"))
        packed = git_dir / "packed-refs"
        for line in packed.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == ref:
                return _commit_id(parts[0])
    except (OSError, UnicodeDecodeError):
        return None
    return None
