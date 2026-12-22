"""What kind of material each file is, and which files a profile reads.

Decided without AI, from the file's name and its folders. A rule that does not
fit a project only changes who reads a file; nothing fails because of it. What
fits no kind is "other", which only those who read everything get.
"""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Literal, get_args

# Kinds of file.
Kind = Literal["docs", "frontend", "backend", "tests", "config", "other"]
# What a profile can read: kinds of file, the list of every file ("structure") or "all".
# No material at all means the profile reads only the question.
Material = Literal["all", "docs", "frontend", "backend", "tests", "config", "structure"]
MATERIALS: tuple[str, ...] = get_args(Material)
KINDS: tuple[str, ...] = get_args(Kind)

_DOC_SUFFIXES = {".md", ".markdown", ".txt", ".rst", ".adoc"}
_FRONTEND_SUFFIXES = {
    ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro",
    ".html", ".htm", ".css", ".scss", ".sass", ".less", ".swift", ".dart",
}
_BACKEND_SUFFIXES = {
    ".py", ".go", ".java", ".kt", ".kts", ".scala", ".rb", ".php", ".rs", ".cs", ".fs",
    ".ex", ".exs", ".erl", ".clj", ".c", ".h", ".cpp", ".hpp", ".cc", ".m", ".sql", ".graphql", ".proto",
}
_CONFIG_SUFFIXES = {
    ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".tf", ".tfvars", ".hcl",
    ".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd", ".nix", ".properties", ".gradle", ".lock",
}
_CONFIG_NAMES = {
    "dockerfile", "containerfile", "makefile", "justfile", "procfile", "jenkinsfile", "vagrantfile",
    "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "tsconfig.json",
    "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "pipfile", "go.mod", "go.sum",
    "cargo.toml", "pom.xml", "build.gradle", "gemfile", "composer.json", ".gitlab-ci.yml",
    ".dockerignore", ".gitignore", ".editorconfig", ".nvmrc", ".python-version",
}
_CONFIG_DIRS = {".github", ".gitlab", ".circleci", "deploy", "deployment", "infra", "infrastructure",
                "k8s", "kubernetes", "helm", "charts", "terraform", "ansible", "docker", "ci", "ops"}
_DOC_DIRS = {"docs", "doc", "documentation", "documentacion", "adr", "adrs", "wiki"}
_TEST_DIRS = {"tests", "test", "__tests__", "spec", "specs", "e2e", "testing"}
_FRONTEND_DIRS = {"web", "frontend", "front", "client", "ui", "static", "public", "assets", "components",
                  "pages", "views", "android", "ios", "mobile", "app-mobile", "www"}
_BACKEND_DIRS = {"api", "server", "backend", "back", "services", "migrations", "db", "database", "models"}


def file_kind(path: str) -> Kind:
    """The kind of a file, from its name first and then its folders and extension."""
    pure = PurePosixPath(path.lower())
    name, suffix = pure.name, pure.suffix
    folders = set(pure.parts[:-1])
    if folders & _TEST_DIRS or name.startswith("test_") or any(
        marker in name for marker in ("_test.", ".test.", ".spec.", "_spec.")
    ):
        return "tests"
    if name in _CONFIG_NAMES or name.startswith(("dockerfile", "docker-compose", "compose.")):
        return "config"
    if suffix in _DOC_SUFFIXES or (folders & _DOC_DIRS and suffix not in _BACKEND_SUFFIXES):
        return "docs"
    if folders & _CONFIG_DIRS or suffix in _CONFIG_SUFFIXES:
        return "config"
    if folders & _FRONTEND_DIRS and (suffix in _FRONTEND_SUFFIXES or suffix in _BACKEND_SUFFIXES):
        return "frontend"
    if folders & _BACKEND_DIRS and (suffix in _FRONTEND_SUFFIXES or suffix in _BACKEND_SUFFIXES):
        return "backend"
    if suffix in _FRONTEND_SUFFIXES:
        return "frontend"
    if suffix in _BACKEND_SUFFIXES:
        return "backend"
    return "other"


def reads_file(reads: list[str], path: str) -> bool:
    """Whether a profile that reads ``reads`` gets this file's text."""
    return "all" in reads or file_kind(path) in reads
