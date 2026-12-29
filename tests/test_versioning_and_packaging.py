"""Testes TDD para versionamento semântico, compatibilidade, licença e empacotamento."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import shutil
import tomllib

import pytest

from automation.core.cli import main
from automation.core.contracts import ValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_cli(args: list[str]) -> tuple[int, dict[str, object]]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(args)
    return code, json.loads(buf.getvalue())


def _copy_repo_automation(tmp_path: Path) -> Path:
    dest_auto = tmp_path / "automation"
    shutil.copytree(
        REPO_ROOT / "automation",
        dest_auto,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    return tmp_path


def test_license_changelog_and_no_contributing() -> None:
    license_path = REPO_ROOT / "LICENSE"
    assert license_path.is_file()
    license_text = license_path.read_text(encoding="utf-8")
    assert "Copyright (c) 2026 Tiago de Noronha Leopoldo" in license_text
    assert "All Rights Reserved" in license_text

    assert not (REPO_ROOT / "CONTRIBUTING.md").exists()

    changelog_path = REPO_ROOT / "CHANGELOG.md"
    assert changelog_path.is_file()
    changelog_text = changelog_path.read_text(encoding="utf-8")
    assert "## [0.1.0]" in changelog_text


def test_pyproject_parity_with_core_version_and_requirements_dev() -> None:
    import automation.core as core_pkg
    from automation.core.state_store import WORKSPACE_SCHEMA_VERSION as STORE_SCHEMA
    from automation.core.versioning import (
        AUTHORIZED_PP_SKILLS,
        CORE_VERSION,
        SKILLS_COMPATIBILITY_RANGE,
        WORKSPACE_SCHEMA_VERSION,
    )

    pyproject_path = REPO_ROOT / "pyproject.toml"
    assert pyproject_path.is_file()
    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))

    project = data["project"]
    assert project["name"] == "promotion-pipe"
    assert project["version"] == CORE_VERSION == "0.1.0"
    assert core_pkg.__version__ == CORE_VERSION
    assert STORE_SCHEMA == WORKSPACE_SCHEMA_VERSION == "1.0.0"
    assert SKILLS_COMPATIBILITY_RANGE == ">=0.1.0,<0.2.0"
    assert len(AUTHORIZED_PP_SKILLS) == 6

    assert project["requires-python"] == ">=3.12"
    assert project["dependencies"] == []
    assert project["license"] == {"file": "LICENSE"}
    assert "License :: Other/Proprietary License" in project["classifiers"]

    req_lines = [
        line.strip()
        for line in (REPO_ROOT / "requirements-dev.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert project["optional-dependencies"]["dev"] == req_lines

    packages_find = data["tool"]["setuptools"]["packages"]["find"]
    assert "automation*" in packages_find["include"]


def test_cli_version_and_check_compatibility_on_repo() -> None:
    code, payload = _run_cli(["--root-dir", str(REPO_ROOT), "version"])
    assert code == 0
    assert payload["status"] == "ok"
    assert payload["core_version"] == "0.1.0"
    assert payload["skills_compatibility_range"] == ">=0.1.0,<0.2.0"
    assert payload["workspace_schema_version"] == "1.0.0"
    assert len(payload["authorized_skills"]) == 6

    code_chk, payload_chk = _run_cli(["--root-dir", str(REPO_ROOT), "check-compatibility"])
    assert code_chk == 0
    assert payload_chk["status"] == "ok"
    assert payload_chk["compatible"] is True
    assert len(payload_chk["skills_checked"]) == 6


def test_check_compatibility_rejects_incompatible_min_core_version(tmp_path: Path) -> None:
    from automation.core.integrity import build_manifest
    from automation.core.versioning import check_compatibility

    root = _copy_repo_automation(tmp_path)
    skill_yaml = root / "automation" / "skills" / "pp_analytics" / "skill.yaml"
    original = skill_yaml.read_text(encoding="utf-8")
    skill_yaml.write_text(original + "\nmin_core_version: 9.9.0\n", encoding="utf-8")
    build_manifest(root / "automation", root / "automation" / "manifest.sha256")

    with pytest.raises(ValidationError) as exc_info:
        check_compatibility(root)
    assert exc_info.value.code == "VERSION_INCOMPATIBLE"

    code, payload = _run_cli(["--root-dir", str(root), "check-compatibility"])
    assert code == 1
    assert payload["error_code"] == "VERSION_INCOMPATIBLE"


def test_check_compatibility_validates_workspace_schema_if_present(tmp_path: Path) -> None:
    from automation.core.integrity import build_manifest
    from automation.core.contracts import ProjectBinding, WorkspaceMode
    from automation.core.state_store import StateStore

    root = _copy_repo_automation(tmp_path)
    build_manifest(root / "automation", root / "automation" / "manifest.sha256")

    store = StateStore(root)
    store.init_workspace(
        ProjectBinding(
            project_slug="loja_demo",
            mode=WorkspaceMode.ZERO,
            connector_accounts={},
        )
    )

    code, payload = _run_cli(
        ["--root-dir", str(root), "check-compatibility", "--project-slug", "loja_demo"]
    )
    assert code == 0
    assert payload["compatible"] is True
    assert payload["workspace_checked"] == "loja_demo"
