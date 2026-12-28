"""Motor determinístico das 7 dimensões estratégicas, WCAG 2.1 e exportação de dossiê."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import re
from typing import Any

from automation.core.contracts import ValidationError, WorkspaceMode
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore, resolve_confined_path

VALID_DIMENSIONS = (
    "business_core",
    "audience_profile",
    "voice_and_compliance",
    "market_intelligence",
    "editorial_and_goals",
    "brand_identity",
    "existing_account_audit",
)

HEX_COLOR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")
REQUIRED_PALETTE_ROLES = (
    "primary",
    "secondary",
    "bg_light",
    "bg_dark",
    "text_primary",
    "text_on_dark",
    "cta_bg",
    "cta_text",
)
WCAG_PAIRS = (
    ("text_primary", "bg_light"),
    ("text_on_dark", "bg_dark"),
    ("cta_text", "cta_bg"),
)
MIN_WCAG_CONTRAST = 4.5


def _relative_luminance(hex_color: str) -> float:
    if not isinstance(hex_color, str) or not HEX_COLOR_PATTERN.fullmatch(hex_color):
        raise ValidationError(f"Cor HEX inválida: '{hex_color}'. Esperado formato #RRGGBB.")
    r = int(hex_color[1:3], 16) / 255.0
    g = int(hex_color[3:5], 16) / 255.0
    b = int(hex_color[5:7], 16) / 255.0

    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def wcag_contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """Calcula razão de contraste WCAG 2.1 em Python Standard Library pura."""
    l1 = _relative_luminance(fg_hex)
    l2 = _relative_luminance(bg_hex)
    lighter, darker = (l1, l2) if l1 >= l2 else (l2, l1)
    return (lighter + 0.05) / (darker + 0.05)


def _require_non_empty_str(payload: dict[str, Any], key: str, dim: str) -> str:
    val = payload.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ValidationError(f"[{dim}] Campo obrigatório '{key}' ausente ou vazio.")
    return val.strip()


def _require_non_empty_list(payload: dict[str, Any], key: str, dim: str) -> list[Any]:
    val = payload.get(key)
    if not isinstance(val, list) or not val:
        raise ValidationError(f"[{dim}] Lista obrigatória '{key}' ausente ou vazia.")
    return val


def _require_number(payload: dict[str, Any], key: str, dim: str) -> float:
    val = payload.get(key)
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValidationError(f"[{dim}] Campo '{key}' deve ser numérico.")
    return float(val)


class StrategyEngine:
    """Gerencia validação, versionamento e exportação das 7 dimensões estratégicas."""

    def __init__(self, store: StateStore, guard: SecurityGuard) -> None:
        self.store = store
        self.guard = guard

    def _validate_dimension_name(self, dimension: str) -> None:
        if dimension not in VALID_DIMENSIONS:
            raise ValidationError(
                f"Dimensão estratégica desconhecida '{dimension}'. Válidas: {', '.join(VALID_DIMENSIONS)}."
            )

    def _validate_market_items_security(
        self, project_slug: str, payload: dict[str, Any], strict: bool
    ) -> None:
        items = payload.get("items")
        if items is None and not strict:
            return
        if not isinstance(items, list) or (strict and not items):
            raise ValidationError("[market_intelligence] Campo 'items' deve ser uma lista não vazia.")
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                raise ValidationError(f"[market_intelligence] Item {idx} deve ser um objeto.")
            classification = item.get("classification")
            if classification not in ("hipotese_interna", "evidencia_pesquisada"):
                raise ValidationError(
                    f"[market_intelligence] Item {idx} exige classification 'hipotese_interna' ou 'evidencia_pesquisada'."
                )
            if classification == "evidencia_pesquisada":
                self.guard.validate_market_evidence(
                    project_slug=project_slug,
                    source=str(item.get("source", "")),
                    query_scope=str(item.get("query_scope", "")),
                    purpose=str(item.get("purpose", "")),
                    quarantine_record_ids=tuple(str(x) for x in item.get("quarantine_record_ids", [])),
                    evidence_ids=tuple(str(x) for x in item.get("evidence_ids", [])),
                )

    def _validate_business_core_strict(self, payload: dict[str, Any]) -> None:
        dim = "business_core"
        for field in (
            "niche",
            "subniche",
            "micro_positioning",
            "unique_value_proposition",
            "price_disclosure_rules",
            "funnel_architecture",
        ):
            _require_non_empty_str(payload, field, dim)
        _require_non_empty_list(payload, "affiliate_programs", dim)
        comm = _require_number(payload, "estimated_avg_commission_pct", dim)
        if not (0.0 < comm <= 100.0):
            raise ValidationError(f"[{dim}] estimated_avg_commission_pct deve estar em (0, 100].")
        attr_days = _require_number(payload, "attribution_window_days", dim)
        if attr_days <= 0:
            raise ValidationError(f"[{dim}] attribution_window_days deve ser > 0.")
        t_min = _require_number(payload, "ticket_min", dim)
        t_max = _require_number(payload, "ticket_max", dim)
        if not (0.0 < t_min <= t_max):
            raise ValidationError(f"[{dim}] Faixa de ticket inválida: exige 0 < ticket_min <= ticket_max.")
        min_comm = _require_number(payload, "min_acceptable_commission", dim)
        if min_comm <= 0.0:
            raise ValidationError(f"[{dim}] min_acceptable_commission deve ser > 0.")

    def _validate_audience_profile_strict(self, payload: dict[str, Any]) -> None:
        dim = "audience_profile"
        for p_key in ("primary_persona", "secondary_persona"):
            persona = payload.get(p_key)
            if not isinstance(persona, dict) or not persona.get("name") or not persona.get("context"):
                raise ValidationError(f"[{dim}] Persona '{p_key}' incompleta.")
        for list_key in ("pains", "desires", "objections", "convincing_proofs"):
            _require_non_empty_list(payload, list_key, dim)
        lang_dict = payload.get("language_dictionary")
        if not isinstance(lang_dict, dict):
            raise ValidationError(f"[{dim}] 'language_dictionary' obrigatório.")
        _require_non_empty_list(lang_dict, "termos_usar", dim)
        _require_non_empty_list(lang_dict, "cliches_banir", dim)

    def _validate_voice_and_compliance_strict(self, payload: dict[str, Any]) -> None:
        dim = "voice_and_compliance"
        _require_non_empty_str(payload, "archetype", dim)
        formality = payload.get("formality_level")
        if isinstance(formality, bool) or not isinstance(formality, int) or not (1 <= formality <= 5):
            raise ValidationError(f"[{dim}] formality_level deve ser inteiro entre 1 e 5.")
        ppm = _require_number(payload, "narration_ppm", dim)
        if ppm <= 0:
            raise ValidationError(f"[{dim}] narration_ppm deve ser > 0.")
        _require_non_empty_list(payload, "do_rules", dim)
        _require_non_empty_list(payload, "dont_rules", dim)
        compliance = payload.get("compliance")
        if not isinstance(compliance, dict):
            raise ValidationError(f"[{dim}] Bloco 'compliance' obrigatório.")
        for flag in (
            "conar_disclosure",
            "no_unverified_claims",
            "ai_media_labeling",
            "product_factual_fidelity",
        ):
            if compliance.get(flag) is not True:
                raise ValidationError(f"[{dim}] Regra de compliance '{flag}' deve ser True.")

    def _validate_editorial_and_goals_strict(self, payload: dict[str, Any]) -> None:
        dim = "editorial_and_goals"
        pillars = _require_non_empty_list(payload, "pillars", dim)
        seen_names: set[str] = set()
        total_weight = 0.0
        for idx, pillar in enumerate(pillars):
            if not isinstance(pillar, dict):
                raise ValidationError(f"[{dim}] Pilar {idx} deve ser um objeto.")
            name = pillar.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValidationError(f"[{dim}] Pilar {idx} possui nome vazio.")
            norm_name = name.strip().lower()
            if norm_name in seen_names:
                raise ValidationError(f"[{dim}] Pilar duplicado: '{name.strip()}'.")
            seen_names.add(norm_name)
            weight = pillar.get("weight_pct")
            if isinstance(weight, bool) or not isinstance(weight, (int, float)) or float(weight) <= 0.0:
                raise ValidationError(f"[{dim}] Pilar '{name.strip()}' deve ter weight_pct > 0.")
            total_weight += float(weight)

        if abs(total_weight - 100.0) > 1e-6:
            raise ValidationError(
                f"[{dim}] Soma dos pesos percentuais dos pilares deve ser exatamente 100 (atual: {total_weight}).",
                details={"calculated_sum": total_weight},
            )

        cadence = payload.get("weekly_cadence")
        if not isinstance(cadence, dict) or not cadence:
            raise ValidationError(f"[{dim}] 'weekly_cadence' obrigatório.")
        goals = payload.get("goals")
        if not isinstance(goals, dict):
            raise ValidationError(f"[{dim}] 'goals' obrigatório.")
        for horizon in ("30_days", "60_days", "90_days"):
            h_data = goals.get(horizon)
            if not isinstance(h_data, dict) or not all(k in h_data for k in ("top", "middle", "bottom")):
                raise ValidationError(f"[{dim}] Meta '{horizon}' deve conter top, middle e bottom.")
        thresholds = payload.get("alert_thresholds")
        if not isinstance(thresholds, dict) or not thresholds:
            raise ValidationError(f"[{dim}] 'alert_thresholds' numéricos obrigatórios.")

    def _validate_brand_identity_strict(self, payload: dict[str, Any]) -> None:
        dim = "brand_identity"
        candidates = _require_non_empty_list(payload, "name_candidates", dim)
        if not (3 <= len(candidates) <= 5):
            raise ValidationError(f"[{dim}] 'name_candidates' deve ter entre 3 e 5 candidatos.")
        for idx, cand in enumerate(candidates):
            if not isinstance(cand, dict) or not cand.get("name") or not cand.get("rationale"):
                raise ValidationError(f"[{dim}] Candidato {idx} exige name e rationale.")
        _require_non_empty_str(payload, "selected_name", dim)

        ig_bio = _require_non_empty_str(payload, "instagram_bio", dim)
        if len(ig_bio) > 150:
            raise ValidationError(
                f"[{dim}] instagram_bio excede o limite de 150 caracteres ({len(ig_bio)}).",
                details={"length": len(ig_bio), "max_length": 150},
            )
        _require_non_empty_str(payload, "threads_bio", dim)
        _require_non_empty_str(payload, "facebook_description", dim)
        _require_non_empty_list(payload, "whatsapp_guided_texts", dim)
        _require_non_empty_str(payload, "typography_guidelines", dim)
        _require_non_empty_str(payload, "visual_direction", dim)

        palette = payload.get("palette")
        if not isinstance(palette, dict):
            raise ValidationError(f"[{dim}] 'palette' obrigatório.")
        for role in REQUIRED_PALETTE_ROLES:
            color = palette.get(role)
            if not isinstance(color, str) or not HEX_COLOR_PATTERN.fullmatch(color):
                raise ValidationError(
                    f"[{dim}] Papel de cor '{role}' inválido ou ausente: '{color}'."
                )
        for fg_role, bg_role in WCAG_PAIRS:
            ratio = wcag_contrast_ratio(palette[fg_role], palette[bg_role])
            if ratio < MIN_WCAG_CONTRAST:
                raise ValidationError(
                    f"[{dim}] Contraste WCAG insuficiente entre '{fg_role}' e '{bg_role}': {ratio:.2f} < {MIN_WCAG_CONTRAST}.",
                    details={"pair": [fg_role, bg_role], "ratio": round(ratio, 2), "min_ratio": MIN_WCAG_CONTRAST},
                )

    def _validate_existing_account_audit_strict(
        self, project_slug: str, payload: dict[str, Any]
    ) -> None:
        dim = "existing_account_audit"
        binding = self.store.load_binding(project_slug)
        if binding.mode == WorkspaceMode.ZERO:
            raise ValidationError(
                f"[{dim}] Auditoria de conta existente aplica-se apenas a projetos 'existing_readonly' ou 'existing_active'."
            )
        _require_non_empty_str(payload, "current_positioning", dim)
        _require_non_empty_list(payload, "bio_gaps", dim)
        _require_non_empty_list(payload, "transition_plan", dim)

    def save_draft(
        self, project_slug: str, dimension: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Salva rascunho com validação estrutural leve e bloqueio de evidencia_pesquisada inválida."""
        self._validate_dimension_name(dimension)
        if not isinstance(payload, dict) or not payload:
            raise ValidationError("Payload de rascunho deve ser um objeto JSON não vazio.")
        if dimension == "market_intelligence":
            self._validate_market_items_security(project_slug, payload, strict=False)
        return self.store.save_strategy_dimension(
            project_slug=project_slug,
            dimension=dimension,
            status="draft",
            payload=payload,
        )

    def approve_dimension(self, project_slug: str, dimension: str) -> dict[str, Any]:
        """Valida rigorosamente a dimensão atual e transiciona para approved."""
        self._validate_dimension_name(dimension)
        versions = self.store.get_dimension_versions(project_slug, dimension)
        target = versions["active_draft"] or versions["latest_approved"]
        if target is None:
            raise ValidationError(
                f"Nenhum rascunho encontrado para aprovar na dimensão '{dimension}'."
            )
        payload: dict[str, Any] = target["payload"]

        if dimension == "business_core":
            self._validate_business_core_strict(payload)
        elif dimension == "audience_profile":
            self._validate_audience_profile_strict(payload)
        elif dimension == "voice_and_compliance":
            self._validate_voice_and_compliance_strict(payload)
        elif dimension == "market_intelligence":
            self._validate_market_items_security(project_slug, payload, strict=True)
            _require_non_empty_list(payload, "seasonality", dimension)
            _require_non_empty_list(payload, "format_hypotheses", dimension)
        elif dimension == "editorial_and_goals":
            self._validate_editorial_and_goals_strict(payload)
        elif dimension == "brand_identity":
            self._validate_brand_identity_strict(payload)
        elif dimension == "existing_account_audit":
            self._validate_existing_account_audit_strict(project_slug, payload)

        return self.store.save_strategy_dimension(
            project_slug=project_slug,
            dimension=dimension,
            status="approved",
            payload=payload,
        )

    def export_dossier(self, project_slug: str) -> dict[str, str]:
        """Exporta dossier.json e dossier.md confinados em workspaces/<project_slug>/exports/."""
        ws_dir = self.store.workspace_dir(project_slug)
        exports_dir = resolve_confined_path(ws_dir, "exports")
        exports_dir.mkdir(parents=True, exist_ok=True)
        json_path = resolve_confined_path(exports_dir, "dossier.json")
        md_path = resolve_confined_path(exports_dir, "dossier.md")

        binding = self.store.load_binding(project_slug)
        dims_present = self.store.list_strategy_dimensions(project_slug)
        dimensions_data: dict[str, Any] = {}
        md_lines = [
            f"# Dossiê Estratégico — `{project_slug}`",
            "",
            f"- **Modo**: `{binding.mode.value}`",
            f"- **Exportado em**: `{datetime.now(timezone.utc).isoformat()}`",
            "",
        ]

        for dim in dims_present:
            versions = self.store.get_dimension_versions(project_slug, dim)
            latest_app = versions["latest_approved"]
            active_dr = versions["active_draft"]
            dimensions_data[dim] = {
                "latest_approved": latest_app,
                "active_draft": active_dr,
            }
            md_lines.append(f"## Dimensão: `{dim}`")
            if latest_app:
                md_lines.append(
                    f"- **Versão Oficial (`latest_approved`)**: `v{latest_app['version']}` (`{latest_app['status']}`)"
                )
            else:
                md_lines.append("- **Versão Oficial (`latest_approved`)**: nenhuma")
            if active_dr:
                md_lines.append(
                    f"- **Rascunho Ativo (`active_draft`)**: `v{active_dr['version']}` (`{active_dr['status']}`)"
                )
            md_lines.append("")

        dossier_payload = {
            "project_slug": project_slug,
            "mode": binding.mode.value,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "dimensions": dimensions_data,
        }
        json_path.write_text(
            json.dumps(dossier_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8", newline="\n")
        self.store.append_audit_log(
            project_slug,
            "STRATEGY_DOSSIER_EXPORTED",
            {"json_path": str(json_path), "md_path": str(md_path)},
        )
        return {"json_path": str(json_path), "md_path": str(md_path)}
