"""Motor determinístico da Feature 3: bundle Cloudflare Pages e planos/kits de canais."""

from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path
import shutil
from typing import Any
from urllib.parse import urlparse
import uuid

from automation.core.contracts import (
    ActionClass,
    ConnectorName,
    ExternalActionEnvelope,
    ValidationError,
)
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore, resolve_confined_path

ALLOWED_SOCIAL_CHANNELS = frozenset({"instagram", "facebook", "threads", "whatsapp"})
ALLOWED_CHANNEL_STEPS: dict[str, frozenset[str]] = {
    "cloudflare_pages": frozenset({"deploy"}),
    "instagram": frozenset({"update-bio", "add-link", "update-link", "set-profile-picture"}),
    "facebook": frozenset({"setup_checklist"}),
    "threads": frozenset({"setup_checklist"}),
    "whatsapp": frozenset({"setup_kit"}),
}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def validate_https_url(url: str) -> str:
    """Valida estritamente URL https:// sem credenciais embutidas, espaços ou controlo."""
    if not isinstance(url, str) or not url:
        raise ValidationError("URL obrigatória não pode ser vazia.")
    if any(ch.isspace() or ord(ch) < 32 for ch in url):
        raise ValidationError(f"URL inválida (contém espaços ou caracteres de controlo): '{url}'.")
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValidationError(f"URL inválida '{url}': apenas esquema 'https://' com host válido é permitido.")
    if "@" in parsed.netloc:
        raise ValidationError(f"URL inválida '{url}': credenciais embutidas ('@') não são permitidas.")
    return url


class InfraChannelsEngine:
    """Orquestra geração de bundle estático, planos de deploy e setup de canais."""

    def __init__(self, store: StateStore, guard: SecurityGuard) -> None:
        self.store = store
        self.guard = guard

    def _require_approved_dimension(self, project_slug: str, dimension: str) -> dict[str, Any]:
        versions = self.store.get_dimension_versions(project_slug, dimension)
        latest = versions.get("latest_approved")
        if latest is None:
            raise ValidationError(
                f"Pré-condição ausente: dimensão '{dimension}' não possui versão 'approved'.",
                code="PRECONDITION_NOT_MET",
                details={"dimension": dimension},
            )
        return latest["payload"]

    def _require_verified_asset(
        self, project_slug: str, asset_type: str, *, required: bool
    ) -> dict[str, Any] | None:
        asset = self.store.get_visual_asset(project_slug, asset_type)
        if asset is None or asset.get("status") != "approved":
            if not required:
                return None
            raise ValidationError(
                f"Pré-condição ausente: ativo visual '{asset_type}' não está em status 'approved'.",
                code="ASSET_NOT_APPROVED",
                details={"asset_type": asset_type, "status": asset.get("status") if asset else None},
            )

        rel_path = asset.get("relative_path")
        expected_sha = asset.get("sha256")
        if not rel_path or not expected_sha:
            raise ValidationError(
                f"Ativo visual '{asset_type}' aprovado sem caminho ou hash registrado.",
                code="ASSET_INTEGRITY_MISMATCH",
                details={"asset_type": asset_type},
            )

        assets_dir = resolve_confined_path(self.store.workspace_dir(project_slug), "assets")
        file_path = resolve_confined_path(assets_dir, rel_path)
        if not file_path.is_file():
            raise ValidationError(
                f"Arquivo do ativo '{asset_type}' ausente em disco: {rel_path}.",
                code="ASSET_INTEGRITY_MISMATCH",
                details={"asset_type": asset_type, "relative_path": rel_path},
            )

        actual_sha = _sha256_file(file_path)
        if actual_sha != expected_sha:
            raise ValidationError(
                f"Integridade violada em '{asset_type}': SHA-256 em disco diverge do aprovado.",
                code="ASSET_INTEGRITY_MISMATCH",
                details={
                    "asset_type": asset_type,
                    "expected_sha256": expected_sha,
                    "actual_sha256": actual_sha,
                },
            )

        ext = file_path.suffix.lower()
        return {
            **asset,
            "file_path": file_path,
            "ext": ext,
        }

    def _validate_links_payload(
        self, links: list[dict[str, Any]], social_links: dict[str, Any] | None
    ) -> tuple[list[dict[str, str]], dict[str, str]]:
        if not isinstance(links, list) or not links:
            raise ValidationError("'links' deve ser uma lista não vazia de objetos {label, url}.")
        clean_links: list[dict[str, str]] = []
        for idx, item in enumerate(links):
            if not isinstance(item, dict):
                raise ValidationError(f"Item {idx} em 'links' deve ser um objeto JSON.")
            label = str(item.get("label", "")).strip()
            if not label:
                raise ValidationError(f"Item {idx} em 'links' exige 'label' não vazio.")
            url = validate_https_url(str(item.get("url", "")))
            clean_links.append({"label": label, "url": url})

        clean_social: dict[str, str] = {}
        if social_links is not None:
            if not isinstance(social_links, dict):
                raise ValidationError("'social_links' deve ser um objeto JSON por canal.")
            for key, raw_url in social_links.items():
                if key not in ALLOWED_SOCIAL_CHANNELS:
                    raise ValidationError(
                        f"Canal social não permitido em 'social_links': '{key}'. "
                        f"Permitidos: {sorted(ALLOWED_SOCIAL_CHANNELS)}."
                    )
                clean_social[key] = validate_https_url(str(raw_url))

        return clean_links, clean_social

    def _render_index_html(
        self,
        *,
        brand_name: str,
        description: str,
        palette: dict[str, str],
        banner_rel: str,
        logo_rel: str | None,
        links: list[dict[str, str]],
        social_links: dict[str, str],
        conar_notice: str,
    ) -> str:
        esc = lambda s: html.escape(s, quote=True)
        bg = esc(palette["bg_light"])
        fg = esc(palette["text_primary"])
        primary = esc(palette["primary"])
        secondary = esc(palette["secondary"])
        accent = esc(palette["cta_bg"])
        fg_dark = esc(palette["cta_text"])

        logo_html = (
            f'<img class="brand-logo" src="{esc(logo_rel)}" alt="{esc(brand_name)} logo">\n'
            if logo_rel
            else ""
        )

        links_html = "\n".join(
            f'<a class="link-btn" href="{esc(item["url"])}" rel="noopener noreferrer">{esc(item["label"])}</a>'
            for item in links
        )

        social_html = ""
        if social_links:
            social_items = "\n".join(
                f'<a class="social-link" href="{esc(url)}" rel="noopener noreferrer">{esc(chan.title())}</a>'
                for chan, url in sorted(social_links.items())
            )
            social_html = f'<nav class="social-bar" aria-label="Redes sociais">\n{social_items}\n</nav>\n'

        css = (
            "*{box-sizing:border-box;margin:0;padding:0}\n"
            "body{font-family:system-ui,-apple-system,sans-serif;background:" + bg + ";color:" + fg + ";line-height:1.5;padding:24px 16px}\n"
            ".wrap{max-width:640px;margin:0 auto;display:flex;flex-direction:column;gap:16px}\n"
            ".header{text-align:center;display:flex;flex-direction:column;align-items:center;gap:10px}\n"
            ".brand-logo{width:88px;height:88px;object-fit:cover;border-radius:50%}\n"
            ".brand-title{font-size:1.75rem;color:" + primary + "}\n"
            ".brand-desc{font-size:1rem;opacity:.9}\n"
            ".banner{width:100%;height:auto;border-radius:12px;display:block}\n"
            ".links{display:flex;flex-direction:column;gap:12px}\n"
            ".link-btn{display:block;text-align:center;text-decoration:none;background:" + accent + ";color:" + fg_dark + ";padding:14px 18px;border-radius:10px;font-weight:600}\n"
            ".link-btn:hover{background:" + secondary + "}\n"
            ".social-bar{display:flex;flex-wrap:wrap;justify-content:center;gap:12px;padding-top:4px}\n"
            ".social-link{color:" + primary + ";text-decoration:underline;font-size:.95rem}\n"
            ".footer{margin-top:8px;padding-top:12px;border-top:1px solid " + secondary + "33;font-size:.8rem;text-align:center;opacity:.85}\n"
        )

        return (
            "<!DOCTYPE html>\n"
            '<html lang="pt-BR">\n'
            "<head>\n"
            '<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{esc(brand_name)}</title>\n"
            f"<style>\n{css}</style>\n"
            "</head>\n"
            "<body>\n"
            '<main class="wrap">\n'
            '<header class="header">\n'
            f"{logo_html}"
            f'<h1 class="brand-title">{esc(brand_name)}</h1>\n'
            f'<p class="brand-desc">{esc(description)}</p>\n'
            "</header>\n"
            f'<img class="banner" src="{esc(banner_rel)}" alt="{esc(brand_name)} banner">\n'
            f'<section class="links" aria-label="Links recomendados">\n{links_html}\n</section>\n'
            f"{social_html}"
            f'<footer class="footer">{esc(conar_notice)}</footer>\n'
            "</main>\n"
            "</body>\n"
            "</html>\n"
        )

    def build_cloudflare_bundle(
        self,
        project_slug: str,
        links: list[dict[str, Any]],
        social_links: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Gera pacote estático determinístico e limpo para Cloudflare Pages."""
        self._require_approved_dimension(project_slug, "business_core")
        voice = self._require_approved_dimension(project_slug, "voice_and_compliance")
        brand = self._require_approved_dimension(project_slug, "brand_identity")

        banner = self._require_verified_asset(project_slug, "link_page_banner", required=True)
        assert banner is not None
        logo = self._require_verified_asset(project_slug, "logo", required=False)

        clean_links, clean_social = self._validate_links_payload(links, social_links)

        ws_dir = self.store.workspace_dir(project_slug)
        deploy_root = resolve_confined_path(ws_dir, "deploy")
        bundle_dir = resolve_confined_path(deploy_root, "cloudflare_pages")
        if bundle_dir.exists():
            shutil.rmtree(bundle_dir)
        bundle_assets_dir = bundle_dir / "assets"
        bundle_assets_dir.mkdir(parents=True, exist_ok=True)

        banner_rel = f"assets/banner{banner['ext']}"
        shutil.copyfile(banner["file_path"], bundle_dir / banner_rel)

        logo_rel: str | None = None
        if logo is not None:
            logo_rel = f"assets/logo{logo['ext']}"
            shutil.copyfile(logo["file_path"], bundle_dir / logo_rel)

        conar_notice = str(
            voice.get("commercial_transparency_conar")
            or voice.get("conar_notice")
            or "Divulgação comercial: esta página contém links de afiliado (CONAR)."
        )
        index_html = self._render_index_html(
            brand_name=str(brand["selected_name"]),
            description=str(brand["facebook_description"]),
            palette=brand["palette"],
            banner_rel=banner_rel,
            logo_rel=logo_rel,
            links=clean_links,
            social_links=clean_social,
            conar_notice=conar_notice,
        )
        index_path = bundle_dir / "index.html"
        index_path.write_text(index_html, encoding="utf-8", newline="\n")

        entries: list[dict[str, str]] = []
        for fpath in sorted(p for p in bundle_dir.rglob("*") if p.is_file()):
            rel = fpath.relative_to(bundle_dir).as_posix()
            entries.append({"path": rel, "sha256": _sha256_file(fpath)})

        manifest_text = "".join(f"{e['sha256']}  {e['path']}\n" for e in entries)
        bundle_sha256 = _sha256_bytes(manifest_text.encode("utf-8"))
        manifest_payload = {
            "project_slug": project_slug,
            "files": entries,
            "bundle_sha256": bundle_sha256,
        }
        manifest_path = bundle_dir / "bundle_manifest.json"
        manifest_path.write_text(
            json.dumps(manifest_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )

        self.store.append_audit_log(
            project_slug,
            "CLOUDFLARE_BUNDLE_BUILT",
            {
                "bundle_sha256": bundle_sha256,
                "file_count": len(entries),
                "has_logo": logo_rel is not None,
            },
        )
        return {
            "status": "ok",
            "project_slug": project_slug,
            "bundle_dir": str(bundle_dir),
            "index_html_path": str(index_path),
            "manifest_path": str(manifest_path),
            "bundle_sha256": bundle_sha256,
            "files": entries,
        }

    def _verify_bundle_manifest(self, project_slug: str) -> dict[str, Any]:
        ws_dir = self.store.workspace_dir(project_slug)
        deploy_root = resolve_confined_path(ws_dir, "deploy")
        bundle_dir = resolve_confined_path(deploy_root, "cloudflare_pages")
        manifest_path = bundle_dir / "bundle_manifest.json"
        if not manifest_path.is_file():
            raise ValidationError(
                "Pré-condição ausente: bundle_manifest.json não encontrado. Execute pages-build-bundle primeiro.",
                code="PRECONDITION_NOT_MET",
            )
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValidationError(
                f"bundle_manifest.json corrompido: {exc}",
                code="BUNDLE_INTEGRITY_MISMATCH",
            ) from exc

        listed_files = manifest.get("files")
        expected_bundle_sha = manifest.get("bundle_sha256")
        if not isinstance(listed_files, list) or not listed_files or not expected_bundle_sha:
            raise ValidationError(
                "bundle_manifest.json inválido ou incompleto.",
                code="BUNDLE_INTEGRITY_MISMATCH",
            )

        listed_paths = {item.get("path") for item in listed_files if isinstance(item, dict)}
        actual_paths = {
            p.relative_to(bundle_dir).as_posix()
            for p in bundle_dir.rglob("*")
            if p.is_file() and p.name != "bundle_manifest.json"
        }
        if actual_paths != listed_paths:
            extra = sorted(actual_paths - listed_paths)
            missing = sorted(listed_paths - actual_paths)
            raise ValidationError(
                "Divergência de arquivos no bundle Cloudflare Pages (arquivos extras ou ausentes).",
                code="BUNDLE_INTEGRITY_MISMATCH",
                details={"extra_files": extra, "missing_files": missing},
            )

        entries: list[dict[str, str]] = []
        for item in sorted(listed_files, key=lambda x: str(x["path"])):
            rel = str(item["path"])
            fpath = resolve_confined_path(bundle_dir, rel)
            actual_sha = _sha256_file(fpath)
            if actual_sha != item.get("sha256"):
                raise ValidationError(
                    f"Integridade do bundle violada em '{rel}': SHA-256 divergente.",
                    code="BUNDLE_INTEGRITY_MISMATCH",
                    details={"path": rel},
                )
            entries.append({"path": rel, "sha256": actual_sha})

        manifest_text = "".join(f"{e['sha256']}  {e['path']}\n" for e in entries)
        recomputed_bundle_sha = _sha256_bytes(manifest_text.encode("utf-8"))
        if recomputed_bundle_sha != expected_bundle_sha:
            raise ValidationError(
                "bundle_sha256 consolidado diverge do conteúdo em disco.",
                code="BUNDLE_INTEGRITY_MISMATCH",
            )

        return {
            "bundle_dir": str(bundle_dir),
            "bundle_sha256": recomputed_bundle_sha,
            "files": entries,
        }

    def plan_cloudflare_deploy(
        self,
        project_slug: str,
        account_id: str,
        idempotency_key: str,
        hitl_approved: bool,
        pages_project_name: str | None = None,
    ) -> dict[str, Any]:
        """Gera plano de deploy Cloudflare Pages governado por SecurityGuard (RN-SEC-04/05)."""
        verified_bundle = self._verify_bundle_manifest(project_slug)
        binding = self.store.load_binding(project_slug)
        target_pages = (
            pages_project_name
            if pages_project_name is not None
            else (binding.cloudflare_pages_project_name or "")
        )

        envelope = ExternalActionEnvelope(
            action_id=f"cf_deploy_{uuid.uuid4().hex[:10]}",
            project_slug=project_slug,
            action_class=ActionClass.SENSITIVE_WRITE,
            connector=ConnectorName.CLOUDFLARE,
            target_account_id=account_id,
            evidence_ids=(f"bundle:{verified_bundle['bundle_sha256']}",),
            hitl_approved=hitl_approved,
            idempotency_key=idempotency_key,
            target_resource=target_pages,
        )
        self.guard.validate_external_action(envelope)

        plan = {
            "connector": "cloudflare",
            "connector_binary": "/opt/hatch/bin/cloudflare",
            "account_id": account_id,
            "pages_project_name": target_pages,
            "bundle_dir": verified_bundle["bundle_dir"],
            "bundle_sha256": verified_bundle["bundle_sha256"],
            "command_hint": (
                f"/opt/hatch/bin/cloudflare pages deploy {verified_bundle['bundle_dir']} "
                f"--project-name {target_pages}"
            ),
            "hitl_required": True,
        }
        state = self.store.upsert_channel_state(
            project_slug=project_slug,
            channel="cloudflare_pages",
            step_key="deploy",
            status="planned",
            evidence_ids=(f"bundle:{verified_bundle['bundle_sha256']}",),
            plan=plan,
        )
        return {
            "status": "ok",
            "project_slug": project_slug,
            "plan": plan,
            "channel_state": state,
        }

    def register_published_url(self, project_slug: str, published_url: str) -> dict[str, Any]:
        """Registra URL https:// publicada do Cloudflare Pages após confirmação do operador."""
        verified_bundle = self._verify_bundle_manifest(project_slug)
        deploy_state = self.store.get_channel_state(project_slug, "cloudflare_pages", "deploy")
        if deploy_state is None or deploy_state.get("status") not in ("planned", "applied"):
            raise ValidationError(
                "Pré-condição ausente: cloudflare_pages/deploy precisa estar em 'planned' ou 'applied'.",
                code="PRECONDITION_NOT_MET",
            )
        clean_url = validate_https_url(published_url)
        return self.store.save_published_endpoint(
            project_slug=project_slug,
            endpoint_type="cloudflare_pages",
            url=clean_url,
            bundle_sha256=verified_bundle["bundle_sha256"],
        )

    def _require_published_url(self, project_slug: str) -> str:
        endpoint = self.store.get_published_endpoint(project_slug, "cloudflare_pages")
        if endpoint is None:
            raise ValidationError(
                "Pré-condição ausente: URL publicada do Cloudflare Pages ainda não registrada (pages-register-url).",
                code="PRECONDITION_NOT_MET",
            )
        return str(endpoint["url"])

    def _write_channel_exports(
        self, project_slug: str, filename_stem: str, payload: dict[str, Any], markdown: str
    ) -> tuple[Path, Path]:
        ws_dir = self.store.workspace_dir(project_slug)
        exports_dir = resolve_confined_path(ws_dir, "exports")
        channels_dir = resolve_confined_path(exports_dir, "channels")
        channels_dir.mkdir(parents=True, exist_ok=True)
        json_path = resolve_confined_path(channels_dir, f"{filename_stem}.json")
        md_path = resolve_confined_path(channels_dir, f"{filename_stem}.md")
        json_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        md_path.write_text(markdown, encoding="utf-8", newline="\n")
        return json_path, md_path

    def plan_channel_setup(
        self,
        project_slug: str,
        channel: str,
        *,
        account_id: str | None = None,
        step_key: str | None = None,
        idempotency_key: str | None = None,
        hitl_approved: bool = False,
    ) -> dict[str, Any]:
        """Gera plano validado (Instagram) ou checklist/kit guiado (Facebook, Threads, WhatsApp)."""
        allowed_steps = ALLOWED_CHANNEL_STEPS.get(channel)
        if allowed_steps is None or channel == "cloudflare_pages":
            raise ValidationError(f"Canal inválido para channels-plan: '{channel}'.")

        resolved_step = step_key
        if resolved_step is None:
            if channel in ("facebook", "threads"):
                resolved_step = "setup_checklist"
            elif channel == "whatsapp":
                resolved_step = "setup_kit"
        if resolved_step not in allowed_steps:
            raise ValidationError(
                f"step_key '{resolved_step}' inválido para '{channel}'. Permitidos: {sorted(allowed_steps)}."
            )

        brand = self._require_approved_dimension(project_slug, "brand_identity")

        if channel == "instagram":
            if not account_id or not account_id.strip():
                raise ValidationError("Canal 'instagram' exige --account-id.")
            if not idempotency_key or not idempotency_key.strip():
                raise ValidationError("Canal 'instagram' exige --idempotency-key.")

            plan: dict[str, Any] = {
                "connector": "instagram",
                "connector_binary": "/opt/hatch/bin/instagram-cli",
                "account_id": account_id,
                "step_key": resolved_step,
                "hitl_required": True,
            }
            evidences: list[str] = ["dim:brand_identity"]

            if resolved_step == "update-bio":
                bio = str(brand["instagram_bio"])
                if len(bio) > 150:
                    raise ValidationError(f"instagram_bio excede 150 caracteres ({len(bio)}).")
                plan["bio"] = bio
                plan["command_hint"] = (
                    f"/opt/hatch/bin/instagram-cli --account-id {account_id} update-bio"
                )
            elif resolved_step in ("add-link", "update-link"):
                pub_url = self._require_published_url(project_slug)
                plan["url"] = pub_url
                plan["command_hint"] = (
                    f"/opt/hatch/bin/instagram-cli --account-id {account_id} {resolved_step} --url {pub_url}"
                )
                evidences.append(f"url:{pub_url}")
            elif resolved_step == "set-profile-picture":
                avatar = self._require_verified_asset(project_slug, "profile_picture", required=True)
                assert avatar is not None
                plan["asset_relative_path"] = avatar["relative_path"]
                plan["asset_sha256"] = avatar["sha256"]
                plan["command_hint"] = (
                    f"/opt/hatch/bin/instagram-cli --account-id {account_id} "
                    f"set-profile-picture --file assets/{avatar['relative_path']}"
                )
                evidences.append(f"asset:{avatar['sha256']}")

            envelope = ExternalActionEnvelope(
                action_id=f"ig_{resolved_step}_{uuid.uuid4().hex[:8]}",
                project_slug=project_slug,
                action_class=ActionClass.SENSITIVE_WRITE,
                connector=ConnectorName.INSTAGRAM,
                target_account_id=account_id,
                evidence_ids=tuple(evidences),
                hitl_approved=hitl_approved,
                idempotency_key=idempotency_key,
            )
            self.guard.validate_external_action(envelope)
            state = self.store.upsert_channel_state(
                project_slug=project_slug,
                channel="instagram",
                step_key=resolved_step,
                status="planned",
                evidence_ids=tuple(evidences),
                plan=plan,
            )
            return {"status": "ok", "project_slug": project_slug, "plan": plan, "channel_state": state}

        if channel in ("facebook", "threads"):
            if not account_id or not account_id.strip():
                raise ValidationError(f"Canal '{channel}' exige --account-id.")
            connector_enum = ConnectorName.FACEBOOK_CLI if channel == "facebook" else ConnectorName.THREADS
            binary = "/opt/hatch/bin/facebook-cli" if channel == "facebook" else "/opt/hatch/bin/threads-cli"
            avatar = self._require_verified_asset(project_slug, "profile_picture", required=True)
            assert avatar is not None
            evidences = ["dim:brand_identity", f"asset:{avatar['sha256']}"]

            assets_info: dict[str, Any] = {
                "profile_picture": {
                    "relative_path": f"assets/{avatar['relative_path']}",
                    "sha256": avatar["sha256"],
                }
            }
            if channel == "facebook":
                cover = self._require_verified_asset(project_slug, "facebook_cover", required=True)
                assert cover is not None
                assets_info["facebook_cover"] = {
                    "relative_path": f"assets/{cover['relative_path']}",
                    "sha256": cover["sha256"],
                }
                evidences.append(f"asset:{cover['sha256']}")
                approved_text = str(brand["facebook_description"])
                text_label = "facebook_description"
            else:
                approved_text = str(brand["threads_bio"])
                text_label = "threads_bio"

            # Valida conta autorizada como ActionClass.READ (funciona em existing_readonly)
            read_env = ExternalActionEnvelope(
                action_id=f"{channel}_check_{uuid.uuid4().hex[:8]}",
                project_slug=project_slug,
                action_class=ActionClass.READ,
                connector=connector_enum,
                target_account_id=account_id,
                evidence_ids=tuple(evidences),
                hitl_approved=False,
            )
            self.guard.validate_external_action(read_env)

            checklist_payload = {
                "project_slug": project_slug,
                "channel": channel,
                "account_id": account_id,
                "readonly_connectivity_check": f"{binary} --account-id {account_id} status",
                "vm_limitation_note": "Conector não edita perfil/bio/foto via CLI; aplicar manualmente no painel oficial.",
                text_label: approved_text,
                "assets": assets_info,
            }
            md_lines = [
                f"# Checklist Guiado — {channel.title()} ({project_slug})",
                "",
                f"- **Conta vinculada:** `{account_id}`",
                f"- **Checagem somente leitura:** `{checklist_payload['readonly_connectivity_check']}`",
                f"- **Texto aprovado (`{text_label}`):** {approved_text}",
                f"- **Foto de perfil (`profile_picture`):** `{assets_info['profile_picture']['relative_path']}`",
            ]
            if "facebook_cover" in assets_info:
                md_lines.append(
                    f"- **Capa (`facebook_cover`):** `{assets_info['facebook_cover']['relative_path']}`"
                )
            json_path, md_path = self._write_channel_exports(
                project_slug, f"{channel}_checklist", checklist_payload, "\n".join(md_lines) + "\n"
            )
            state = self.store.upsert_channel_state(
                project_slug=project_slug,
                channel=channel,
                step_key="setup_checklist",
                status="planned",
                evidence_ids=tuple(evidences),
                plan=checklist_payload,
            )
            return {
                "status": "ok",
                "project_slug": project_slug,
                "json_path": str(json_path),
                "markdown_path": str(md_path),
                "channel_state": state,
            }

        # WhatsApp (sem conector nativo no catálogo)
        pub_url = self._require_published_url(project_slug)
        raw_wa = brand.get("whatsapp_guided_texts")
        channel_name = str(brand["selected_name"])
        description = str(brand["facebook_description"])
        if isinstance(raw_wa, dict):
            channel_name = str(raw_wa.get("channel_name") or channel_name)
            description = str(raw_wa.get("description") or description)
            welcome_message = str(raw_wa.get("welcome_message") or "")
        elif isinstance(raw_wa, list) and raw_wa:
            items = [str(x).strip() for x in raw_wa if str(x).strip()]
            welcome_message = "\n".join(items)
        else:
            welcome_message = f"Bem-vindo ao canal {channel_name}! Acesse: {pub_url}"

        kit_payload = {
            "project_slug": project_slug,
            "channel": "whatsapp",
            "channel_name": channel_name,
            "description": description,
            "welcome_message": welcome_message,
            "published_url": pub_url,
            "note": "Sem conector nativo na VM; aplicar manualmente no WhatsApp Business.",
        }
        md_text = (
            f"# Kit Guiado — WhatsApp ({project_slug})\n\n"
            f"- **Nome do canal/perfil:** {channel_name}\n"
            f"- **Descrição:** {description}\n"
            f"- **Link Cloudflare Pages:** {pub_url}\n\n"
            f"## Mensagem de Boas-Vindas\n{welcome_message}\n"
        )
        json_path, md_path = self._write_channel_exports(
            project_slug, "whatsapp_kit", kit_payload, md_text
        )
        evidences = ("dim:brand_identity", f"url:{pub_url}")
        state = self.store.upsert_channel_state(
            project_slug=project_slug,
            channel="whatsapp",
            step_key="setup_kit",
            status="planned",
            evidence_ids=evidences,
            plan=kit_payload,
        )
        return {
            "status": "ok",
            "project_slug": project_slug,
            "json_path": str(json_path),
            "markdown_path": str(md_path),
            "channel_state": state,
        }

    def confirm_channel_step(
        self,
        project_slug: str,
        channel: str,
        step_key: str,
        status: str,
        evidence_ids: tuple[str, ...],
    ) -> dict[str, Any]:
        """Confirma etapa de canal como 'applied' ou 'manual_confirmed'."""
        if status not in ("applied", "manual_confirmed"):
            raise ValidationError(
                f"Status de confirmação inválido '{status}'; use 'applied' ou 'manual_confirmed'."
            )
        allowed = ALLOWED_CHANNEL_STEPS.get(channel)
        if allowed is None or step_key not in allowed:
            raise ValidationError(f"Par ({channel}, {step_key}) inválido.")
        existing = self.store.get_channel_state(project_slug, channel, step_key)
        plan = existing["plan"] if existing is not None else {}
        return self.store.upsert_channel_state(
            project_slug=project_slug,
            channel=channel,
            step_key=step_key,
            status=status,
            evidence_ids=evidence_ids,
            plan=plan,
        )
