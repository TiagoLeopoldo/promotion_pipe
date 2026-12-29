"""Coleta estritamente somente leitura de workspaces para o painel SPA."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
from typing import Any

from automation.core.config import load_project_config
from automation.core.contracts import (
    PROJECT_SLUG_PATTERN,
    PathTraversalError,
    ValidationError,
)
from automation.core.state_store import resolve_confined_path

FORBIDDEN_OUTPUT_ROOTS = ("automation", "custom-skills", ".sdd", ".git", "tests")

SENSITIVE_KEY_SUBSTRINGS = (
    "token",
    "secret",
    "password",
    "api_key",
    "authorization",
    "cookie",
    "credential",
    "private_key",
    "access_token",
    "refresh_token",
    "session",
)

SECRET_VALUE_PATTERNS = (
    (re.compile(r"Bearer\s+[A-Za-z0-9._-]+", re.IGNORECASE), "Bearer [REDACTED]"),
    (re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"), "[REDACTED]"),
    (re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"), "[REDACTED]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED]"),
)


def normalize_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    return normalize_utc(dt)


def redact_string(text: str) -> str:
    result = text
    for pattern, replacement in SECRET_VALUE_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def redact_secrets(value: Any) -> Any:
    """Aplica redação recursiva de chaves e padrões sensíveis preservando campos benignos."""
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            key_lower = key_str.lower()
            if any(sub in key_lower for sub in SENSITIVE_KEY_SUBSTRINGS):
                redacted[key_str] = "[REDACTED]"
            else:
                redacted[key_str] = redact_secrets(v)
        return redacted
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    if isinstance(value, str):
        return redact_string(value)
    return value


@dataclass(frozen=True)
class FreshnessThresholds:
    warning_days: int = 7
    stale_days: int = 14

    def __post_init__(self) -> None:
        if isinstance(self.warning_days, bool) or not isinstance(self.warning_days, int):
            raise ValidationError("freshness_warning_days deve ser um inteiro positivo.")
        if isinstance(self.stale_days, bool) or not isinstance(self.stale_days, int):
            raise ValidationError("freshness_stale_days deve ser um inteiro positivo.")
        if self.warning_days <= 0:
            raise ValidationError("freshness_warning_days deve ser maior que 0.")
        if self.stale_days <= self.warning_days:
            raise ValidationError(
                "freshness_stale_days deve ser estritamente maior que freshness_warning_days."
            )


class DashboardCollector:
    """Executa leitura confinada e SQLite URI mode=ro nos workspaces."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.workspaces_dir = self.root_dir / "workspaces"

    def resolve_output_dir(self, output_dir: Path | None) -> Path:
        if output_dir is None:
            return resolve_confined_path(self.root_dir, "workspaces/_dashboard")

        if output_dir.is_absolute():
            raise PathTraversalError(
                f"Caminho absoluto não permitido para --output-dir: '{output_dir}'."
            )

        confined = resolve_confined_path(self.root_dir, output_dir)
        if confined == self.root_dir or confined == self.workspaces_dir.resolve():
            raise ValidationError(
                "output_dir não pode ser a raiz --root-dir nem workspaces/ diretamente."
            )

        for forbidden in FORBIDDEN_OUTPUT_ROOTS:
            forbidden_path = (self.root_dir / forbidden).resolve()
            if confined == forbidden_path or confined.is_relative_to(forbidden_path):
                raise ValidationError(
                    f"output_dir proibido em diretório protegido '{forbidden}': '{output_dir}'."
                )
        return confined

    @staticmethod
    def _ensure_confined_file(base_dir: Path, target_file: Path, label: str) -> None:
        if target_file.is_symlink():
            resolved = target_file.resolve()
            if not resolved.is_relative_to(base_dir.resolve()):
                raise PathTraversalError(f"Symlink externo bloqueado para {label}.")

    @staticmethod
    def _open_readonly_db(db_path: Path) -> contextlib.closing[sqlite3.Connection]:
        conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000")
        return contextlib.closing(conn)

    @staticmethod
    def _existing_tables(conn: sqlite3.Connection) -> set[str]:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        return {str(r["name"]) for r in rows}

    @staticmethod
    def evaluate_freshness(
        timestamp_raw: str | None,
        ref_time: datetime,
        thresholds: FreshnessThresholds,
    ) -> dict[str, Any]:
        dt = parse_iso_utc(timestamp_raw)
        if dt is None:
            return {
                "status": "stale",
                "label": "Desatualizado",
                "age_days": None,
                "timestamp": None,
            }
        age_days = max(0, int((ref_time - dt).total_seconds() // 86400))
        if age_days <= thresholds.warning_days:
            status, label = "fresh", "Atualizado"
        elif age_days <= thresholds.stale_days:
            status, label = "warning", "Atenção"
        else:
            status, label = "stale", "Desatualizado"
        return {
            "status": status,
            "label": label,
            "age_days": age_days,
            "timestamp": dt.isoformat(),
        }

    def read_workspace_project(
        self,
        slug: str,
        ws_dir: Path,
        ref_time: datetime,
        thresholds: FreshnessThresholds,
    ) -> dict[str, Any]:
        ws_resolved = ws_dir.resolve()
        if ws_dir.is_symlink() and not ws_resolved.is_relative_to(self.workspaces_dir.resolve()):
            raise PathTraversalError("Workspace symlink aponta para fora de workspaces/.")

        config_path = resolve_confined_path(ws_resolved, "config.json")
        self._ensure_confined_file(ws_resolved, config_path, "config.json")
        binding = load_project_config(config_path)

        db_path = resolve_confined_path(ws_resolved, "business.db")
        self._ensure_confined_file(ws_resolved, db_path, "business.db")
        if not db_path.is_file():
            raise ValidationError("business.db ausente.")

        brand_identity_payload: dict[str, Any] | None = None
        published_endpoints: list[dict[str, Any]] = []
        channel_states: list[dict[str, Any]] = []
        dossiers: list[dict[str, Any]] = []
        pieces: list[dict[str, Any]] = []
        blocked_scenes: list[dict[str, Any]] = []
        queue_items: list[dict[str, Any]] = []
        social_rows: list[dict[str, Any]] = []
        marketplace_imports: list[dict[str, Any]] = []
        consents: list[dict[str, Any]] = []
        audit_rows: list[dict[str, Any]] = []

        with self._open_readonly_db(db_path) as conn:
            tables = self._existing_tables(conn)

            if "strategy_dimensions" in tables:
                brand_row = conn.execute(
                    """
                    SELECT payload_json FROM strategy_dimensions
                    WHERE project_slug = ? AND dimension = 'brand_identity'
                    ORDER BY CASE WHEN status = 'approved' THEN 0 ELSE 1 END, version DESC
                    LIMIT 1
                    """,
                    (slug,),
                ).fetchone()
                if brand_row is not None:
                    parsed_brand = json.loads(brand_row["payload_json"])
                    if isinstance(parsed_brand, dict):
                        brand_identity_payload = parsed_brand

            if "published_endpoints" in tables:
                for r in conn.execute(
                    "SELECT endpoint_type, url, bundle_sha256, updated_at FROM published_endpoints WHERE project_slug = ?",
                    (slug,),
                ).fetchall():
                    published_endpoints.append(dict(r))

            if "channel_states" in tables:
                for r in conn.execute(
                    "SELECT channel, step_key, status, evidence_ids_json, plan_json, updated_at FROM channel_states WHERE project_slug = ? ORDER BY channel ASC, step_key ASC",
                    (slug,),
                ).fetchall():
                    channel_states.append(
                        {
                            "channel": r["channel"],
                            "step_key": r["step_key"],
                            "status": r["status"],
                            "evidence_ids": json.loads(r["evidence_ids_json"]),
                            "plan": json.loads(r["plan_json"]),
                            "updated_at": r["updated_at"],
                        }
                    )

            if "product_dossiers" in tables:
                for r in conn.execute(
                    "SELECT product_id, model_name, approx_price_range, created_at, updated_at FROM product_dossiers WHERE project_slug = ? ORDER BY updated_at DESC",
                    (slug,),
                ).fetchall():
                    d_fresh = self.evaluate_freshness(r["updated_at"], ref_time, thresholds)
                    dossiers.append(
                        {
                            "product_id": r["product_id"],
                            "model_name": r["model_name"],
                            "approx_price_range": r["approx_price_range"],
                            "created_at": r["created_at"],
                            "updated_at": r["updated_at"],
                            "freshness": d_fresh,
                        }
                    )

            if "content_pieces" in tables:
                for r in conn.execute(
                    "SELECT piece_id, product_id, content_format, status, payload_json, created_at, updated_at FROM content_pieces WHERE project_slug = ? ORDER BY created_at ASC",
                    (slug,),
                ).fetchall():
                    pieces.append(
                        {
                            "piece_id": r["piece_id"],
                            "product_id": r["product_id"],
                            "content_format": r["content_format"],
                            "status": r["status"],
                            "payload": json.loads(r["payload_json"]),
                            "created_at": r["created_at"],
                            "updated_at": r["updated_at"],
                        }
                    )

            if "content_scenes" in tables:
                for r in conn.execute(
                    "SELECT piece_id, scene_index, narrative_block, retry_count, unblock_reason FROM content_scenes WHERE project_slug = ? AND is_blocked = 1",
                    (slug,),
                ).fetchall():
                    blocked_scenes.append(dict(r))

            if "publishing_queue" in tables:
                for r in conn.execute(
                    "SELECT queue_id, piece_id, content_format, channel, target_account_id, scheduled_at, status, evidence_json, plan_json, failure_reason FROM publishing_queue WHERE project_slug = ? ORDER BY scheduled_at ASC, id ASC",
                    (slug,),
                ).fetchall():
                    ev = json.loads(r["evidence_json"]) if r["evidence_json"] else {}
                    pl = json.loads(r["plan_json"]) if r["plan_json"] else None
                    queue_items.append(
                        {
                            "queue_id": r["queue_id"],
                            "piece_id": r["piece_id"],
                            "content_format": r["content_format"],
                            "channel": r["channel"],
                            "target_account_id": r["target_account_id"],
                            "scheduled_at": r["scheduled_at"],
                            "status": r["status"],
                            "automation_status": ev.get("automation_status", "not_applicable"),
                            "native_ai_label_status": ev.get("native_ai_label_status", "not_applicable"),
                            "alerts": ev.get("alerts", []),
                            "evidence": ev,
                            "plan": pl,
                            "failure_reason": r["failure_reason"],
                        }
                    )

            if "social_metric_snapshots" in tables:
                for r in conn.execute(
                    "SELECT channel, account_id, period_start, period_end, created_at FROM social_metric_snapshots WHERE project_slug = ? ORDER BY created_at DESC",
                    (slug,),
                ).fetchall():
                    social_rows.append(dict(r))

            if "marketplace_imports" in tables:
                for r in conn.execute(
                    "SELECT import_id, marketplace, row_count, totals_json, created_at FROM marketplace_imports WHERE project_slug = ? ORDER BY created_at DESC",
                    (slug,),
                ).fetchall():
                    marketplace_imports.append(
                        {
                            "import_id": r["import_id"],
                            "marketplace": r["marketplace"],
                            "row_count": r["row_count"],
                            "totals": json.loads(r["totals_json"]),
                            "created_at": r["created_at"],
                        }
                    )

            if "research_consents" in tables:
                for r in conn.execute(
                    "SELECT consent_id, source, query_scope, purpose, approved_by_user, created_at, expires_at FROM research_consents WHERE project_slug = ? ORDER BY created_at DESC",
                    (slug,),
                ).fetchall():
                    consents.append({**dict(r), "approved_by_user": bool(r["approved_by_user"])})

            if "audit_log" in tables:
                for r in conn.execute(
                    "SELECT id, event_type, details_json, created_at FROM audit_log WHERE project_slug = ? ORDER BY id DESC LIMIT 100",
                    (slug,),
                ).fetchall():
                    audit_rows.append(
                        {
                            "id": r["id"],
                            "event_type": r["event_type"],
                            "details": json.loads(r["details_json"]),
                            "created_at": r["created_at"],
                        }
                    )

        quarantine_records: list[dict[str, Any]] = []
        q_dir = ws_resolved / "quarantine"
        if q_dir.is_dir():
            self._ensure_confined_file(ws_resolved, q_dir, "quarantine")
            for q_file in sorted(q_dir.glob("*.json")):
                self._ensure_confined_file(q_dir.resolve(), q_file, q_file.name)
                q_data = json.loads(q_file.read_text(encoding="utf-8"))
                q_data["trust_level"] = "untrusted"
                quarantine_records.append(q_data)

        thermometer_reports: dict[str, Any] = {}
        analytics_dir = ws_resolved / "exports" / "analytics"
        if analytics_dir.is_dir():
            for horizon in ("30_days", "60_days", "90_days"):
                rep_file = analytics_dir / f"analytics_{horizon}_report.json"
                if rep_file.is_file():
                    self._ensure_confined_file(ws_resolved, rep_file, rep_file.name)
                    thermometer_reports[horizon] = json.loads(rep_file.read_text(encoding="utf-8"))

        counts_by_status = {"draft": 0, "approved": 0, "rejected": 0}
        video_modes = {"image_local_edit": 0, "flow_clips_local_edit": 0}
        comment_automation_pieces: list[str] = []
        for pc in pieces:
            st = pc["status"]
            if st in counts_by_status:
                counts_by_status[st] += 1
            if pc["content_format"] == "reels_short":
                mode = str(pc["payload"].get("production_mode") or "image_local_edit")
                if mode in video_modes:
                    video_modes[mode] += 1
                if pc["payload"].get("comment_automation"):
                    comment_automation_pieces.append(pc["piece_id"])

        last_social_ts = social_rows[0]["created_at"] if social_rows else None
        last_mkt_ts = marketplace_imports[0]["created_at"] if marketplace_imports else None
        latest_dossier_ts = dossiers[0]["updated_at"] if dossiers else None

        freshness = {
            "social_collection": self.evaluate_freshness(last_social_ts, ref_time, thresholds),
            "marketplace_import": self.evaluate_freshness(last_mkt_ts, ref_time, thresholds),
            "product_dossiers": self.evaluate_freshness(latest_dossier_ts, ref_time, thresholds),
        }

        pending_alerts: list[dict[str, Any]] = []
        for qi in queue_items:
            if qi["status"] == "published" and qi["alerts"]:
                pending_alerts.append({"queue_id": qi["queue_id"], "alerts": qi["alerts"]})

        attention_items: list[dict[str, str]] = []
        for key, label in (
            ("social_collection", "Coleta social"),
            ("marketplace_import", "Importação de marketplace"),
            ("product_dossiers", "Dossiês de produto"),
        ):
            if freshness[key]["status"] in ("warning", "stale"):
                attention_items.append(
                    {
                        "kind": key,
                        "severity": "critical" if freshness[key]["status"] == "stale" else "warning",
                        "message": f"{label}: {freshness[key]['label']}",
                    }
                )
        for al in pending_alerts:
            attention_items.append(
                {
                    "kind": "post_publish_alert",
                    "severity": "critical",
                    "message": f"Alerta pós-publicação pendente em {al['queue_id']}",
                }
            )
        if blocked_scenes:
            attention_items.append(
                {
                    "kind": "finops_blocked",
                    "severity": "warning",
                    "message": f"{len(blocked_scenes)} cena(s) bloqueada(s) por limite FinOps",
                }
            )

        return {
            "project_slug": binding.project_slug,
            "mode": binding.mode.value,
            "brand_identity": brand_identity_payload,
            "attention_items": attention_items,
            "channels": {
                "binding": binding.to_dict(),
                "published_endpoints": published_endpoints,
                "channel_states": channel_states,
            },
            "content": {
                "total_pieces": len(pieces),
                "pieces": pieces,
                "counts_by_status": counts_by_status,
                "video_modes": video_modes,
                "finops_blocked_scenes": blocked_scenes,
                "product_dossiers": dossiers,
                "comment_automation_pieces": comment_automation_pieces,
            },
            "publishing": {
                "queue_items": queue_items,
                "pending_alerts": pending_alerts,
            },
            "analytics": {
                "last_social_collection_at": last_social_ts,
                "last_marketplace_import_at": last_mkt_ts,
                "social_snapshots_count": len(social_rows),
                "marketplace_imports_count": len(marketplace_imports),
                "freshness": freshness,
                "thermometer_reports": thermometer_reports,
            },
            "audit": {
                "audit_log": audit_rows,
                "consents": consents,
                "quarantine": quarantine_records,
            },
        }

    def collect_all(
        self,
        ref_time: datetime,
        thresholds: FreshnessThresholds,
    ) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        """Coleta todos os projetos válidos e isola os inválidos."""
        projects: list[dict[str, Any]] = []
        invalid_workspaces: list[dict[str, str]] = []

        if self.workspaces_dir.is_dir():
            for entry in sorted(self.workspaces_dir.iterdir(), key=lambda p: p.name):
                if not entry.is_dir() or entry.name.startswith(".") or entry.name == "_dashboard":
                    continue
                if not PROJECT_SLUG_PATTERN.fullmatch(entry.name):
                    continue
                try:
                    projects.append(
                        self.read_workspace_project(entry.name, entry, ref_time, thresholds)
                    )
                except (
                    sqlite3.DatabaseError,
                    json.JSONDecodeError,
                    OSError,
                    ValidationError,
                    PathTraversalError,
                ) as exc:
                    invalid_workspaces.append(
                        {
                            "project_slug": entry.name,
                            "reason": f"{type(exc).__name__}: {str(exc)[:180]}",
                        }
                    )

        return redact_secrets(projects), redact_secrets(invalid_workspaces)
