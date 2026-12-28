"""Motor determinístico da esteira de produção de conteúdo e vídeo (Feature 5)."""

from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlparse, urlsplit
import uuid

from automation.core.contracts import ValidationError
from automation.core.media_inspect import (
    inspect_image_dimensions,
    inspect_video_duration,
    validate_vertical_9_16,
)
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore, resolve_confined_path
from automation.core.strategy_engine import wcag_contrast_ratio

REQUIRED_STRATEGY_DIMENSIONS = (
    "business_core",
    "audience_profile",
    "voice_and_compliance",
    "brand_identity",
)
VALID_CONTENT_FORMATS = ("reels_short", "carousel", "threads_post")
MANDATORY_REELS_BLOCKS = (
    "hook_0_3s",
    "product_value",
    "physical_demo",
    "specs_benefit",
    "honesty_emotion",
    "verdict_cta",
)
VALID_MEDIA_LAYERS = ("scene_image", "overlay_art", "scene_clip", "final_video")
DEFAULT_AUTOMATION_PROVIDER = "manychat_free"
DEFAULT_AUTOMATION_ACTIVATION_MODE = "post_publish_specific_reel"
VALID_AUTOMATION_ACTIVATION_MODES = ("post_publish_specific_reel", "pre_publish")
AFFILIATE_DISCLOSURE_MARKERS = (
    "#publi",
    "publicidade",
    "link de afiliado",
    "afiliado",
    "parceria paga",
)
_COMMENT_TRIGGER_RE = re.compile(
    r"\b(?:comente|comenta|digite|escreva|mande\s+nos\s+coment[aá]rios)\b",
    re.IGNORECASE,
)
_DM_LINK_PROMISE_RE = re.compile(
    r"\b(?:link|dm|direct|inbox|te\s+envio|envio\s+no\s+direct|mando\s+no\s+direct|receber\s+o\s+link|receba\s+o\s+link)\b",
    re.IGNORECASE,
)
VALID_PRODUCTION_MODES = ("image_local_edit", "flow_clips_local_edit")
DEFAULT_VIDEO_PRODUCTION_MODE = "image_local_edit"
DEFAULT_VIDEO_SPEC: dict[str, Any] = {
    "product_fidelity": {
        "identical_to_listing": True,
        "require_same_day_listing_recheck": True,
        "require_dimensions_capacity_material_color": True,
        "allow_price_in_video": False,
        "product_main_focus_multiple_angles": True,
        "prohibit_single_image_loop": True,
        "respect_basic_physics": True,
        "prohibit_invented_features": True,
    },
    "script_narration": {
        "structure": "light_hero_journey",
        "required_beats": [
            "problem",
            "discovery",
            "size_and_capacity",
            "honest_limitation",
            "verdict_with_score",
            "keyword_cta",
        ],
        "explain_function_and_size_in_audio": True,
        "coherent_audience_language": True,
        "spell_out_measurements_in_speech": True,
        "ensure_cta_pronunciation": True,
        "phrase_by_phrase_measured_duration": True,
    },
    "motion_zoom": {
        "strategic_moderate_zoom": True,
        "lateral_slide_enabled": False,
        "high_res_render_before_zoom": True,
        "extend_video_beyond_narration": True,
    },
    "visual_overlays": {
        "minimalist_one_info_per_beat": True,
        "animation": "rise_fade_in_and_fade_out_synced",
        "clean_font_semitransparent_bg_with_padding": True,
        "require_publi_first_screen": True,
        "require_ai_disclosure_badge": True,
    },
    "accessibility_subtitles": {
        "exact_phrase_synced_by_measured_duration": True,
        "subtitle_bg_enabled": False,
        "font_color": "white",
        "outline_style": "thin_dark_with_light_shadow",
        "avoid_overlapping_overlays_and_badges": True,
    },
    "audio": {
        "narration_language": "pt-BR",
        "voice_foreground": True,
        "lofi_track_policy": "free_original_audible",
        "lofi_volume_ratio": 0.5,
    },
}
DEFAULT_PPM_MIN = 120.0
DEFAULT_PPM_MAX = 165.0
FIXED_PRICE_PATTERNS = (
    re.compile(r"\bpre[cç]o\s+fixo\b", re.IGNORECASE),
    re.compile(r"\bvalor\s+fixo\b", re.IGNORECASE),
    re.compile(r"\bgarantido\s+por\b", re.IGNORECASE),
    re.compile(r"\bexatamente\s+r\$", re.IGNORECASE),
)
EXPLICIT_VIDEO_PRICE_PATTERNS = (
    re.compile(r"r\$\s*\d", re.IGNORECASE),
    re.compile(r"\bbrl\s*\d", re.IGNORECASE),
    re.compile(r"\b\d+(?:[.,]\d+)?\s*reais\b", re.IGNORECASE),
)


def _resolve_production_mode(raw_mode: Any) -> str:
    mode = DEFAULT_VIDEO_PRODUCTION_MODE if raw_mode is None else raw_mode
    if not isinstance(mode, str) or mode not in VALID_PRODUCTION_MODES:
        raise ValidationError(
            f"[reels_short] 'production_mode' inválido ({raw_mode!r}). "
            f"Válidos: {', '.join(VALID_PRODUCTION_MODES)}."
        )
    return mode


def _validate_video_spec_value(section: str, key: str, default_val: Any, override_val: Any) -> Any:
    if isinstance(default_val, bool):
        if not isinstance(override_val, bool):
            raise ValidationError(f"[video_spec.{section}.{key}] Deve ser booleano.")
        return override_val
    if isinstance(default_val, (int, float)):
        if (
            isinstance(override_val, bool)
            or not isinstance(override_val, (int, float))
            or not math.isfinite(float(override_val))
        ):
            raise ValidationError(f"[video_spec.{section}.{key}] Deve ser número finito.")
        return float(override_val)
    if isinstance(default_val, str):
        if not isinstance(override_val, str) or not override_val.strip():
            raise ValidationError(f"[video_spec.{section}.{key}] Deve ser string não vazia.")
        return override_val.strip()
    if isinstance(default_val, list):
        if not isinstance(override_val, list) or not override_val:
            raise ValidationError(f"[video_spec.{section}.{key}] Deve ser lista não vazia.")
        cleaned: list[str] = []
        for item in override_val:
            if not isinstance(item, str) or not item.strip():
                raise ValidationError(
                    f"[video_spec.{section}.{key}] Todos os itens da lista devem ser strings não vazias."
                )
            cleaned.append(item.strip())
        return cleaned
    raise ValidationError(f"[video_spec.{section}.{key}] Tipo padrão não suportado.")


def _validate_video_spec_guardrails(spec: dict[str, Any]) -> None:
    if spec["product_fidelity"]["allow_price_in_video"] is not False:
        raise ValidationError("[video_spec] Trava obrigatória: 'allow_price_in_video' deve ser False.")
    if spec["motion_zoom"]["lateral_slide_enabled"] is not False:
        raise ValidationError("[video_spec] Trava obrigatória: 'lateral_slide_enabled' deve ser False.")
    if spec["visual_overlays"]["require_publi_first_screen"] is not True:
        raise ValidationError(
            "[video_spec] Trava obrigatória: 'require_publi_first_screen' deve ser True."
        )
    if spec["visual_overlays"]["require_ai_disclosure_badge"] is not True:
        raise ValidationError(
            "[video_spec] Trava obrigatória: 'require_ai_disclosure_badge' deve ser True."
        )
    if spec["accessibility_subtitles"]["subtitle_bg_enabled"] is not False:
        raise ValidationError("[video_spec] Trava obrigatória: 'subtitle_bg_enabled' deve ser False.")
    ratio = spec["audio"]["lofi_volume_ratio"]
    if (
        isinstance(ratio, bool)
        or not isinstance(ratio, (int, float))
        or not math.isfinite(float(ratio))
        or not (0.0 < float(ratio) <= 1.0)
    ):
        raise ValidationError(
            "[video_spec] Trava obrigatória: 'lofi_volume_ratio' deve estar entre > 0.0 e <= 1.0."
        )


def _resolve_video_spec(raw_override: Any) -> dict[str, Any]:
    resolved = copy.deepcopy(DEFAULT_VIDEO_SPEC)
    if raw_override is None:
        return resolved
    if not isinstance(raw_override, dict):
        raise ValidationError("[video_spec] Deve ser um objeto JSON.")
    for section_key, section_val in raw_override.items():
        if section_key not in resolved:
            raise ValidationError(f"[video_spec] Seção desconhecida '{section_key}'.")
        default_section = resolved[section_key]
        if not isinstance(section_val, dict):
            raise ValidationError(f"[video_spec.{section_key}] Deve ser um objeto JSON.")
        for key, val in section_val.items():
            if key not in default_section:
                raise ValidationError(f"[video_spec.{section_key}] Chave desconhecida '{key}'.")
            default_section[key] = _validate_video_spec_value(
                section_key, key, default_section[key], val
            )
    _validate_video_spec_guardrails(resolved)
    return resolved


def _validate_no_explicit_price_in_video(texts: list[str], source_label: str) -> None:
    for text in texts:
        for pat in EXPLICIT_VIDEO_PRICE_PATTERNS:
            if pat.search(text):
                raise ValidationError(
                    f"[reels_short] Valor monetário/preço explícito proibido em {source_label}: '{text}'."
                )


def _require_non_empty_str(data: dict[str, Any], key: str, ctx: str) -> str:
    val = data.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ValidationError(f"[{ctx}] Campo obrigatório '{key}' ausente ou vazio.")
    return val.strip()


def _validate_strict_https_url(url: str, field_name: str = "affiliate_url") -> str:
    if not isinstance(url, str) or not url.strip():
        raise ValidationError(f"URL obrigatória '{field_name}' ausente ou vazia.")
    if any(ch.isspace() for ch in url):
        raise ValidationError(f"URL '{field_name}' não pode conter espaços ou caracteres de controle.")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.netloc or "@" in parsed.netloc:
        raise ValidationError(
            f"URL '{field_name}' inválida: exige esquema 'https://', host não vazio e sem '@'."
        )
    return url


def _compute_file_sha256(file_path: Path) -> str:
    return hashlib.sha256(file_path.read_bytes()).hexdigest()


def detect_keyword_dm_cta(payload: dict[str, Any]) -> bool:
    """Detecta promessa de envio de link/DM por comentário com palavra-chave em reels_short."""
    candidates: list[str] = []
    blocks = payload.get("narrative_blocks")
    if isinstance(blocks, dict):
        for val in blocks.values():
            if isinstance(val, str):
                candidates.append(val)

    caption = payload.get("caption")
    if isinstance(caption, dict):
        cap_text = caption.get("text")
        if isinstance(cap_text, str):
            candidates.append(cap_text)
    elif isinstance(caption, str):
        candidates.append(caption)

    overlays = payload.get("overlays")
    if isinstance(overlays, list):
        for ov in overlays:
            if isinstance(ov, dict) and isinstance(ov.get("text"), str):
                candidates.append(ov["text"])

    return any(
        _COMMENT_TRIGGER_RE.search(text) and _DM_LINK_PROMISE_RE.search(text)
        for text in candidates
    )


def validate_comment_automation_contract(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Valida condicionalmente o contrato comment_automation de reels_short."""
    raw = payload.get("comment_automation")
    if raw is None:
        if detect_keyword_dm_cta(payload):
            raise ValidationError(
                "[reels_short] CTA de comentário por palavra-chave exige contrato 'comment_automation' válido."
            )
        return None

    if not isinstance(raw, dict):
        raise ValidationError("[comment_automation] Contrato deve ser um objeto JSON.")

    raw_keyword = raw.get("keyword")
    if not isinstance(raw_keyword, str) or not raw_keyword.strip():
        raise ValidationError("[comment_automation.keyword] Deve ser uma string não vazia.")
    keyword = raw_keyword.strip()

    raw_url = raw.get("target_url")
    if not isinstance(raw_url, str) or not raw_url.strip():
        raise ValidationError("[comment_automation.target_url] Deve ser uma URL https:// válida.")
    target_url = raw_url.strip()
    if any(ch.isspace() for ch in target_url):
        raise ValidationError("[comment_automation.target_url] URL não pode conter espaços.")
    parsed = urlparse(target_url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValidationError("[comment_automation.target_url] Deve usar esquema 'https://' e domínio válido.")

    raw_dm = raw.get("dm_message")
    if not isinstance(raw_dm, str) or not raw_dm.strip():
        raise ValidationError("[comment_automation.dm_message] Deve ser uma string não vazia.")
    dm_message = raw_dm.strip()
    dm_lower = dm_message.lower()
    if not any(marker in dm_lower for marker in AFFILIATE_DISCLOSURE_MARKERS):
        raise ValidationError(
            "[comment_automation.dm_message] Mensagem de DM deve identificar publicidade de afiliado (#publi, publicidade, link de afiliado, afiliado ou parceria paga)."
        )

    raw_provider = raw.get("provider", DEFAULT_AUTOMATION_PROVIDER)
    if not isinstance(raw_provider, str) or not raw_provider.strip():
        raise ValidationError("[comment_automation.provider] Deve ser uma string não vazia.")
    provider_clean = raw_provider.strip()
    is_free_provider = provider_clean.lower() == DEFAULT_AUTOMATION_PROVIDER
    provider = DEFAULT_AUTOMATION_PROVIDER if is_free_provider else provider_clean

    raw_mode = raw.get("activation_mode", DEFAULT_AUTOMATION_ACTIVATION_MODE)
    if not isinstance(raw_mode, str) or raw_mode not in VALID_AUTOMATION_ACTIVATION_MODES:
        raise ValidationError(
            f"[comment_automation.activation_mode] Modo inválido '{raw_mode}'. Válidos: {', '.join(VALID_AUTOMATION_ACTIVATION_MODES)}."
        )

    allow_paid = raw.get("allow_paid_pre_publish", False)
    confirmed_paid = raw.get("operator_confirmed_paid_plan", False)
    if raw_mode == "pre_publish":
        if is_free_provider:
            raise ValidationError(
                "[comment_automation] Plano gratuito 'manychat_free' não suporta activation_mode='pre_publish'; use 'post_publish_specific_reel'."
            )
        if allow_paid is not True or confirmed_paid is not True:
            raise ValidationError(
                "[comment_automation] Modo 'pre_publish' pago exige allow_paid_pre_publish=True e operator_confirmed_paid_plan=True."
            )
    else:
        if not isinstance(allow_paid, bool) or not isinstance(confirmed_paid, bool):
            raise ValidationError(
                "[comment_automation] 'allow_paid_pre_publish' e 'operator_confirmed_paid_plan' devem ser booleanos."
            )

    return {
        "keyword": keyword,
        "target_url": target_url,
        "dm_message": dm_message,
        "provider": provider,
        "activation_mode": raw_mode,
        "allow_paid_pre_publish": allow_paid is True,
        "operator_confirmed_paid_plan": confirmed_paid is True,
    }


class ContentProductionEngine:
    """Orquestra dossiê factual de produto, roteiro/artes/legenda, FinOps e 3 camadas de mídia."""

    def __init__(self, store: StateStore, guard: SecurityGuard) -> None:
        self.store = store
        self.guard = guard

    def _load_approved_strategy_context(self, project_slug: str) -> dict[str, dict[str, Any]]:
        context: dict[str, dict[str, Any]] = {}
        for dim in REQUIRED_STRATEGY_DIMENSIONS:
            versions = self.store.get_dimension_versions(project_slug, dim)
            approved = versions.get("latest_approved")
            if approved is None:
                raise ValidationError(
                    f"Pré-condição ausente: dimensão '{dim}' não possui versão 'approved' em business.db."
                )
            context[dim] = approved["payload"]
        return context

    def _validate_funnel_coherence(
        self, project_slug: str, payload: dict[str, Any], brand_payload: dict[str, Any]
    ) -> None:
        cta_text = _require_non_empty_str(payload, "cta_text", "content_piece")
        _ = brand_payload.get("instagram_bio", "")
        endpoint = self.store.get_published_endpoint(project_slug, "cloudflare_pages")
        funnel_url = payload.get("funnel_url")
        if endpoint is not None and funnel_url is not None:
            _validate_strict_https_url(str(funnel_url), "funnel_url")
            pub_host = urlsplit(str(endpoint["url"])).netloc.lower()
            req_host = urlsplit(str(funnel_url)).netloc.lower()
            if pub_host and req_host != pub_host:
                raise ValidationError(
                    f"Falha de message match: funnel_url '{funnel_url}' diverge da URL publicada '{endpoint['url']}'."
                )
        if "compre já" in cta_text.lower():
            raise ValidationError("CTA viola regra consultiva de baixo atrito.")

    def save_product_dossier(self, project_slug: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._load_approved_strategy_context(project_slug)
        product_id = _require_non_empty_str(payload, "product_id", "product_dossier")
        model_name = _require_non_empty_str(payload, "model_name", "product_dossier")
        specs = payload.get("specs")
        if not isinstance(specs, dict) or not specs:
            raise ValidationError("[product_dossier] 'specs' deve ser um objeto JSON não vazio.")
        physical_traits = payload.get("physical_traits")
        if not isinstance(physical_traits, dict) or not physical_traits:
            raise ValidationError("[product_dossier] 'physical_traits' deve ser um objeto JSON não vazio.")
        approx_price_range = _require_non_empty_str(payload, "approx_price_range", "product_dossier")
        for pat in FIXED_PRICE_PATTERNS:
            if pat.search(approx_price_range):
                raise ValidationError(
                    "[product_dossier] 'approx_price_range' não pode prometer preço fixo."
                )
        honest_limitation = _require_non_empty_str(payload, "honest_limitation", "product_dossier")
        practical_tip = _require_non_empty_str(payload, "practical_tip", "product_dossier")
        affiliate_url = _validate_strict_https_url(
            str(payload.get("affiliate_url", "")), "affiliate_url"
        )

        return self.store.save_product_dossier(
            project_slug=project_slug,
            product_id=product_id,
            model_name=model_name,
            specs=specs,
            physical_traits=physical_traits,
            approx_price_range=approx_price_range,
            honest_limitation=honest_limitation,
            practical_tip=practical_tip,
            affiliate_url=affiliate_url,
        )

    def _scan_banned_cliches(self, texts: list[str], banned: list[str]) -> None:
        normalized_banned = [str(b).strip().lower() for b in banned if str(b).strip()]
        for text in texts:
            lowered = text.lower()
            for term in normalized_banned:
                if term in lowered:
                    raise ValidationError(f"Termo clichê banido detectado no conteúdo: '{term}'.")

    def _validate_overlays(
        self, overlays: Any, brand_payload: dict[str, Any], video_prompts: list[str]
    ) -> list[str]:
        if not isinstance(overlays, list) or not overlays:
            raise ValidationError("[content_piece] 'overlays' deve ser uma lista não vazia.")
        palette = brand_payload.get("palette", {})
        allowed_colors = {str(v).upper() for v in palette.values() if isinstance(v, str)}
        overlay_texts: list[str] = []
        for idx, ov in enumerate(overlays):
            if not isinstance(ov, dict):
                raise ValidationError(f"[overlays] Item {idx} deve ser um objeto.")
            text = _require_non_empty_str(ov, "text", f"overlays[{idx}]")
            words = [w for w in text.split() if w]
            if len(words) > 7:
                raise ValidationError(
                    f"[overlays[{idx}]] Texto excede o limite de 7 palavras ({len(words)})."
                )
            if ov.get("safe_zone_9_16") is not True:
                raise ValidationError(f"[overlays[{idx}]] 'safe_zone_9_16' deve ser True.")
            fg = str(ov.get("fg_color", "")).upper()
            bg = str(ov.get("bg_color", "")).upper()
            if fg not in allowed_colors or bg not in allowed_colors:
                raise ValidationError(
                    f"[overlays[{idx}]] Cores ({fg}, {bg}) devem pertencer à paleta aprovada da Feature 2."
                )
            if wcag_contrast_ratio(fg, bg) < 4.5:
                raise ValidationError(
                    f"[overlays[{idx}]] Contraste WCAG insuficiente entre {fg} e {bg}."
                )
            for vp in video_prompts:
                if text.lower() in vp.lower():
                    raise ValidationError(
                        f"[overlays[{idx}]] Texto de overlay deve ficar separado do prompt de vídeo generativo."
                    )
            overlay_texts.append(text)
        return overlay_texts

    def _validate_caption(self, caption: Any, banned: list[str]) -> str:
        if not isinstance(caption, dict):
            raise ValidationError("[content_piece] 'caption' deve ser um objeto.")
        text = _require_non_empty_str(caption, "text", "caption")
        first_line = text.splitlines()[0].strip()
        if not first_line:
            raise ValidationError("[caption] Primeira linha (micro-gancho) não pode ser vazia.")
        seo = caption.get("seo_keywords")
        if not isinstance(seo, list) or not seo:
            raise ValidationError("[caption] 'seo_keywords' deve conter ao menos 1 palavra-chave.")
        if caption.get("has_low_friction_cta") is not True:
            raise ValidationError("[caption] Exige 'has_low_friction_cta: True'.")
        lowered = text.lower()
        if "publicidade" not in lowered and "conar" not in lowered and "publi" not in lowered:
            raise ValidationError("[caption] Aviso obrigatório CONAR ausente na legenda.")
        self._scan_banned_cliches([text], banned)
        return text

    def _validate_reels_payload(
        self,
        payload: dict[str, Any],
        dossier: dict[str, Any],
        voice_payload: dict[str, Any],
        brand_payload: dict[str, Any],
        banned: list[str],
    ) -> tuple[list[dict[str, Any]], float]:
        blocks = payload.get("narrative_blocks")
        if not isinstance(blocks, dict):
            raise ValidationError("[reels_short] 'narrative_blocks' obrigatório.")
        block_texts: list[str] = []
        for blk in MANDATORY_REELS_BLOCKS:
            block_texts.append(_require_non_empty_str(blocks, blk, f"narrative_blocks.{blk}"))

        raw_dur = payload.get("target_duration_sec")
        if isinstance(raw_dur, bool) or not isinstance(raw_dur, (int, float)) or float(raw_dur) <= 0:
            raise ValidationError("[reels_short] 'target_duration_sec' deve ser > 0.")
        duration_sec = float(raw_dur)

        word_count = sum(len(t.split()) for t in block_texts)
        ppm = word_count / (duration_sec / 60.0)
        ppm_min = float(voice_payload.get("ppm_min", DEFAULT_PPM_MIN))
        ppm_max = float(voice_payload.get("ppm_max", DEFAULT_PPM_MAX))
        if not (ppm_min <= ppm <= ppm_max):
            raise ValidationError(
                f"[reels_short] Ritmo PT-BR fora da faixa ({ppm:.1f} PPM; esperado {ppm_min}–{ppm_max})."
            )

        _require_non_empty_str(payload, "audio_direction", "reels_short")
        _require_non_empty_str(payload, "conar_ai_disclosure", "reels_short")

        scenes = payload.get("scenes")
        if not isinstance(scenes, list) or not scenes:
            raise ValidationError("[reels_short] 'scenes' deve ser uma lista não vazia.")

        valid_specs = set(dossier["specs"].keys())
        trait_values = {str(v).lower() for v in dossier["physical_traits"].values()}
        trait_keys = {str(k).lower() for k in dossier["physical_traits"].keys()}
        video_prompts: list[str] = []
        all_scene_texts: list[str] = []

        for idx, sc in enumerate(scenes):
            if not isinstance(sc, dict):
                raise ValidationError(f"[scenes[{idx}]] Cena deve ser um objeto.")
            anchor = _require_non_empty_str(sc, "physical_anchor", f"scenes[{idx}]")
            if anchor.lower() not in trait_values and anchor.lower() not in trait_keys:
                raise ValidationError(
                    f"[scenes[{idx}]] 'physical_anchor' ('{anchor}') não encontrado em physical_traits do dossiê."
                )
            ref_specs = sc.get("referenced_specs")
            if not isinstance(ref_specs, list):
                raise ValidationError(f"[scenes[{idx}]] 'referenced_specs' deve ser uma lista.")
            unknown = [s for s in ref_specs if s not in valid_specs]
            if unknown:
                raise ValidationError(
                    f"[scenes[{idx}]] 'referenced_specs' contém especificações ausentes no dossiê: {unknown}."
                )
            kf = _require_non_empty_str(sc, "keyframe_prompt", f"scenes[{idx}]")
            vp = _require_non_empty_str(sc, "video_prompt", f"scenes[{idx}]")
            video_prompts.append(vp)
            all_scene_texts.extend([kf, vp])

        overlay_texts = self._validate_overlays(payload.get("overlays"), brand_payload, video_prompts)
        _validate_no_explicit_price_in_video(overlay_texts, "overlays")
        _validate_no_explicit_price_in_video(block_texts, "narrative_blocks")
        self._scan_banned_cliches(block_texts + overlay_texts + all_scene_texts, banned)
        return scenes, round(ppm, 2)

    def create_content_piece(
        self,
        project_slug: str,
        product_id: str,
        content_format: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        if content_format not in VALID_CONTENT_FORMATS:
            raise ValidationError(
                f"Formato inválido '{content_format}'. Válidos: {', '.join(VALID_CONTENT_FORMATS)}."
            )
        ctx = self._load_approved_strategy_context(project_slug)
        dossier = self.store.get_product_dossier(project_slug, product_id)
        if dossier is None:
            raise ValidationError(
                f"Dossiê de produto não encontrado para '{product_id}'. Cadastre via content-product-save antes."
            )

        self._validate_funnel_coherence(project_slug, payload, ctx["brand_identity"])
        banned = ctx["audience_profile"]["language_dictionary"]["cliches_banir"]
        _require_non_empty_str(payload, "title", "content_piece")
        _require_non_empty_str(payload, "conar_ai_disclosure", "content_piece")
        self._validate_caption(payload.get("caption"), banned)

        max_retries = int(payload.get("max_retries_per_scene", 2))
        if max_retries <= 0:
            raise ValidationError("max_retries_per_scene deve ser >= 1.")

        piece_id = str(payload.get("piece_id") or f"{content_format}_{uuid.uuid4().hex[:8]}")
        enriched_payload = dict(payload)

        scenes: list[dict[str, Any]] = []
        if content_format == "reels_short":
            production_mode = _resolve_production_mode(payload.get("production_mode"))
            video_spec = _resolve_video_spec(payload.get("video_spec"))
            scenes, computed_ppm = self._validate_reels_payload(
                payload, dossier, ctx["voice_and_compliance"], ctx["brand_identity"], banned
            )
            comment_automation = validate_comment_automation_contract(payload)
            enriched_payload["production_mode"] = production_mode
            enriched_payload["video_spec"] = video_spec
            enriched_payload["computed_ppm"] = computed_ppm
            if comment_automation is not None:
                enriched_payload["comment_automation"] = comment_automation
        else:
            overlay_texts = self._validate_overlays(payload.get("overlays"), ctx["brand_identity"], [])
            self._scan_banned_cliches(overlay_texts, banned)

        piece = self.store.create_content_piece_record(
            project_slug=project_slug,
            piece_id=piece_id,
            product_id=product_id,
            content_format=content_format,
            max_retries_per_scene=max_retries,
            payload=enriched_payload,
        )
        if scenes:
            self.store.save_content_scenes(project_slug=project_slug, piece_id=piece_id, scenes=scenes)
        return piece

    def _verify_on_disk_sha256(self, ws_dir: Path, media_record: dict[str, Any]) -> None:
        target = resolve_confined_path(ws_dir, media_record["relative_path"])
        if not target.is_file():
            raise ValidationError(
                f"Arquivo de mídia ausente em disco para '{media_record['media_id']}': {media_record['relative_path']}."
            )
        actual_sha = _compute_file_sha256(target)
        if actual_sha != media_record["sha256"]:
            raise ValidationError(
                f"Divergência de SHA-256 em disco para '{media_record['media_id']}' ({media_record['layer']})."
            )

    def register_media_layer(
        self,
        project_slug: str,
        piece_id: str,
        layer: str,
        scene_index: int | None,
        relative_path: str,
        checklist: dict[str, Any],
    ) -> dict[str, Any]:
        if layer not in VALID_MEDIA_LAYERS:
            raise ValidationError(f"Camada inválida '{layer}'. Válidas: {', '.join(VALID_MEDIA_LAYERS)}.")
        piece = self.store.get_content_piece(project_slug, piece_id)
        if piece is None:
            raise ValidationError(f"Peça de conteúdo '{piece_id}' não encontrada.")

        ws_dir = self.store.workspace_dir(project_slug)
        target_file = resolve_confined_path(ws_dir, relative_path)
        if not target_file.is_file():
            raise ValidationError(f"Arquivo de mídia inexistente no workspace: '{relative_path}'.")

        if layer in ("scene_image", "overlay_art", "scene_clip"):
            if scene_index is None:
                raise ValidationError(f"Camada '{layer}' exige --scene-index.")
            scene = self.store.get_content_scene(project_slug, piece_id, scene_index)
            if scene is None:
                raise ValidationError(f"Cena {scene_index} não encontrada em '{piece_id}'.")
            if scene["is_blocked"]:
                raise ValidationError(
                    f"Cena {scene_index} está bloqueada após atingir max_retries_per_scene. Use content-scene-unblock."
                )

        width: int | None = None
        height: int | None = None
        duration_sec: float | None = None

        if layer in ("scene_image", "overlay_art"):
            if checklist.get("product_fidelity") is not True:
                raise ValidationError(f"Checklist de '{layer}' exige 'product_fidelity: True'.")
            media_format, width, height = inspect_image_dimensions(target_file)
            validate_vertical_9_16(width, height)
        elif layer == "scene_clip":
            if checklist.get("artifact_free") is not True:
                raise ValidationError("Checklist de 'scene_clip' exige 'artifact_free: True'.")
            l1_items = self.store.list_content_media_layers(
                project_slug, piece_id, layer="scene_image", scene_index=scene_index
            )
            approved_l1 = [m for m in l1_items if m["status"] == "approved"]
            if not approved_l1:
                raise ValidationError(
                    f"Camada 2 exige 'scene_image' da cena {scene_index} já 'approved'."
                )
            self._verify_on_disk_sha256(ws_dir, approved_l1[-1])
            media_format, duration_sec = inspect_video_duration(target_file)
        else:
            # final_video (Camada 3)
            if checklist.get("safe_zones_ok") is not True or checklist.get("conar_ai_disclosure") is not True:
                raise ValidationError(
                    "Checklist de 'final_video' exige 'safe_zones_ok: True' e 'conar_ai_disclosure: True'."
                )
            mode = _resolve_production_mode(piece["payload"].get("production_mode"))
            scenes = self.store.list_content_scenes(project_slug, piece_id)
            for sc in scenes:
                if mode == "image_local_edit":
                    imgs = [
                        m
                        for m in self.store.list_content_media_layers(
                            project_slug, piece_id, layer="scene_image", scene_index=sc["scene_index"]
                        )
                        if m["status"] == "approved"
                    ]
                    if not imgs:
                        raise ValidationError(
                            f"Camada 3 em 'image_local_edit' exige 'scene_image' aprovada para a cena {sc['scene_index']}."
                        )
                    self._verify_on_disk_sha256(ws_dir, imgs[-1])
                    clips = [
                        m
                        for m in self.store.list_content_media_layers(
                            project_slug, piece_id, layer="scene_clip", scene_index=sc["scene_index"]
                        )
                        if m["status"] == "approved"
                    ]
                    if clips:
                        self._verify_on_disk_sha256(ws_dir, clips[-1])
                else:
                    clips = [
                        m
                        for m in self.store.list_content_media_layers(
                            project_slug, piece_id, layer="scene_clip", scene_index=sc["scene_index"]
                        )
                        if m["status"] == "approved"
                    ]
                    if not clips:
                        raise ValidationError(
                            f"Camada 3 exige 'scene_clip' aprovado para a cena {sc['scene_index']}."
                        )
                    self._verify_on_disk_sha256(ws_dir, clips[-1])
            media_format, duration_sec = inspect_video_duration(target_file)

        digest = _compute_file_sha256(target_file)
        rel_posix = target_file.relative_to(ws_dir.resolve()).as_posix()
        media_id = f"{layer}_{scene_index if scene_index is not None else 'final'}_{uuid.uuid4().hex[:8]}"

        return self.store.save_content_media_layer(
            project_slug=project_slug,
            piece_id=piece_id,
            media_id=media_id,
            layer=layer,
            scene_index=scene_index,
            relative_path=rel_posix,
            sha256=digest,
            media_format=media_format,
            width=width,
            height=height,
            duration_sec=duration_sec,
            checklist=checklist,
        )

    def review_media_layer(
        self,
        project_slug: str,
        piece_id: str,
        media_id: str,
        decision: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        if decision not in ("approved", "rejected"):
            raise ValidationError("Decisão de mídia deve ser 'approved' ou 'rejected'.")
        piece = self.store.get_content_piece(project_slug, piece_id)
        if piece is None:
            raise ValidationError(f"Peça '{piece_id}' não encontrada.")
        media = self.store.get_content_media_layer(project_slug, piece_id, media_id)
        if media is None:
            raise ValidationError(f"Mídia '{media_id}' não encontrada em '{piece_id}'.")

        if decision == "rejected":
            if not reason or not reason.strip():
                raise ValidationError("Motivo (--reason) obrigatório ao rejeitar mídia.")
            updated = self.store.update_content_media_layer_status(
                project_slug=project_slug,
                piece_id=piece_id,
                media_id=media_id,
                status="rejected",
                rejection_reason=reason.strip(),
            )
            if media["scene_index"] is not None and media["layer"] in (
                "scene_image",
                "overlay_art",
                "scene_clip",
            ):
                scene_state = self.store.increment_scene_retry(
                    project_slug,
                    piece_id,
                    media["scene_index"],
                    max_retries=piece["max_retries_per_scene"],
                )
                updated["scene_finops"] = {
                    "retry_count": scene_state["retry_count"],
                    "is_blocked": scene_state["is_blocked"],
                }
            return updated

        ws_dir = self.store.workspace_dir(project_slug)
        self._verify_on_disk_sha256(ws_dir, media)
        return self.store.update_content_media_layer_status(
            project_slug=project_slug,
            piece_id=piece_id,
            media_id=media_id,
            status="approved",
            rejection_reason=None,
        )

    def unblock_scene(
        self,
        project_slug: str,
        piece_id: str,
        scene_index: int,
        operator_confirmed: bool,
        reason: str,
    ) -> dict[str, Any]:
        if not operator_confirmed:
            raise ValidationError("Desbloqueio de cena exige confirmação humana (--operator-confirmed).")
        if not isinstance(reason, str) or not reason.strip():
            raise ValidationError("Desbloqueio de cena exige --reason não vazio.")
        return self.store.unblock_scene_record(
            project_slug, piece_id, scene_index, reason=reason.strip()
        )

    def transition_piece(
        self,
        project_slug: str,
        piece_id: str,
        decision: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        if decision not in ("approved", "rejected", "draft"):
            raise ValidationError("Transição inválida: escolha 'approved', 'rejected' ou 'draft'.")
        piece = self.store.get_content_piece(project_slug, piece_id)
        if piece is None:
            raise ValidationError(f"Peça '{piece_id}' não encontrada.")

        current = piece["status"]
        allowed = (
            (current == "draft" and decision in ("approved", "rejected"))
            or (current == "rejected" and decision == "draft")
        )
        if not allowed:
            raise ValidationError(f"Transição inválida de '{current}' para '{decision}'.")

        if decision == "rejected":
            if not reason or not reason.strip():
                raise ValidationError("Motivo (--reason) obrigatório na rejeição de peça.")
            return self.store.update_content_piece_status(
                project_slug=project_slug,
                piece_id=piece_id,
                status="rejected",
                rejection_reason=reason.strip(),
            )

        if decision == "draft":
            return self.store.update_content_piece_status(
                project_slug=project_slug,
                piece_id=piece_id,
                status="draft",
                rejection_reason=None,
            )

        # decision == "approved"
        if piece["content_format"] == "reels_short":
            validate_comment_automation_contract(piece["payload"])
            ws_dir = self.store.workspace_dir(project_slug)
            finals = [
                m
                for m in self.store.list_content_media_layers(
                    project_slug, piece_id, layer="final_video"
                )
                if m["status"] == "approved"
            ]
            if not finals:
                raise ValidationError(
                    "Aprovação de 'reels_short' exige Camada 3 ('final_video') registrada e 'approved'."
                )
            self._verify_on_disk_sha256(ws_dir, finals[-1])
            for m in self.store.list_content_media_layers(project_slug, piece_id):
                if m["status"] == "approved":
                    self._verify_on_disk_sha256(ws_dir, m)

        return self.store.update_content_piece_status(
            project_slug=project_slug,
            piece_id=piece_id,
            status="approved",
            rejection_reason=None,
        )

    def list_consumable_pieces(self, project_slug: str) -> list[dict[str, Any]]:
        """Retorna exclusivamente peças 'approved' para consumo futuro pela Feature 6."""
        return self.store.list_content_pieces(project_slug, status_filter="approved")

    def export_piece(self, project_slug: str, piece_id: str) -> dict[str, str]:
        piece = self.store.get_content_piece(project_slug, piece_id)
        if piece is None:
            raise ValidationError(f"Peça '{piece_id}' não encontrada.")
        dossier = self.store.get_product_dossier(project_slug, piece["product_id"])
        scenes = self.store.list_content_scenes(project_slug, piece_id)
        media_layers = self.store.list_content_media_layers(project_slug, piece_id)

        ws_dir = self.store.workspace_dir(project_slug)
        export_dir = resolve_confined_path(ws_dir, "exports/content")
        export_dir.mkdir(parents=True, exist_ok=True)

        json_path = resolve_confined_path(export_dir, f"{piece_id}.json")
        md_path = resolve_confined_path(export_dir, f"{piece_id}.md")

        bundle: dict[str, Any] = {
            "piece": piece,
            "product_dossier": dossier,
            "scenes": scenes,
            "media_layers": media_layers,
        }
        md_lines = [
            f"# Pacote de Produção: {piece_id}",
            f"- **Formato**: {piece['content_format']}",
            f"- **Status**: {piece['status']}",
            f"- **Produto**: {dossier['model_name'] if dossier else piece['product_id']}",
            f"- **Cenas**: {len(scenes)}",
            f"- **Mídias registradas**: {len(media_layers)}",
        ]
        if piece["content_format"] == "reels_short":
            payload_data = piece.get("payload") or {}
            resolved_mode = payload_data.get("production_mode") or DEFAULT_VIDEO_PRODUCTION_MODE
            raw_spec = payload_data.get("video_spec")
            resolved_spec = (
                copy.deepcopy(raw_spec)
                if isinstance(raw_spec, dict)
                else copy.deepcopy(DEFAULT_VIDEO_SPEC)
            )
            bundle["video_production"] = {
                "production_mode": resolved_mode,
                "video_spec": resolved_spec,
            }
            lofi_ratio = resolved_spec.get("audio", {}).get("lofi_volume_ratio", 0.5)
            md_lines.extend(
                [
                    f"- **Modo de produção**: {resolved_mode}",
                    f"- **Lo-fi volume ratio**: {lofi_ratio}",
                    (
                        "- **Travas obrigatórias de vídeo**: preço fora do vídeo "
                        "(allow_price_in_video=False), sem deslize lateral "
                        "(lateral_slide_enabled=False), #publi na 1ª tela, "
                        "selo IA/publicidade, legenda sem fundo"
                    ),
                ]
            )
        json_path.write_text(
            json.dumps(bundle, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8", newline="\n")

        self.store.append_audit_log(
            project_slug,
            "CONTENT_PIECE_EXPORTED",
            {"piece_id": piece_id, "json_path": str(json_path), "markdown_path": str(md_path)},
        )
        return {"json_path": str(json_path), "markdown_path": str(md_path)}
