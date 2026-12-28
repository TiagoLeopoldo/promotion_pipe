"""Testes de higiene de repositório e portões de qualidade estática."""

from __future__ import annotations

import ast
import hashlib
import re
import subprocess
import sys
from pathlib import Path
import yaml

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

SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "github_token": re.compile(r"gh[pous]_[A-Za-z0-9]{20,}"),
    "openai_like_key": re.compile(r"sk-[A-Za-z0-9]{16,}"),
    "bearer_token": re.compile(r"Bearer\s+[A-Za-z0-9._-]{12,}"),
    "private_key_block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}

# Allowlist mínima por (caminho_relativo, sha256_utf8_do_match) para tokens
# sintéticos já existentes em tests/test_dashboard_engine.py (teste de redação).
SECRET_ALLOWLIST: frozenset[tuple[str, str]] = frozenset(
    {
        (
            "tests/test_dashboard_engine.py",
            "41f35283fa6f6f92c15f896c776ee19e1db775389dd23a5391df9a0cc46401a0",
        ),
        (
            "tests/test_dashboard_engine.py",
            "bb207518a289a016736a9132aef7a50388bf30c174d5c2261592b302667c2072",
        ),
        (
            "tests/test_dashboard_engine.py",
            "4eb2671fd9deeea67081a35daee88e18345af5fb9734ed9d7f0ac2a56a4a0fb3",
        ),
        (
            "tests/test_dashboard_engine.py",
            "1a5d44a2dca19669d72edf4c4f1c27c4c1ca4b4408fbb17f6ce4ad452d78ddb3",
        ),
    }
)

_FALLBACK_IGNORED_DIRS = frozenset(
    {".git", ".venv", "workspaces", "__pycache__", ".pytest_cache", "htmlcov"}
)


def _iter_repo_files(repo_root: Path) -> list[Path]:
    if (repo_root / ".git").exists():
        proc = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=repo_root,
            capture_output=True,
            check=False,
        )
        if proc.returncode == 0:
            paths = []
            for raw_item in proc.stdout.split(b"\x00"):
                if not raw_item:
                    continue
                candidate = repo_root / raw_item.decode("utf-8", errors="surrogateescape")
                if candidate.is_file():
                    paths.append(candidate)
            return sorted(paths)

    collected: list[Path] = []
    for path in sorted(repo_root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in _FALLBACK_IGNORED_DIRS for part in path.relative_to(repo_root).parts):
            continue
        collected.append(path)
    return collected


def _scan_secrets_in_files(
    files: list[Path],
    root_dir: Path,
    allowlist: frozenset[tuple[str, str]],
) -> list[str]:
    violations: list[str] = []
    for file_path in files:
        raw_bytes = file_path.read_bytes()
        if b"\x00" in raw_bytes:
            continue
        try:
            content = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            continue

        rel_path = file_path.relative_to(root_dir).as_posix()
        for label, pattern in SECRET_PATTERNS.items():
            for match in pattern.finditer(content):
                digest = hashlib.sha256(match.group(0).encode("utf-8")).hexdigest()
                if (rel_path, digest) in allowlist:
                    continue
                violations.append(f"{rel_path}: {label} (sha256={digest[:12]})")
    return violations


def test_repo_hygiene_files() -> None:
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "workspaces/" in gitignore
    assert ".venv/" in gitignore
    assert ".coverage" in gitignore
    assert "coverage.xml" in gitignore
    assert "htmlcov/" in gitignore

    gitattributes = (REPO_ROOT / ".gitattributes").read_text(encoding="utf-8")
    for ext in (".py", ".md", ".yaml", ".json", ".sha256"):
        assert f"*{ext} text eol=lf" in gitattributes

    reqs = (REPO_ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert "pytest" in reqs
    assert "pytest-cov" in reqs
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


def test_ci_workflow_conformity() -> None:
    workflow_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    assert workflow_path.is_file(), "Workflow .github/workflows/ci.yml ausente"

    raw_yaml = workflow_path.read_text(encoding="utf-8")
    assert "33" not in raw_yaml, "Número literal 33 não deve ser travado no workflow de CI"

    data = yaml.safe_load(raw_yaml)
    assert isinstance(data, dict)
    assert data.get("permissions") == {"contents": "read"}

    triggers = data.get("on") if "on" in data else data.get(True)
    assert isinstance(triggers, dict)
    assert "push" in triggers
    assert "pull_request" in triggers

    jobs = data.get("jobs", {})
    assert isinstance(jobs, dict) and jobs
    job = next(iter(jobs.values()))
    steps = job.get("steps", [])
    assert isinstance(steps, list) and steps

    setup_steps = [
        s for s in steps if isinstance(s, dict) and str(s.get("uses", "")).startswith("actions/setup-python@")
    ]
    assert setup_steps
    assert str(setup_steps[0].get("with", {}).get("python-version")) == "3.12"

    run_commands = "\n".join(str(s.get("run", "")) for s in steps if isinstance(s, dict) and "run" in s)
    assert "compileall" in run_commands
    assert "pytest" in run_commands
    assert "--cov=automation.core" in run_commands
    assert "verify-integrity" in run_commands


def test_no_unallowlisted_secrets_in_tracked_files() -> None:
    files = _iter_repo_files(REPO_ROOT)
    assert files
    violations = _scan_secrets_in_files(files, REPO_ROOT, SECRET_ALLOWLIST)
    assert not violations, f"Possíveis segredos detectados fora da allowlist: {violations}"


def test_secret_scanner_detects_synthetic_leak(tmp_path: Path) -> None:
    sample = tmp_path / "synthetic_leak.txt"
    tok_sk = "sk-" + "99887766554433221100aabb"
    tok_gh = "ghp_" + "A1B2C3D4E5F6G7H8I9J0K1L2"
    sample.write_text(f"token_a={tok_sk}\ntoken_b={tok_gh}\n", encoding="utf-8")

    violations = _scan_secrets_in_files([sample], tmp_path, frozenset())
    assert len(violations) == 2
    assert any("openai_like_key" in item for item in violations)
    assert any("github_token" in item for item in violations)
