"""Testes de higiene de repositório e portões de qualidade estática."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE_DIR = REPO_ROOT / "automation" / "core"
AUTOMATION_DIR = REPO_ROOT / "automation"

FORBIDDEN_PLACEHOLDER_PATTERNS = (
    re.compile(r"\bTODO\b"),
    re.compile(r"\bTBD\b"),
    re.compile(r"\bFIXME\b"),
    re.compile(r"\{\{[^}]+\}\}"),
    re.compile(r"<preencher>", re.IGNORECASE),
)


def test_repo_hygiene_files() -> None:
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "workspaces/" in gitignore
    assert ".venv/" in gitignore

    gitattributes = (REPO_ROOT / ".gitattributes").read_text(encoding="utf-8")
    for ext in (".py", ".md", ".yaml", ".json", ".sha256"):
        assert f"*{ext} text eol=lf" in gitattributes

    reqs = (REPO_ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert "pytest" in reqs
    assert "pyyaml" in reqs


def test_core_uses_only_python_stdlib() -> None:
    py_files = sorted(CORE_DIR.rglob("*.py"))
    assert py_files, "Nenhum módulo encontrado em automation/core/"

    allowed_roots = sys.stdlib_module_names | {"automation"}
    violations: list[str] = []

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root not in allowed_roots:
                        violations.append(f"{py_file.name}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    continue
                if node.module:
                    root = node.module.split(".")[0]
                    if root not in allowed_roots:
                        violations.append(f"{py_file.name}: from {node.module}")

    assert not violations, f"Imports externos proibidos em automation/core/: {violations}"


def test_no_placeholders_in_automation() -> None:
    assert AUTOMATION_DIR.exists()
    violations: list[str] = []

    for path in sorted(AUTOMATION_DIR.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for pattern in FORBIDDEN_PLACEHOLDER_PATTERNS:
            match = pattern.search(content)
            if match:
                rel = path.relative_to(REPO_ROOT).as_posix()
                violations.append(f"{rel}: {match.group(0)}")

    assert not violations, f"Placeholders proibidos encontrados em automation/: {violations}"
