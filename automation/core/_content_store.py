"""Mixin de persistência SQLite para a esteira de produção de conteúdo (Feature 5)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from automation.core.contracts import ValidationError


def _content_utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ContentStoreMixin:
    """Métodos de persistência da Feature 5 no mesmo business.db do StateStore."""

    def _ensure_content_schema(self, db_path: Path) -> None:
        with self._connect(db_path) as conn:
            with conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS product_dossiers (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        product_id TEXT NOT NULL,
                        model_name TEXT NOT NULL,
                        specs_json TEXT NOT NULL,
                        physical_traits_json TEXT NOT NULL,
                        approx_price_range TEXT NOT NULL,
                        honest_limitation TEXT NOT NULL,
                        practical_tip TEXT NOT NULL,
                        affiliate_url TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE (project_slug, product_id)
                    );

                    CREATE TABLE IF NOT EXISTS content_pieces (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        piece_id TEXT NOT NULL,
                        product_id TEXT NOT NULL,
                        content_format TEXT NOT NULL,
                        status TEXT NOT NULL,
                        max_retries_per_scene INTEGER NOT NULL,
                        payload_json TEXT NOT NULL,
                        rejection_reason TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE (project_slug, piece_id)
                    );

                    CREATE TABLE IF NOT EXISTS content_scenes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        piece_id TEXT NOT NULL,
                        scene_index INTEGER NOT NULL,
                        narrative_block TEXT NOT NULL,
                        retry_count INTEGER NOT NULL DEFAULT 0,
                        is_blocked INTEGER NOT NULL DEFAULT 0,
                        unblock_reason TEXT,
                        payload_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE (project_slug, piece_id, scene_index)
                    );

                    CREATE TABLE IF NOT EXISTS content_media_layers (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        piece_id TEXT NOT NULL,
                        media_id TEXT NOT NULL,
                        layer TEXT NOT NULL,
                        scene_index INTEGER,
                        relative_path TEXT NOT NULL,
                        sha256 TEXT NOT NULL,
                        media_format TEXT NOT NULL,
                        width INTEGER,
                        height INTEGER,
                        duration_sec REAL,
                        status TEXT NOT NULL,
                        checklist_json TEXT NOT NULL,
                        rejection_reason TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE (project_slug, piece_id, media_id)
                    );
                    """
                )

    def save_product_dossier(
        self,
        *,
        project_slug: str,
        product_id: str,
        model_name: str,
        specs: dict[str, Any],
        physical_traits: dict[str, Any],
        approx_price_range: str,
        honest_limitation: str,
        practical_tip: str,
        affiliate_url: str,
    ) -> dict[str, Any]:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        now = _content_utc_now()
        specs_json = json.dumps(specs, ensure_ascii=False)
        traits_json = json.dumps(physical_traits, ensure_ascii=False)
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO product_dossiers (
                        project_slug, product_id, model_name, specs_json, physical_traits_json,
                        approx_price_range, honest_limitation, practical_tip, affiliate_url,
                        created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(project_slug, product_id) DO UPDATE SET
                        model_name = excluded.model_name,
                        specs_json = excluded.specs_json,
                        physical_traits_json = excluded.physical_traits_json,
                        approx_price_range = excluded.approx_price_range,
                        honest_limitation = excluded.honest_limitation,
                        practical_tip = excluded.practical_tip,
                        affiliate_url = excluded.affiliate_url,
                        updated_at = excluded.updated_at
                    """,
                    (
                        project_slug,
                        product_id,
                        model_name,
                        specs_json,
                        traits_json,
                        approx_price_range,
                        honest_limitation,
                        practical_tip,
                        affiliate_url,
                        now,
                        now,
                    ),
                )
        self.append_audit_log(
            project_slug,
            "PRODUCT_DOSSIER_SAVED",
            {"product_id": product_id, "model_name": model_name},
        )
        record = self.get_product_dossier(project_slug, product_id)
        assert record is not None
        return record

    def get_product_dossier(self, project_slug: str, product_id: str) -> dict[str, Any] | None:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        with self._connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT project_slug, product_id, model_name, specs_json, physical_traits_json,
                       approx_price_range, honest_limitation, practical_tip, affiliate_url,
                       created_at, updated_at
                FROM product_dossiers
                WHERE project_slug = ? AND product_id = ?
                """,
                (project_slug, product_id),
            ).fetchone()
        if row is None:
            return None
        return {
            "project_slug": row["project_slug"],
            "product_id": row["product_id"],
            "model_name": row["model_name"],
            "specs": json.loads(row["specs_json"]),
            "physical_traits": json.loads(row["physical_traits_json"]),
            "approx_price_range": row["approx_price_range"],
            "honest_limitation": row["honest_limitation"],
            "practical_tip": row["practical_tip"],
            "affiliate_url": row["affiliate_url"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def create_content_piece_record(
        self,
        *,
        project_slug: str,
        piece_id: str,
        product_id: str,
        content_format: str,
        max_retries_per_scene: int,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        if self.get_content_piece(project_slug, piece_id) is not None:
            raise ValidationError(f"piece_id '{piece_id}' já existe no projeto '{project_slug}'.")
        now = _content_utc_now()
        payload_json = json.dumps(payload, ensure_ascii=False)
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO content_pieces (
                        project_slug, piece_id, product_id, content_format, status,
                        max_retries_per_scene, payload_json, rejection_reason, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, 'draft', ?, ?, NULL, ?, ?)
                    """,
                    (
                        project_slug,
                        piece_id,
                        product_id,
                        content_format,
                        max_retries_per_scene,
                        payload_json,
                        now,
                        now,
                    ),
                )
        self.append_audit_log(
            project_slug,
            "CONTENT_PIECE_CREATED",
            {"piece_id": piece_id, "product_id": product_id, "content_format": content_format},
        )
        record = self.get_content_piece(project_slug, piece_id)
        assert record is not None
        return record

    def get_content_piece(self, project_slug: str, piece_id: str) -> dict[str, Any] | None:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        with self._connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT project_slug, piece_id, product_id, content_format, status,
                       max_retries_per_scene, payload_json, rejection_reason, created_at, updated_at
                FROM content_pieces
                WHERE project_slug = ? AND piece_id = ?
                """,
                (project_slug, piece_id),
            ).fetchone()
        if row is None:
            return None
        return {
            "project_slug": row["project_slug"],
            "piece_id": row["piece_id"],
            "product_id": row["product_id"],
            "content_format": row["content_format"],
            "status": row["status"],
            "max_retries_per_scene": int(row["max_retries_per_scene"]),
            "payload": json.loads(row["payload_json"]),
            "rejection_reason": row["rejection_reason"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_content_pieces(
        self, project_slug: str, *, status_filter: str | None = None
    ) -> list[dict[str, Any]]:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        with self._connect(db_path) as conn:
            if status_filter is not None:
                rows = conn.execute(
                    """
                    SELECT piece_id FROM content_pieces
                    WHERE project_slug = ? AND status = ?
                    ORDER BY created_at ASC, piece_id ASC
                    """,
                    (project_slug, status_filter),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT piece_id FROM content_pieces
                    WHERE project_slug = ?
                    ORDER BY created_at ASC, piece_id ASC
                    """,
                    (project_slug,),
                ).fetchall()
        results: list[dict[str, Any]] = []
        for r in rows:
            item = self.get_content_piece(project_slug, str(r["piece_id"]))
            if item is not None:
                results.append(item)
        return results

    def update_content_piece_status(
        self,
        *,
        project_slug: str,
        piece_id: str,
        status: str,
        rejection_reason: str | None,
    ) -> dict[str, Any]:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        now = _content_utc_now()
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    UPDATE content_pieces
                    SET status = ?, rejection_reason = ?, updated_at = ?
                    WHERE project_slug = ? AND piece_id = ?
                    """,
                    (status, rejection_reason, now, project_slug, piece_id),
                )
        self.append_audit_log(
            project_slug,
            "CONTENT_PIECE_STATUS_CHANGED",
            {"piece_id": piece_id, "status": status, "rejection_reason": rejection_reason},
        )
        record = self.get_content_piece(project_slug, piece_id)
        assert record is not None
        return record

    def save_content_scenes(
        self, *, project_slug: str, piece_id: str, scenes: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        now = _content_utc_now()
        with self._connect(db_path) as conn:
            with conn:
                for scene in scenes:
                    idx = int(scene["scene_index"])
                    block = str(scene.get("narrative_block", ""))
                    conn.execute(
                        """
                        INSERT INTO content_scenes (
                            project_slug, piece_id, scene_index, narrative_block,
                            retry_count, is_blocked, unblock_reason, payload_json, updated_at
                        )
                        VALUES (?, ?, ?, ?, 0, 0, NULL, ?, ?)
                        ON CONFLICT(project_slug, piece_id, scene_index) DO UPDATE SET
                            narrative_block = excluded.narrative_block,
                            payload_json = excluded.payload_json,
                            updated_at = excluded.updated_at
                        """,
                        (project_slug, piece_id, idx, block, json.dumps(scene, ensure_ascii=False), now),
                    )
        return self.list_content_scenes(project_slug, piece_id)

    def get_content_scene(
        self, project_slug: str, piece_id: str, scene_index: int
    ) -> dict[str, Any] | None:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        with self._connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT project_slug, piece_id, scene_index, narrative_block,
                       retry_count, is_blocked, unblock_reason, payload_json, updated_at
                FROM content_scenes
                WHERE project_slug = ? AND piece_id = ? AND scene_index = ?
                """,
                (project_slug, piece_id, scene_index),
            ).fetchone()
        if row is None:
            return None
        return {
            "project_slug": row["project_slug"],
            "piece_id": row["piece_id"],
            "scene_index": int(row["scene_index"]),
            "narrative_block": row["narrative_block"],
            "retry_count": int(row["retry_count"]),
            "is_blocked": bool(row["is_blocked"]),
            "unblock_reason": row["unblock_reason"],
            "payload": json.loads(row["payload_json"]),
            "updated_at": row["updated_at"],
        }

    def list_content_scenes(self, project_slug: str, piece_id: str) -> list[dict[str, Any]]:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        with self._connect(db_path) as conn:
            rows = conn.execute(
                """
                SELECT scene_index FROM content_scenes
                WHERE project_slug = ? AND piece_id = ?
                ORDER BY scene_index ASC
                """,
                (project_slug, piece_id),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for r in rows:
            sc = self.get_content_scene(project_slug, piece_id, int(r["scene_index"]))
            if sc is not None:
                results.append(sc)
        return results

    def increment_scene_retry(
        self, project_slug: str, piece_id: str, scene_index: int, *, max_retries: int
    ) -> dict[str, Any]:
        scene = self.get_content_scene(project_slug, piece_id, scene_index)
        if scene is None:
            raise ValidationError(f"Cena {scene_index} não encontrada em '{piece_id}'.")
        new_count = scene["retry_count"] + 1
        blocked = 1 if new_count >= max_retries else 0
        now = _content_utc_now()
        db_path = self._db_path(project_slug)
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    UPDATE content_scenes
                    SET retry_count = ?, is_blocked = ?, updated_at = ?
                    WHERE project_slug = ? AND piece_id = ? AND scene_index = ?
                    """,
                    (new_count, blocked, now, project_slug, piece_id, scene_index),
                )
        self.append_audit_log(
            project_slug,
            "CONTENT_SCENE_RETRY_INCREMENTED",
            {
                "piece_id": piece_id,
                "scene_index": scene_index,
                "retry_count": new_count,
                "is_blocked": bool(blocked),
                "max_retries_per_scene": max_retries,
            },
        )
        updated = self.get_content_scene(project_slug, piece_id, scene_index)
        assert updated is not None
        return updated

    def unblock_scene_record(
        self, project_slug: str, piece_id: str, scene_index: int, *, reason: str
    ) -> dict[str, Any]:
        scene = self.get_content_scene(project_slug, piece_id, scene_index)
        if scene is None:
            raise ValidationError(f"Cena {scene_index} não encontrada em '{piece_id}'.")
        now = _content_utc_now()
        db_path = self._db_path(project_slug)
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    UPDATE content_scenes
                    SET retry_count = 0, is_blocked = 0, unblock_reason = ?, updated_at = ?
                    WHERE project_slug = ? AND piece_id = ? AND scene_index = ?
                    """,
                    (reason, now, project_slug, piece_id, scene_index),
                )
        self.append_audit_log(
            project_slug,
            "CONTENT_SCENE_UNBLOCKED",
            {"piece_id": piece_id, "scene_index": scene_index, "reason": reason},
        )
        updated = self.get_content_scene(project_slug, piece_id, scene_index)
        assert updated is not None
        return updated

    def save_content_media_layer(
        self,
        *,
        project_slug: str,
        piece_id: str,
        media_id: str,
        layer: str,
        scene_index: int | None,
        relative_path: str,
        sha256: str,
        media_format: str,
        width: int | None,
        height: int | None,
        duration_sec: float | None,
        checklist: dict[str, Any],
    ) -> dict[str, Any]:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        now = _content_utc_now()
        checklist_json = json.dumps(checklist, ensure_ascii=False)
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO content_media_layers (
                        project_slug, piece_id, media_id, layer, scene_index,
                        relative_path, sha256, media_format, width, height, duration_sec,
                        status, checklist_json, rejection_reason, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'registered', ?, NULL, ?, ?)
                    ON CONFLICT(project_slug, piece_id, media_id) DO UPDATE SET
                        layer = excluded.layer,
                        scene_index = excluded.scene_index,
                        relative_path = excluded.relative_path,
                        sha256 = excluded.sha256,
                        media_format = excluded.media_format,
                        width = excluded.width,
                        height = excluded.height,
                        duration_sec = excluded.duration_sec,
                        status = 'registered',
                        checklist_json = excluded.checklist_json,
                        rejection_reason = NULL,
                        updated_at = excluded.updated_at
                    """,
                    (
                        project_slug,
                        piece_id,
                        media_id,
                        layer,
                        scene_index,
                        relative_path,
                        sha256,
                        media_format,
                        width,
                        height,
                        duration_sec,
                        checklist_json,
                        now,
                        now,
                    ),
                )
        self.append_audit_log(
            project_slug,
            "CONTENT_MEDIA_REGISTERED",
            {
                "piece_id": piece_id,
                "media_id": media_id,
                "layer": layer,
                "scene_index": scene_index,
                "sha256": sha256,
            },
        )
        record = self.get_content_media_layer(project_slug, piece_id, media_id)
        assert record is not None
        return record

    def get_content_media_layer(
        self, project_slug: str, piece_id: str, media_id: str
    ) -> dict[str, Any] | None:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        with self._connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT project_slug, piece_id, media_id, layer, scene_index,
                       relative_path, sha256, media_format, width, height, duration_sec,
                       status, checklist_json, rejection_reason, created_at, updated_at
                FROM content_media_layers
                WHERE project_slug = ? AND piece_id = ? AND media_id = ?
                """,
                (project_slug, piece_id, media_id),
            ).fetchone()
        if row is None:
            return None
        return {
            "project_slug": row["project_slug"],
            "piece_id": row["piece_id"],
            "media_id": row["media_id"],
            "layer": row["layer"],
            "scene_index": int(row["scene_index"]) if row["scene_index"] is not None else None,
            "relative_path": row["relative_path"],
            "sha256": row["sha256"],
            "media_format": row["media_format"],
            "width": int(row["width"]) if row["width"] is not None else None,
            "height": int(row["height"]) if row["height"] is not None else None,
            "duration_sec": float(row["duration_sec"]) if row["duration_sec"] is not None else None,
            "status": row["status"],
            "checklist": json.loads(row["checklist_json"]),
            "rejection_reason": row["rejection_reason"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_content_media_layers(
        self,
        project_slug: str,
        piece_id: str,
        *,
        layer: str | None = None,
        scene_index: int | None = None,
    ) -> list[dict[str, Any]]:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        clauses = ["project_slug = ?", "piece_id = ?"]
        params: list[Any] = [project_slug, piece_id]
        if layer is not None:
            clauses.append("layer = ?")
            params.append(layer)
        if scene_index is not None:
            clauses.append("scene_index = ?")
            params.append(scene_index)
        query = (
            "SELECT media_id FROM content_media_layers WHERE "
            + " AND ".join(clauses)
            + " ORDER BY created_at ASC, media_id ASC"
        )
        with self._connect(db_path) as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
        results: list[dict[str, Any]] = []
        for r in rows:
            item = self.get_content_media_layer(project_slug, piece_id, str(r["media_id"]))
            if item is not None:
                results.append(item)
        return results

    def update_content_media_layer_status(
        self,
        *,
        project_slug: str,
        piece_id: str,
        media_id: str,
        status: str,
        rejection_reason: str | None,
    ) -> dict[str, Any]:
        db_path = self._db_path(project_slug)
        self._ensure_content_schema(db_path)
        now = _content_utc_now()
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    UPDATE content_media_layers
                    SET status = ?, rejection_reason = ?, updated_at = ?
                    WHERE project_slug = ? AND piece_id = ? AND media_id = ?
                    """,
                    (status, rejection_reason, now, project_slug, piece_id, media_id),
                )
        self.append_audit_log(
            project_slug,
            "CONTENT_MEDIA_REVIEWED",
            {
                "piece_id": piece_id,
                "media_id": media_id,
                "status": status,
                "rejection_reason": rejection_reason,
            },
        )
        record = self.get_content_media_layer(project_slug, piece_id, media_id)
        assert record is not None
        return record
