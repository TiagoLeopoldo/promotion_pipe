"""Testes ponta a ponta da CLI para Feature 6 (Task 4.1)."""

from __future__ import annotations

import json
from pathlib import Path
import shutil

from automation.core import cli
from automation.core.content_engine import ContentProductionEngine
from automation.core.contracts import ConnectorName, ProjectBinding, WorkspaceMode
from automation.core.integrity import build_manifest
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore
from tests.test_publishing_engine import _create_approved_reels, _create_approved_threads, _seed_workspace


def _run_cli(argv: list[str], capsys) -> tuple[int, dict]:
    code = cli.main(argv)
    out = capsys.readouterr().out.strip()
    return code, json.loads(out)


def test_cli_publishing_e2e_and_integrity_gate(tmp_path: Path, capsys) -> None:
    # Copia automation/ para tmp_path para testar verify-integrity isoladamente
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "automation",
        tmp_path / "automation",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    build_manifest(tmp_path / "automation", tmp_path / "automation" / "manifest.sha256")

    store, _guard, content, _pub = _seed_workspace(tmp_path)
    _create_approved_reels(store, content, piece_id="reels_01")
    _create_approved_threads(content, piece_id="th_01")

    # 1. publish-schedule
    code, sched = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-schedule",
            "--project-slug",
            "loja_ergo",
            "--piece-id",
            "reels_01",
            "--channel",
            "instagram",
            "--account-id",
            "ig_1",
            "--scheduled-at",
            "2026-12-29T18:00:00-03:00",
        ],
        capsys,
    )
    assert code == 0, sched
    queue_id = sched["item"]["queue_id"]

    # 2. publish-plan
    code, planned = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-plan",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--idempotency-key",
            "cli_idem_1",
            "--hitl-approved",
        ],
        capsys,
    )
    assert code == 0, sched
    assert planned["item"]["status"] == "planned"
    assert "/opt/hatch/bin/instagram-cli --account-id ig_1" in planned["item"]["plan"]["command_hint"]

    # 3. publish-confirm (failed) -> publish-reschedule -> bloqueia cli_idem_1 -> novo publish-plan
    code, failed = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-confirm",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--status",
            "failed",
            "--reason",
            "Falha temporária",
        ],
        capsys,
    )
    assert code == 0, sched
    assert failed["item"]["status"] == "failed"

    code, resched = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-reschedule",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--scheduled-at",
            "2026-12-30T18:00:00-03:00",
        ],
        capsys,
    )
    assert code == 0, sched
    assert resched["item"]["status"] == "scheduled"

    code_dup, dup_out = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-plan",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--idempotency-key",
            "cli_idem_1",
            "--hitl-approved",
        ],
        capsys,
    )
    assert code_dup != 0
    assert dup_out["error_code"] == "DUPLICATE_IDEMPOTENCY_KEY"

    code, replanned = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-plan",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--idempotency-key",
            "cli_idem_2",
            "--hitl-approved",
        ],
        capsys,
    )
    assert code == 0, sched

    code, confirmed = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-confirm",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--status",
            "published",
            "--evidence-json",
            '{"post_id": "ig_555"}',
        ],
        capsys,
    )
    assert code == 0, sched
    assert confirmed["item"]["status"] == "published"

    # 4. publish-cancel em outro item
    code, sched2 = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-schedule",
            "--project-slug",
            "loja_ergo",
            "--piece-id",
            "th_01",
            "--channel",
            "threads",
            "--account-id",
            "th_1",
            "--scheduled-at",
            "2026-12-30T19:00:00-03:00",
        ],
        capsys,
    )
    assert code == 0, sched
    code, canceled = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-cancel",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            sched2["item"]["queue_id"],
            "--reason",
            "Cancelado via CLI",
        ],
        capsys,
    )
    assert code == 0, sched
    assert canceled["item"]["status"] == "canceled"

    # 5. publish-export
    code, exported = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-export",
            "--project-slug",
            "loja_ergo",
        ],
        capsys,
    )
    assert code == 0, sched
    assert Path(exported["json_path"]).is_file()
    assert Path(exported["markdown_path"]).is_file()

    # 6. Gate verify-integrity deve bloquear se automation/ for adulterado
    (tmp_path / "automation" / "core" / "config.py").write_text("# tampered\n", encoding="utf-8")
    code_int, err_int = _run_cli(
        ["--root-dir", str(tmp_path), "publish-export", "--project-slug", "loja_ergo"],
        capsys,
    )
    assert code_int == 2
    assert err_int["error_code"] == "INTEGRITY_ERROR"


def test_cli_publishing_help_has_literal_examples() -> None:
    parser = cli._build_parser()
    subparsers_action = next(
        a for a in parser._actions if getattr(a, "dest", None) == "command"
    )
    for cmd, expected_token in (
        ("publish-schedule", "2026-12-29T18:00:00-03:00"),
        ("publish-plan", "Exemplo:"),
        ("publish-plan", "--allow-paid-pre-publish"),
        ("publish-plan", "--operator-confirmed-paid-plan"),
        ("publish-confirm", '{"post_id":'),
        ("publish-confirm", "inputs/"),
        ("publish-confirm", "--automation-status"),
        ("publish-confirm", "--native-ai-label-status"),
        ("publish-reschedule", "2026-12-30T18:00:00-03:00"),
        ("publish-cancel", "Exemplo:"),
        ("publish-export", "loja_ergo"),
    ):
        help_text = subparsers_action.choices[cmd].format_help()
        assert expected_token in help_text


def test_cli_post_publish_flags_paid_gate_alerts_and_export(tmp_path: Path, capsys) -> None:
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "automation",
        tmp_path / "automation",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    build_manifest(tmp_path / "automation", tmp_path / "automation" / "manifest.sha256")

    store, _guard, content, _pub = _seed_workspace(tmp_path)
    _create_approved_reels(store, content, piece_id="reels_01")
    _create_approved_threads(content, piece_id="th_01")

    # Cria peça com contrato pre_publish pago
    ws_dir = store.workspace_dir("loja_ergo")
    (ws_dir / "media" / "paid_s1.png").write_bytes((ws_dir / "media" / "reels_01_s1.png").read_bytes())
    (ws_dir / "media" / "paid_final.mp4").write_bytes((ws_dir / "media" / "reels_01_final.mp4").read_bytes())
    content.create_content_piece(
        "loja_ergo",
        "ergo_x1",
        "reels_short",
        {
            "piece_id": "reels_paid_cli",
            "title": "Review pago",
            "target_duration_sec": 25,
            "audio_direction": "Lo-fi 50%.",
            "conar_ai_disclosure": "#publi | IA.",
            "cta_text": "Comente GUIA para receber o link.",
            "funnel_url": "https://ergolab.pages.dev",
            "comment_automation": {
                "keyword": "GUIA",
                "target_url": "https://ergolab.pages.dev",
                "dm_message": "#publi Link oficial de afiliado: https://ergolab.pages.dev",
                "provider": "manychat_pro",
                "activation_mode": "pre_publish",
                "allow_paid_pre_publish": True,
                "operator_confirmed_paid_plan": True,
            },
            "narrative_blocks": {
                "hook_0_3s": "Você sente dor lombar depois de horas sentado na cadeira?",
                "product_value": "A Cadeira Ergo X1 entrega ajuste lombar consistente no dia a dia.",
                "physical_demo": "Veja o encosto em tela mesh preta e a alavanca lateral funcionando.",
                "specs_benefit": "Com suporte até cento e trinta quilos, mantém firmeza estável.",
                "honesty_emotion": "Ponto de atenção: o braço não desliza para frente.",
                "verdict_cta": "Vale pelo equilíbrio; comente GUIA para receber o link.",
            },
            "overlays": [{"beat": 1, "text": "#publi", "fg_color": "#111827", "bg_color": "#FFFFFF", "safe_zone_9_16": True}],
            "caption": {"text": "Comente GUIA.\n#publi", "seo_keywords": ["ergo"], "has_low_friction_cta": True},
            "scenes": [{"scene_index": 1, "narrative_block": "hook_0_3s", "physical_anchor": "preta", "referenced_specs": ["apoio_lombar"], "keyframe_prompt": "Foto", "video_prompt": "Zoom"}],
        },
    )
    m1 = content.register_media_layer("loja_ergo", "reels_paid_cli", "scene_image", 1, "media/paid_s1.png", {"product_fidelity": True})
    content.review_media_layer("loja_ergo", "reels_paid_cli", m1["media_id"], "approved")
    mf = content.register_media_layer("loja_ergo", "reels_paid_cli", "final_video", None, "media/paid_final.mp4", {"safe_zones_ok": True, "conar_ai_disclosure": True})
    content.review_media_layer("loja_ergo", "reels_paid_cli", mf["media_id"], "approved")
    content.transition_piece("loja_ergo", "reels_paid_cli", "approved")

    code, sched_paid = _run_cli(
        [
            "--root-dir", str(tmp_path), "publish-schedule",
            "--project-slug", "loja_ergo", "--piece-id", "reels_paid_cli",
            "--channel", "instagram", "--account-id", "ig_1",
            "--scheduled-at", "2026-12-29T18:00:00-03:00",
        ],
        capsys,
    )
    assert code == 0
    qid = sched_paid["item"]["queue_id"]

    # Item scheduled sem evidence para testar Trava 4 no publish-export
    code, sched_th = _run_cli(
        [
            "--root-dir", str(tmp_path), "publish-schedule",
            "--project-slug", "loja_ergo", "--piece-id", "th_01",
            "--channel", "threads", "--account-id", "th_1",
            "--scheduled-at", "2026-12-29T20:00:00-03:00",
        ],
        capsys,
    )
    assert code == 0 and sched_th["item"]["status"] == "scheduled"

    # publish-plan sem flags pagas -> bloqueado
    code_blk, err_blk = _run_cli(
        [
            "--root-dir", str(tmp_path), "publish-plan",
            "--project-slug", "loja_ergo", "--queue-id", qid,
            "--idempotency-key", "idem_cli_blk", "--hitl-approved",
        ],
        capsys,
    )
    assert code_blk != 0
    assert err_blk["error_code"] == "VALIDATION_ERROR"

    # publish-plan com trava dupla -> ok
    code, planned = _run_cli(
        [
            "--root-dir", str(tmp_path), "publish-plan",
            "--project-slug", "loja_ergo", "--queue-id", qid,
            "--idempotency-key", "idem_cli_ok", "--hitl-approved",
            "--allow-paid-pre-publish", "--operator-confirmed-paid-plan",
        ],
        capsys,
    )
    assert code == 0, planned
    assert "post_publish_instructions" in planned["item"]["plan"]

    # publish-confirm com pendência -> status=published + alerts no retorno CLI
    code, confirmed = _run_cli(
        [
            "--root-dir", str(tmp_path), "publish-confirm",
            "--project-slug", "loja_ergo", "--queue-id", qid,
            "--status", "published",
            "--evidence-json", '{"post_id": "ig_777", "post_url": "https://instagram.com/reel/777"}',
            "--automation-status", "pending_manual_action",
            "--native-ai-label-status", "added_via_edit",
        ],
        capsys,
    )
    assert code == 0, confirmed
    assert confirmed["item"]["status"] == "published"
    assert confirmed["alerts"] == confirmed["item"]["evidence"]["alerts"]
    assert len(confirmed["alerts"]) == 1
    assert confirmed["alerts"][0]["code"] == "POST_PUBLISH_AUTOMATION_PENDING"

    # publish-export sem erro com item scheduled sem evidence
    code, exported = _run_cli(
        ["--root-dir", str(tmp_path), "publish-export", "--project-slug", "loja_ergo"],
        capsys,
    )
    assert code == 0, exported
    cal = json.loads(Path(exported["json_path"]).read_text(encoding="utf-8"))
    assert len(cal["pending_post_publish_alerts"]) == 1

