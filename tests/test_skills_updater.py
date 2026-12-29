"""Testes TDD para instalador/atualizador seguro das 6 skills pp_* e rollback."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import shutil

import pytest

from automation.core.cli import main
from automation.core.contracts import IntegrityError, PathTraversalError, ValidationError
from automation.core.integrity import build_manifest
from automation.core.versioning import AUTHORIZED_PP_SKILLS

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_cli(args: list[str]) -> tuple[int, dict[str, object]]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(args)
    return code, json.loads(buf.getvalue())


def _prepare_root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    shutil.copytree(
        REPO_ROOT / "automation",
        root / "automation",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    build_manifest(root / "automation", root / "automation" / "manifest.sha256")
    return root


def test_sync_skills_clean_install_idempotency_dry_run_and_legacy_isolation(
    tmp_path: Path,
) -> None:
    from automation.core.skills_updater import sync_skills

    root = _prepare_root(tmp_path)
    target = tmp_path / "custom-skills"
    target.mkdir()
    legacy_dir = target / "legacy_custom_tool"
    legacy_dir.mkdir()
    (legacy_dir / "SKILL.md").write_text("# Legacy untouched\n", encoding="utf-8")

    # Dry-run não cria nem modifica nada
    dry_report = sync_skills(root, target, dry_run=True)
    assert dry_report["dry_run"] is True
    assert sorted(dry_report["created"]) == sorted(AUTHORIZED_PP_SKILLS)
    assert dry_report["updated"] == []
    assert dry_report["unchanged"] == []
    assert dry_report["backup_path"] is None
    assert not (target / "pp_orchestrator").exists()
    assert (legacy_dir / "SKILL.md").read_text(encoding="utf-8") == "# Legacy untouched\n"

    # Instalação limpa
    report = sync_skills(root, target)
    assert report["status"] == "ok"
    assert report["dry_run"] is False
    assert sorted(report["created"]) == sorted(AUTHORIZED_PP_SKILLS)
    assert report["updated"] == []
    assert report["unchanged"] == []
    assert report["integrity_verified"] is True
    assert report["backup_path"] is not None
    assert Path(report["backup_path"]).is_dir()
    assert (legacy_dir / "SKILL.md").read_text(encoding="utf-8") == "# Legacy untouched\n"

    # Execução repetida idempotente: tudo unchanged, sem backup extra
    repeat_report = sync_skills(root, target)
    assert repeat_report["created"] == []
    assert repeat_report["updated"] == []
    assert sorted(repeat_report["unchanged"]) == sorted(AUTHORIZED_PP_SKILLS)
    assert repeat_report["backup_path"] is None

    # Atualização incremental quando 1 arquivo muda no destino
    skill_md = target / "pp_analytics" / "SKILL.md"
    skill_md.write_text("# Outdated local copy\n", encoding="utf-8")
    upd_report = sync_skills(root, target)
    assert upd_report["created"] == []
    assert upd_report["updated"] == ["pp_analytics"]
    assert len(upd_report["unchanged"]) == 5
    assert upd_report["backup_path"] is not None
    assert (legacy_dir / "SKILL.md").read_text(encoding="utf-8") == "# Legacy untouched\n"


def test_sync_skills_blocks_protected_zones_overlap_traversal_and_symlinks(
    tmp_path: Path,
) -> None:
    from automation.core.skills_updater import sync_skills

    root = _prepare_root(tmp_path)
    (root / "workspaces").mkdir()
    (root / ".git").mkdir()

    # Coincidir com root ou zonas protegidas
    for bad_target in (
        root,
        root / "automation",
        root / "automation" / "skills",
        root / "workspaces",
        root / ".git",
    ):
        with pytest.raises(PathTraversalError):
            sync_skills(root, bad_target)

    # Sobreposição destino <-> backup
    valid_target = tmp_path / "custom-skills"
    valid_target.mkdir()
    with pytest.raises(PathTraversalError):
        sync_skills(root, valid_target, backup_dir=valid_target)
    with pytest.raises(PathTraversalError):
        sync_skills(root, valid_target, backup_dir=valid_target / "sub_bkp")

    # Path traversal literal ("..") antes de resolve
    with pytest.raises(PathTraversalError):
        sync_skills(root, Path(str(valid_target) + "/../escape"))

    # Symlink escapando dentro do destino
    outside = tmp_path / "outside_secret"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret", encoding="utf-8")
    pp_orch = valid_target / "pp_orchestrator"
    pp_orch.mkdir()
    (pp_orch / "evil_link").symlink_to(outside / "secret.txt")
    with pytest.raises(PathTraversalError):
        sync_skills(root, valid_target)


def test_sync_skills_automatic_rollback_on_clean_install_and_update_failure(
    tmp_path: Path,
) -> None:
    from automation.core.skills_updater import sync_skills

    root = _prepare_root(tmp_path)
    target = tmp_path / "custom-skills"
    target.mkdir()
    legacy = target / "legacy_keep"
    legacy.mkdir()
    (legacy / "SKILL.md").write_text("keep", encoding="utf-8")

    # 1) Falha simulada durante instalação limpa (existed=False): remove pastas parcialmente criadas
    seen: list[str] = []

    def fail_on_second(skill_name: str) -> None:
        seen.append(skill_name)
        if len(seen) == 2:
            raise OSError("Simulated disk write failure")

    with pytest.raises(ValidationError) as exc_clean:
        sync_skills(root, target, on_before_replace=fail_on_second)
    assert exc_clean.value.details.get("rollback_executed") is True
    for skill_name in AUTHORIZED_PP_SKILLS:
        assert not (target / skill_name).exists()
    assert (legacy / "SKILL.md").read_text(encoding="utf-8") == "keep"

    # 2) Instala válido e depois simula falha durante atualização sobre estado anterior (existed=True)
    sync_skills(root, target)
    (target / "pp_analytics" / "SKILL.md").write_text("OLD_ANALYTICS_V0\n", encoding="utf-8")
    (target / "pp_publishing" / "SKILL.md").write_text("OLD_PUBLISHING_V0\n", encoding="utf-8")

    upd_seen: list[str] = []

    def fail_on_second_update(skill_name: str) -> None:
        upd_seen.append(skill_name)
        if len(upd_seen) == 2:
            raise OSError("Simulated failure mid-update")

    with pytest.raises(ValidationError) as exc_upd:
        sync_skills(root, target, on_before_replace=fail_on_second_update)
    assert exc_upd.value.details.get("rollback_executed") is True
    assert (target / "pp_analytics" / "SKILL.md").read_text(encoding="utf-8") == "OLD_ANALYTICS_V0\n"
    assert (target / "pp_publishing" / "SKILL.md").read_text(encoding="utf-8") == "OLD_PUBLISHING_V0\n"
    assert (legacy / "SKILL.md").read_text(encoding="utf-8") == "keep"


def test_sync_skills_automatic_rollback_on_post_verify_integrity_failure(
    tmp_path: Path,
) -> None:
    from automation.core.skills_updater import sync_skills

    root = _prepare_root(tmp_path)
    target = tmp_path / "custom-skills"
    target.mkdir()
    (target / "pp_analytics").mkdir()
    (target / "pp_analytics" / "SKILL.md").write_text("PREVIOUS_STATE\n", encoding="utf-8")

    # Adultera Plano 1 em tmp_path durante a cópia para falhar na verificação pós-atualização
    def tamper_root_mid_sync(skill_name: str) -> None:
        if skill_name == "pp_analytics":
            (root / "automation" / "core" / "__init__.py").write_text(
                "# tampered in tmp_path\n", encoding="utf-8"
            )

    with pytest.raises(IntegrityError) as exc_int:
        sync_skills(root, target, on_before_replace=tamper_root_mid_sync)
    assert exc_int.value.details.get("rollback_executed") is True
    assert (target / "pp_analytics" / "SKILL.md").read_text(encoding="utf-8") == "PREVIOUS_STATE\n"


def test_rollback_skills_validates_manifest_and_cli_roundtrip(tmp_path: Path) -> None:
    from automation.core.skills_updater import rollback_skills

    root = _prepare_root(tmp_path)
    target = tmp_path / "custom-skills"
    target.mkdir()
    legacy = target / "legacy_skill"
    legacy.mkdir()
    (legacy / "SKILL.md").write_text("legacy", encoding="utf-8")

    # Seed inicial para gerar backup com estado anterior conhecido
    (target / "pp_analytics").mkdir()
    (target / "pp_analytics" / "SKILL.md").write_text("V1_ANALYTICS\n", encoding="utf-8")

    code, payload = _run_cli(
        [
            "--root-dir",
            str(root),
            "sync-skills",
            "--target-skills-dir",
            str(target),
        ]
    )
    assert code == 0
    assert payload["status"] == "ok"
    assert "pp_analytics" in payload["updated"]
    backup_path = Path(str(payload["backup_path"]))

    # Rollback via CLI restaura V1_ANALYTICS e preserva legacy_skill
    code_rb, payload_rb = _run_cli(
        [
            "--root-dir",
            str(root),
            "rollback-skills",
            "--target-skills-dir",
            str(target),
            "--backup-path",
            str(backup_path),
        ]
    )
    assert code_rb == 0
    assert payload_rb["status"] == "ok"
    assert (target / "pp_analytics" / "SKILL.md").read_text(encoding="utf-8") == "V1_ANALYTICS\n"
    assert (legacy / "SKILL.md").read_text(encoding="utf-8") == "legacy"

    # Manifest malicioso com chave fora de AUTHORIZED_PP_SKILLS deve ser rejeitado
    manifest_file = backup_path / "backup_manifest.json"
    bad_manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    bad_manifest["skills"]["../evil_skill"] = {"existed": True}
    manifest_file.write_text(json.dumps(bad_manifest), encoding="utf-8")

    with pytest.raises(PathTraversalError):
        rollback_skills(root, target, backup_path)
