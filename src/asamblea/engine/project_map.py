"""A map of the code that was sent, worked out without AI.

What depends on what, which functions are the longest, what no test names and where
the TODO notes are. The reader gets it before reading, so it does not have to find
the structure out by itself.

The files are only read, never run: Python is parsed with ``ast``, which builds a tree
from the text without executing anything, and every other file is searched with regular
expressions. It is a map, not a proof: it misses dynamic imports and names built at run time.
"""

from __future__ import annotations

import ast
import posixpath
import re
from dataclasses import dataclass, field

from asamblea.engine.materials import file_kind

# Above this size a file is listed but not analysed: the map must stay quick.
MAX_ANALYSED_CHARS = 400_000
MAX_MAP_CHARS = 5_000
MAX_LISTED = 12
LONG_FUNCTION_LINES = 40
# Below this many code files, all sent whole, the map is left out.
MIN_CODE_FILES = 12
# Names too common to say anything when a test does or does not contain them.
_COMMON_NAMES = {"main", "run", "get", "set", "init", "setup", "index", "handler", "app", "test"}

_JS_SUFFIXES = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
_JS_IMPORT = re.compile(r"""(?:from\s+|require\(\s*|import\s*\(\s*|import\s+)['"](\.{1,2}/[^'"]+)['"]""")
_JS_FUNCTION = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)"
    r"|^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[\w$]+)\s*=>",
    re.MULTILINE,
)
_TODO = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")
_WORD = re.compile(r"[A-Za-z_$][\w$]*")


@dataclass
class Definition:
    path: str
    name: str
    line: int
    lines: int = 0


@dataclass
class ProjectMap:
    # path -> the project files it imports.
    imports: dict[str, list[str]] = field(default_factory=dict)
    definitions: list[Definition] = field(default_factory=list)
    test_files: list[str] = field(default_factory=list)
    # Functions and classes of the code that no test file names.
    untested: list[Definition] = field(default_factory=list)
    # Code files none of whose names appear in a test.
    untested_files: list[str] = field(default_factory=list)
    todos: dict[str, int] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.definitions or self.imports or self.todos)


def _is_code(path: str) -> bool:
    return path.endswith(".py") or path.endswith(_JS_SUFFIXES)


def worth_sending(files: dict[str, str], on_request: list[str]) -> bool:
    """Whether the map earns its place in the prompt. A small project that is sent whole
    is read at a glance: measured on one of six code files, the map changed nothing and
    cost a few hundred tokens. It pays when there is structure to find: many code files,
    or files the reader has to open by itself."""
    return bool(on_request) or sum(_is_code(path) for path in files) >= MIN_CODE_FILES


def _python_module_paths(paths: list[str]) -> dict[str, str]:
    """Dotted module name -> path, for every way a project file can be imported: from
    the root and from each folder above it (``src/app/db.py`` is ``app.db`` too)."""
    modules: dict[str, str] = {}
    for path in paths:
        if not path.endswith(".py"):
            continue
        parts = path[:-3].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        for start in range(len(parts)):
            modules.setdefault(".".join(parts[start:]), path)
    return modules


def _python(path: str, text: str, modules: dict[str, str]) -> tuple[list[str], list[Definition]]:
    tree = ast.parse(text)  # Builds a tree from the text; nothing is executed.
    package = path.split("/")[:-1]
    imported: list[str] = []

    def add(name: str) -> bool:
        target = modules.get(name)
        if not target or target == path:
            return False
        if target not in imported:
            imported.append(target)
        return True

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - (node.level - 1)] if node.level else []
            module = ".".join([*base, *(node.module.split(".") if node.module else [])])
            # "from package import module" points at the module, not at the package.
            submodules = [add(f"{module}.{alias.name}" if module else alias.name) for alias in node.names]
            if not any(submodules):
                add(module)
    definitions = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            end = getattr(node, "end_lineno", node.lineno) or node.lineno
            definitions.append(Definition(path, node.name, node.lineno, end - node.lineno + 1))
    return imported, definitions


def _javascript(path: str, text: str, paths: set[str]) -> tuple[list[str], list[Definition]]:
    folder = posixpath.dirname(path)
    imported: list[str] = []
    for match in _JS_IMPORT.finditer(text):
        target = posixpath.normpath(posixpath.join(folder, match.group(1)))
        candidates = [target, *(target + s for s in _JS_SUFFIXES)]
        candidates += [f"{target}/index{s}" for s in _JS_SUFFIXES]
        found = next((c for c in candidates if c in paths and c != path), None)
        if found and found not in imported:
            imported.append(found)
    definitions = []
    for match in _JS_FUNCTION.finditer(text):
        name = match.group(1) or match.group(2)
        definitions.append(Definition(path, name, text.count("\n", 0, match.start()) + 1))
    return imported, definitions


def build(files: dict[str, str]) -> ProjectMap:
    """The map of the files sent. Never raises on a file it cannot parse: it leaves it out."""
    result = ProjectMap()
    paths = sorted(files)
    modules = _python_module_paths(paths)
    known = set(paths)
    result.test_files = [p for p in paths if file_kind(p) == "tests"]
    for path in paths:
        text = files[path] or ""
        if count := len(_TODO.findall(text)):
            result.todos[path] = count
        if not _is_code(path):
            continue
        if len(text) > MAX_ANALYSED_CHARS:
            result.skipped.append(path)
            continue
        try:
            if path.endswith(".py"):
                imported, definitions = _python(path, text, modules)
            else:
                imported, definitions = _javascript(path, text, known)
        except (SyntaxError, ValueError, RecursionError):
            result.skipped.append(path)
            continue
        if imported:
            result.imports[path] = imported
        result.definitions += definitions
    _find_untested(result, files)
    return result


def _find_untested(result: ProjectMap, files: dict[str, str]) -> None:
    """Names of the code that no test file contains as a word. Without test files there
    is nothing to compare with, and the map says so instead of listing everything."""
    if not result.test_files:
        return
    in_tests: set[str] = set()
    for path in result.test_files:
        in_tests.update(_WORD.findall(files[path] or ""))
    tests = set(result.test_files)
    by_file: dict[str, list[Definition]] = {}
    for definition in result.definitions:
        if definition.path not in tests:
            by_file.setdefault(definition.path, []).append(definition)
    for path, definitions in by_file.items():
        named = [d for d in definitions if not d.name.startswith("__") and d.name not in _COMMON_NAMES]
        missing = [d for d in named if d.name not in in_tests]
        # A file counts as tested through its module name too ("from app import mail").
        module = posixpath.basename(path).rsplit(".", 1)[0]
        if named and len(missing) == len(named) and module not in in_tests:
            result.untested_files.append(path)
        else:
            result.untested += missing


def _clipped(lines: list[str], limit: int = MAX_LISTED) -> list[str]:
    return lines[:limit] + ([f"- ... and {len(lines) - limit} more"] if len(lines) > limit else [])


def render(result: ProjectMap) -> str:
    """The map as a block of the prompt, or "" when there is nothing to say."""
    if result.empty:
        return ""
    out = [
        "Project map, worked out by the app without AI from the files sent (it only reads "
        "them; it may miss dynamic imports and names built at run time). Use it to find your "
        "way, and check what matters in the file itself:"
    ]
    if result.imports:
        used_by: dict[str, int] = {}
        for targets in result.imports.values():
            for target in targets:
                used_by[target] = used_by.get(target, 0) + 1
        out.append("What imports what:")
        out += _clipped([f"- {path} -> {', '.join(targets)}" for path, targets in result.imports.items()])
        central = sorted(used_by.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        out.append("Most imported: " + ", ".join(f"{path} ({count})" for path, count in central))
    long = sorted(
        (d for d in result.definitions if d.lines >= LONG_FUNCTION_LINES), key=lambda d: -d.lines
    )
    if long:
        out.append(f"Longest functions and classes ({LONG_FUNCTION_LINES} lines or more):")
        out += _clipped([f"- {d.path}:{d.line} {d.name} ({d.lines} lines)" for d in long], 8)
    if not result.test_files:
        if result.definitions:
            out.append("No test files were sent: nothing here is covered by a test that you can see.")
    else:
        out.append(f"Test files: {', '.join(result.test_files[:MAX_LISTED])}")
        if result.untested_files:
            out.append("Code files that no test names at all:")
            out += _clipped([f"- {path}" for path in result.untested_files])
        if result.untested:
            out.append("Functions and classes whose name appears in no test file:")
            out += _clipped([f"- {d.path}:{d.line} {d.name}" for d in result.untested])
        if not result.untested_files and not result.untested:
            out.append("Every function and class is named in some test file.")
        out.append("A name in a test does not mean the case that matters is tested: read the tests.")
    if result.todos:
        notes = sorted(result.todos.items(), key=lambda kv: (-kv[1], kv[0]))
        out.append("TODO and FIXME notes: " + ", ".join(f"{p} ({n})" for p, n in notes[:MAX_LISTED]))
    if result.skipped:
        out.append("Not analysed (too large or not parseable): " + ", ".join(result.skipped[:MAX_LISTED]))
    text = "\n".join(out)
    if len(text) <= MAX_MAP_CHARS:
        return text
    return text[:MAX_MAP_CHARS].rsplit("\n", 1)[0] + "\n- ... (map cut here)"
