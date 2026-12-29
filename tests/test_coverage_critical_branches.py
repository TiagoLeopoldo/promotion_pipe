"""Testes direcionados aos ramos críticos descobertos nos módulos prioritários."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import struct
import pytest

from automation.core import _dashboard_i18n as i18n
from automation.core import media_inspect as mi
from automation.core import versioning
from automation.core.contracts import (
    ConnectorName,
    ProjectBinding,
    ValidationError,
    WorkspaceMode,
)
from automation.core.dashboard_engine import _build_project_viewmodel
from automation.core.doctor import run_doctor
from automation.core.integrity import build_manifest
from automation.core.publishing_engine import PublishingEngine
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore


def test_media_inspect_uncovered_error_and_format_branches(tmp_path: Path) -> None:
    # Arquivos inexistentes e formatos não suportados
    with pytest.raises(ValidationError):
        mi.inspect_image_dimensions(tmp_path / "missing.png")
    bad_img = tmp_path / "bad.bin"
    bad_img.write_bytes(b"NOT_AN_IMAGE")
    with pytest.raises(ValidationError):
        mi.inspect_image_dimensions(bad_img)

    # PNG inválido / dimensões zero
    with pytest.raises(ValidationError):
        mi._inspect_png(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dBAD!")
    zero_png = tmp_path / "zero.png"
    zero_png.write_bytes(
        b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">IIBBBBB", 0, 10, 8, 2, 0, 0, 0)
    )
    with pytest.raises(ValidationError):
        mi.inspect_image_dimensions(zero_png)

    # JPEG: cabeçalho inválido, marcadores TEM/RST, SOS precoce, segmento malformado, SOF truncado, sem SOF
    with pytest.raises(ValidationError):
        mi._inspect_jpeg(b"\x00\x00")
    with pytest.raises(ValidationError):
        mi._inspect_jpeg(b"\xff\xd8\xff\x01\xff\xd0\xff\xda")
    with pytest.raises(ValidationError):
        mi._inspect_jpeg(b"\xff\xd8\xff\xe0\x00\x01")
    with pytest.raises(ValidationError):
        mi._inspect_jpeg(b"\xff\xd8\xff\xc0\x00\x05\x08\x00\x10")
    with pytest.raises(ValidationError):
        mi._inspect_jpeg(b"\xff\xd8\xff\xd9")

    # WEBP: cabeçalho inválido, VP8 inválido, VP8L inválido, VP8X truncado, chunk desconhecido
    with pytest.raises(ValidationError):
        mi._inspect_webp(b"RIFF" + b"\x00" * 21)
    with pytest.raises(ValidationError):
        mi._inspect_webp(b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 18)
    with pytest.raises(ValidationError):
        mi._inspect_webp(b"RIFF\x00\x00\x00\x00WEBPVP8L" + b"\x00" * 15)
    with pytest.raises(ValidationError):
        mi._inspect_webp(b"RIFF\x00\x00\x00\x00WEBPVP8X" + b"\x00" * 10)
    with pytest.raises(ValidationError):
        mi._inspect_webp(b"RIFF\x00\x00\x00\x00WEBPXXXX" + b"\x00" * 15)

    # Proporção 9:16 fora de tolerância / resolução baixa
    with pytest.raises(ValidationError):
        mi.validate_vertical_9_16(200, 400)
    with pytest.raises(ValidationError):
        mi.validate_vertical_9_16(1080, 1080)

    # Vídeo: arquivo inexistente, formato não suportado, MP4 sem ftyp/moov/mvhd/v1/timescale<=0
    with pytest.raises(ValidationError):
        mi.inspect_video_duration(tmp_path / "missing.mp4")
    bad_vid = tmp_path / "bad.mp4"
    bad_vid.write_bytes(b"NOT_VIDEO")
    with pytest.raises(ValidationError):
        mi.inspect_video_duration(bad_vid)
    with pytest.raises(ValidationError):
        mi._inspect_mp4_mov(b"\x00\x00\x00\x08free")
    with pytest.raises(ValidationError):
        mi._inspect_mp4_mov(struct.pack(">I", 12) + b"ftyp" + b"isom")

    # MP4 com mvhd v1 e timescale == 0
    mvhd_v1_zero = struct.pack(">B3sQQIQ", 1, b"\x00\x00\x00", 0, 0, 0, 1000)
    mvhd_box = struct.pack(">I", 8 + len(mvhd_v1_zero)) + b"mvhd" + mvhd_v1_zero
    moov_box = struct.pack(">I", 8 + len(mvhd_box)) + b"moov" + mvhd_box
    ftyp_box = struct.pack(">I", 12) + b"ftyp" + b"isom"
    with pytest.raises(ValidationError):
        mi._inspect_mp4_mov(ftyp_box + moov_box)

    # WEBM: cabeçalho inválido, EBML truncado, sem segmento/info, duration inválido
    with pytest.raises(ValidationError):
        mi._inspect_webm(b"\x00" * 8)
    with pytest.raises(ValidationError):
        mi._read_ebml_id(b"", 0)
    with pytest.raises(ValidationError):
        mi._read_ebml_id(b"\x00", 0)
    with pytest.raises(ValidationError):
        mi._read_ebml_size(b"", 0)
    with pytest.raises(ValidationError):
        mi._read_ebml_size(b"\x00", 0)


def test_versioning_uncovered_semver_and_skill_yaml_branches(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        versioning.parse_semver("1.2")
    with pytest.raises(ValidationError):
        versioning.satisfies_semver_range("0.1.0", "   ")
    with pytest.raises(ValidationError):
        versioning.satisfies_semver_range("0.1.0", "~=0.1.0")

    assert versioning.satisfies_semver_range("0.1.0", "<=0.1.0, ==0.1.0") is True
    assert versioning.satisfies_semver_range("0.2.0", "<=0.1.0") is False
    assert versioning.satisfies_semver_range("0.1.0", ">0.1.0") is False
    assert versioning.satisfies_semver_range("0.1.0", "<0.1.0") is False
    assert versioning.satisfies_semver_range("0.1.0", "==0.2.0") is False

    # parse_skill_yaml_minimal erros e booleanos/aspas
    with pytest.raises(ValidationError):
        versioning.parse_skill_yaml_minimal(tmp_path / "missing.yaml")
    bad_yaml = tmp_path / "bad.yaml"
    bad_yaml.write_text("chave_sem_dois_pontos\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        versioning.parse_skill_yaml_minimal(bad_yaml)

    good_yaml = tmp_path / "good.yaml"
    good_yaml.write_text('name: "pp_orchestrator"\ninclude_in_prompt: True\n', encoding="utf-8")
    parsed = versioning.parse_skill_yaml_minimal(good_yaml)
    assert parsed["name"] == "pp_orchestrator"
    assert parsed["include_in_prompt"] is True

    # _check_single_skill ramos de erro
    skills_dir = tmp_path / "automation" / "skills"
    skills_dir.mkdir(parents=True)
    with pytest.raises(ValidationError):
        versioning._check_single_skill(skills_dir, "pp_orchestrator")

    s_dir = skills_dir / "pp_orchestrator"
    s_dir.mkdir()
    with pytest.raises(ValidationError):
        versioning._check_single_skill(skills_dir, "pp_orchestrator")

    (s_dir / "SKILL.md").write_text("# Skill\n", encoding="utf-8")
    (s_dir / "skill.yaml").write_text("name: pp_orchestrator\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        versioning._check_single_skill(skills_dir, "pp_orchestrator")

    (s_dir / "skill.yaml").write_text(
        "name: outro\ntitle: T\ndescription: D\ncategory: C\ninclude_in_prompt: true\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        versioning._check_single_skill(skills_dir, "pp_orchestrator")

    (s_dir / "skill.yaml").write_text(
        "name: pp_orchestrator\ntitle: T\ndescription: D\ncategory: C\ninclude_in_prompt: false\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        versioning._check_single_skill(skills_dir, "pp_orchestrator")

    (s_dir / "skill.yaml").write_text(
        "name: pp_orchestrator\ntitle: T\ndescription: D\ncategory: C\ninclude_in_prompt: true\nmin_core_version: 9.0.0\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        versioning._check_single_skill(skills_dir, "pp_orchestrator")

    (s_dir / "skill.yaml").write_text(
        "name: pp_orchestrator\ntitle: T\ndescription: D\ncategory: C\ninclude_in_prompt: true\ncore_version_range: >=9.0.0\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        versioning._check_single_skill(skills_dir, "pp_orchestrator")

    # check_compatibility sem diretório skills
    with pytest.raises(ValidationError):
        versioning.check_compatibility(tmp_path / "no_skills")


def test_dashboard_i18n_and_dashboard_engine_uncovered_branches(tmp_path: Path) -> None:
    assert i18n.translate_term("chave_desconhecida", "padrao") == "padrao"
    assert i18n._parse_utc(None) is None
    assert i18n._parse_utc("data-invalida") is None
    assert i18n._parse_utc("2026-12-29T12:00:00") is not None

    ref = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)  # 12h00 BRT
    assert i18n.format_human_datetime(None, ref) == "Data não informada"
    assert i18n.format_human_datetime("2026-12-30T17:30:00Z", ref).startswith("Amanhã, ")
    assert "14h30" in i18n.format_human_datetime("2026-12-30T17:30:00Z", ref)
    assert i18n.format_human_datetime("2026-12-28T15:00:00Z", ref) == "Ontem às 12h"
    assert i18n.format_human_datetime("2026-12-20T15:00:00Z", ref) == "20/12 às 12h"

    assert i18n.format_collection_age(None) == "Ainda não foi coletado"
    assert i18n.format_collection_age(0) == "Atualizado hoje"
    assert i18n.format_collection_age(1) == "Atualizado ontem"
    assert i18n.format_collection_age(4) == "Última coleta há 4 dias"

    assert i18n.format_dossier_age(None) == "Ainda não foi conferido"
    assert i18n.format_dossier_age(0) == "Conferido hoje"
    assert i18n.format_dossier_age(1) == "Conferido ontem"
    assert i18n.format_dossier_age(3) == "Conferido há 3 dias"

    assert i18n.resolve_project_display_name("meu_proj", {"name_candidates": ["  Marca Legal  "]}) == "Marca Legal"

    # DashboardEngine ramos de comment_automation, upcoming_summary, alerts e thermometer warning/critical
    raw_proj = {
        "project_slug": "proj_dash",
        "mode": "existing_active",
        "brand_identity": {"name_candidates": ["Projeto Teste"]},
        "content": {
            "product_dossiers": [
                {"product_id": "p1", "model_name": "Produto A", "freshness": {"age_days": 0, "status": "fresh"}}
            ],
            "pieces": [
                {
                    "piece_id": "pc1",
                    "product_id": "p1",
                    "status": "approved",
                    "payload": {
                        "title": "Peça 1",
                        "comment_automation": {"keyword": "QUERO"},
                    },
                },
                {
                    "piece_id": "pc2",
                    "product_id": "p1",
                    "status": "draft",
                    "payload": {},
                },
            ],
            "finops_blocked_scenes": [],
            "counts_by_status": {"approved": 1, "draft": 1, "rejected": 0},
            "video_modes": {"image_local_edit": 0, "flow_clips_local_edit": 1},
        },
        "channels": {
            "binding": {"connector_accounts": {"instagram": ["ig_1"]}},
            "published_endpoints": [],
        },
        "publishing": {
            "pending_alerts": [{"queue_id": "q1"}],
            "queue_items": [
                {
                    "piece_id": "pc1",
                    "channel": "instagram",
                    "scheduled_at": "2026-12-30T15:00:00Z",
                    "status": "planned",
                    "automation_status": "pending_manual_action",
                    "native_ai_label_status": "pending_manual_app",
                    "alerts": [{"code": "A1"}],
                },
                {
                    "piece_id": "pc2",
                    "channel": "threads",
                    "scheduled_at": "2026-12-31T15:00:00Z",
                    "status": "scheduled",
                },
                {
                    "piece_id": "pc2",
                    "channel": "facebook_cli",
                    "scheduled_at": "2026-12-28T15:00:00Z",
                    "status": "failed",
                },
            ],
        },
        "analytics": {
            "freshness": {
                "social_collection": {"status": "stale", "age_days": 10, "timestamp": "2026-12-19T12:00:00Z", "label": "Desatualizado"},
                "marketplace_import": {"status": "warning", "age_days": 5, "timestamp": "2026-12-24T12:00:00Z", "label": "Atenção"},
                "product_dossiers": {"status": "fresh", "age_days": 0, "timestamp": "2026-12-29T12:00:00Z", "label": "Atualizado"},
            },
            "social_snapshots_count": 1,
            "thermometer_reports": {
                "30_days": {"thermometer": {"overall_status": "warning"}},
                "60_days": {"thermometer": {"overall_status": "critical"}},
            },
        },
        "audit": {"audit_log": [], "consents": [], "quarantine": []},
    }
    vm = _build_project_viewmodel(0, raw_proj, ref)
    assert vm["today"]["next_publication"] is not None
    assert len(vm["today"]["upcoming_summary"]) == 1
    assert len(vm["results"]["thermometer_horizons"]) == 2


def test_doctor_uncovered_error_and_warning_branches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    auto_dir = tmp_path / "automation"
    skills_dir = auto_dir / "skills"
    skills_dir.mkdir(parents=True)
    for sk in ("pp_analytics", "pp_content_production", "pp_infra_channels", "pp_orchestrator", "pp_publishing", "pp_strategy_brand"):
        d = skills_dir / sk
        d.mkdir()
        (d / "SKILL.md").write_text(f"# {sk}\n", encoding="utf-8")
        inc = "true" if sk == "pp_orchestrator" else "false"
        (d / "skill.yaml").write_text(
            f"name: {sk}\ntitle: {sk}\ndescription: Desc\ncategory: cat\ninclude_in_prompt: {inc}\n",
            encoding="utf-8",
        )
    manifest = auto_dir / "manifest.sha256"
    build_manifest(auto_dir, manifest)

    # Workspace com config.json corrompido e sem business.db
    bad_ws = tmp_path / "workspaces" / "ws_bad"
    bad_ws.mkdir(parents=True)
    (bad_ws / "config.json").write_text("{corrupt", encoding="utf-8")

    # Workspace com business.db corrompido
    corrupt_ws = tmp_path / "workspaces" / "ws_corrupt_db"
    corrupt_ws.mkdir(parents=True)
    (corrupt_ws / "config.json").write_text(
        json.dumps({"project_slug": "ws_corrupt_db", "mode": "zero", "connector_accounts": {"instagram": ["ig_1"]}}),
        encoding="utf-8",
    )
    (corrupt_ws / "business.db").write_bytes(b"NOT_SQLITE")

    report, code = run_doctor(tmp_path)
    assert code == 1
    assert report["status"] == "error"
    by_slug = {w["project_slug"]: w for w in report["workspaces"]}
    assert by_slug["ws_bad"]["config_valid"] is False
    assert by_slug["ws_bad"]["db_error"] == "business.db ausente"
    assert by_slug["ws_corrupt_db"]["integrity_check"] == "corrupt_or_unreadable"

    # Manifesto adulterado -> exit_code == 2
    (auto_dir / "tampered.txt").write_text("x\n", encoding="utf-8")
    (skills_dir / "pp_orchestrator" / "SKILL.md").write_text("tampered\n", encoding="utf-8")
    report2, code2 = run_doctor(tmp_path)
    assert code2 == 2
    assert report2["integrity"]["ok"] is False

    # Warning quando optional_tools ausentes
    build_manifest(auto_dir, manifest)
    for w in (bad_ws, corrupt_ws):
        for p in w.iterdir():
            p.unlink()
        w.rmdir()
    monkeypatch.setattr("automation.core.doctor.shutil.which", lambda _tool: None)
    report3, code3 = run_doctor(tmp_path)
    assert code3 == 0
    assert report3["status"] == "warning"


def test_publishing_engine_uncovered_timezone_cadence_and_transitions(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    store.init_workspace(
        ProjectBinding(
            project_slug="proj_pub_cov",
            mode=WorkspaceMode.ZERO,
            connector_accounts={ConnectorName.INSTAGRAM: ("ig_1",)},
        )
    )
    guard = SecurityGuard(store)
    pub = PublishingEngine(store, guard)

    for bad_ts in ("", "not-iso", "2027-01-10T10:00:00", "2027-01-10T10:00:00+00:00"):
        with pytest.raises(ValidationError):
            pub._parse_sao_paulo_iso(bad_ts)

    with pytest.raises(ValidationError):
        pub._check_anti_collision(
            project_slug="proj_pub_cov",
            channel="instagram",
            target_account_id="ig_1",
            target_dt=datetime(2027, 1, 10, 10, 0, tzinfo=timezone(timedelta(hours=-3))),
            anti_collision_minutes=-1,
        )

    with pytest.raises(ValidationError):
        pub.cancel_publication("proj_pub_cov", queue_id="missing", reason="x")
    with pytest.raises(ValidationError):
        pub.reschedule_publication(
            "proj_pub_cov",
            queue_id="missing",
            scheduled_at="2027-01-10T10:00:00-03:00",
        )
