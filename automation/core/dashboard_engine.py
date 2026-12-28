"""Motor determinístico e somente leitura de exportação do painel SPA (workspace-dashboard-spa)."""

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

OPTIONAL_TABLES = (
    "published_endpoints",
    "channel_states",
    "content_pieces",
    "content_scenes",
    "product_dossiers",
    "publishing_queue",
    "social_metric_snapshots",
    "marketplace_imports",
    "strategy_dimensions",
    "research_consents",
    "audit_log",
)


def _normalize_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    return _normalize_utc(dt)


def _redact_string(text: str) -> str:
    result = text
    for pattern, replacement in SECRET_VALUE_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def _redact_secrets(value: Any) -> Any:
    """Aplica redação recursiva de chaves e padrões sensíveis preservando campos benignos."""
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            key_lower = key_str.lower()
            if any(sub in key_lower for sub in SENSITIVE_KEY_SUBSTRINGS):
                redacted[key_str] = "[REDACTED]"
            else:
                redacted[key_str] = _redact_secrets(v)
        return redacted
    if isinstance(value, list):
        return [_redact_secrets(item) for item in value]
    if isinstance(value, str):
        return _redact_string(value)
    return value


def _neutralize_embedded_json(payload: dict[str, Any]) -> str:
    """Serializa JSON neutralizando caracteres perigosos para <script type='application/json'>."""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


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


@dataclass(frozen=True)
class DashboardExportOptions:
    root_dir: Path
    output_dir: Path | None = None
    thresholds: FreshnessThresholds = FreshnessThresholds()
    reference_time: datetime | None = None
    integrity_verified_files: int = 0


_SPA_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>promotion_pipe — Painel Operacional</title>
<style>
:root {
  --bg: #f8fafc;
  --surface: #ffffff;
  --border: #e2e8f0;
  --text: #0f172a;
  --muted: #475569;
  --accent: #2563eb;
  --accent-soft: #eff6ff;
  --ok: #15803d;
  --ok-bg: #dcfce7;
  --warn: #b45309;
  --warn-bg: #fef3c7;
  --stale: #b91c1c;
  --stale-bg: #fee2e2;
  --radius: 10px;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.5;
}
header {
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  padding: 14px 20px;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
}
.brand { font-weight: 700; font-size: 1.1rem; }
.meta-bar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; font-size: 0.85rem; color: var(--muted); }
select, input[type="search"] {
  padding: 6px 10px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--surface);
  color: var(--text);
  font-size: 0.9rem;
}
nav.tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 10px 20px;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
}
nav.tabs button {
  border: 1px solid transparent;
  background: transparent;
  color: var(--muted);
  padding: 7px 12px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.88rem;
  font-weight: 500;
}
nav.tabs button.active {
  background: var(--accent-soft);
  color: var(--accent);
  border-color: #bfdbfe;
}
main { max-width: 1120px; margin: 20px auto; padding: 0 16px 40px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin-bottom: 18px; }
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 16px;
  margin-bottom: 14px;
}
.card h2, .card h3 { margin: 0 0 10px; font-size: 1rem; }
.kpi-val { font-size: 1.5rem; font-weight: 700; }
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 600;
}
.badge-fresh { background: var(--ok-bg); color: var(--ok); }
.badge-warning { background: var(--warn-bg); color: var(--warn); }
.badge-stale { background: var(--stale-bg); color: var(--stale); }
.badge-neutral { background: #f1f5f9; color: var(--muted); }
.action-box { margin-top: 10px; display: flex; flex-direction: column; gap: 8px; align-items: flex-start; }
.btn-primary {
  background: var(--accent);
  color: #ffffff;
  border: none;
  border-radius: 6px;
  padding: 8px 14px;
  font-size: 0.88rem;
  font-weight: 600;
  cursor: pointer;
}
.btn-secondary {
  background: #f1f5f9;
  color: var(--text);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 5px 10px;
  font-size: 0.82rem;
  cursor: pointer;
}
.manual-copy-box {
  width: 100%;
  padding: 8px;
  border: 1px solid var(--warn);
  background: var(--warn-bg);
  border-radius: 6px;
  font-size: 0.82rem;
}
.manual-copy-box textarea {
  width: 100%;
  min-height: 54px;
  margin-top: 6px;
  font-family: inherit;
  font-size: 0.82rem;
}
details { margin-top: 4px; font-size: 0.84rem; color: var(--muted); }
pre {
  background: #0f172a;
  color: #f8fafc;
  padding: 10px;
  border-radius: 6px;
  overflow-x: auto;
  font-size: 0.8rem;
}
table { width: 100%; border-collapse: collapse; font-size: 0.86rem; }
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
th { color: var(--muted); font-weight: 600; }
.muted { color: var(--muted); font-size: 0.88rem; }
</style>
</head>
<body>
<header>
  <div class="brand">promotion_pipe — Painel Operacional</div>
  <div class="meta-bar" id="header-meta"></div>
</header>
<nav class="tabs" id="nav-tabs" aria-label="Categorias do painel"></nav>
<main id="app-root"></main>
<script id="dashboard-data" type="application/json">__DASHBOARD_JSON__</script>
<script>
(function() {
  "use strict";
  var CATEGORIES = [
    { id: "overview", label: "Visão Geral" },
    { id: "channels", label: "Canais & Páginas" },
    { id: "content", label: "Conteúdo & Vídeo" },
    { id: "schedule", label: "Agenda & Alertas" },
    { id: "analytics", label: "Análise & Frescor" },
    { id: "audit", label: "Auditoria & Registros" },
    { id: "guide", label: "Como Usar" }
  ];

  var dataEl = document.getElementById("dashboard-data");
  var DATA = JSON.parse(dataEl ? dataEl.textContent : "{}");
  var state = {
    activeTab: "overview",
    selectedSlug: (DATA.projects && DATA.projects.length > 0) ? DATA.projects[0].project_slug : null,
    auditFilter: "all",
    auditSearch: ""
  };

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function isSafeHttpUrl(url) {
    return typeof url === "string" && (url.indexOf("https://") === 0 || url.indexOf("http://") === 0);
  }

  function freshnessBadge(status, labelText) {
    var map = {
      fresh: ["badge badge-fresh", "Atualizado"],
      warning: ["badge badge-warning", "Atenção"],
      stale: ["badge badge-stale", "Desatualizado"]
    };
    var cfg = map[status] || ["badge badge-neutral", status || "Indefinido"];
    return el("span", cfg[0], labelText || cfg[1]);
  }

  async function copyTextWithFallback(text, triggerButton, container) {
    var existingManual = container.querySelector(".manual-copy-box");
    if (existingManual) existingManual.remove();

    var copied = false;
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch (_err) {
        copied = false;
      }
    }
    if (!copied) {
      try {
        var ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.left = "-9999px";
        document.body.appendChild(ta);
        ta.select();
        copied = document.execCommand("copy");
        document.body.removeChild(ta);
      } catch (_err2) {
        copied = false;
      }
    }

    if (copied) {
      var orig = triggerButton.getAttribute("data-orig") || triggerButton.textContent;
      triggerButton.setAttribute("data-orig", orig);
      triggerButton.textContent = "Copiado";
      setTimeout(function() { triggerButton.textContent = orig; }, 1800);
      return;
    }

    var box = el("div", "manual-copy-box");
    box.appendChild(el("div", null, "Cópia automática bloqueada pelo sandbox. Copie manualmente o texto selecionado abaixo:"));
    var manualArea = document.createElement("textarea");
    manualArea.readOnly = true;
    manualArea.value = text;
    box.appendChild(manualArea);
    container.appendChild(box);
    manualArea.focus();
    manualArea.select();
  }

  function buildActionControl(promptLabel, promptText, cliCommand) {
    var wrap = el("div", "action-box");
    var btn = el("button", "btn-primary", promptLabel);
    btn.type = "button";
    btn.addEventListener("click", function() {
      copyTextWithFallback(promptText, btn, wrap);
    });
    wrap.appendChild(btn);

    if (cliCommand) {
      var det = el("details");
      var sum = el("summary", null, "Comando CLI equivalente (avançado)");
      det.appendChild(sum);
      var pre = el("pre", null, cliCommand);
      det.appendChild(pre);
      var cliBtn = el("button", "btn-secondary", "Copiar comando CLI");
      cliBtn.type = "button";
      cliBtn.addEventListener("click", function() {
        copyTextWithFallback(cliCommand, cliBtn, wrap);
      });
      det.appendChild(cliBtn);
      wrap.appendChild(det);
    }
    return wrap;
  }

  function currentProject() {
    if (!DATA.projects || DATA.projects.length === 0) return null;
    for (var i = 0; i < DATA.projects.length; i++) {
      if (DATA.projects[i].project_slug === state.selectedSlug) return DATA.projects[i];
    }
    return DATA.projects[0];
  }

  function renderHeader() {
    var meta = document.getElementById("header-meta");
    clear(meta);
    var integ = DATA.integrity || {};
    var integBadge = el(
      "span",
      integ.status === "ok" ? "badge badge-fresh" : "badge badge-stale",
      "Integridade: " + (integ.status || "desconhecido") + " (" + (integ.verified_files || 0) + " arquivos)"
    );
    meta.appendChild(integBadge);

    if (DATA.projects && DATA.projects.length > 0) {
      var sel = document.createElement("select");
      sel.setAttribute("aria-label", "Selecionar projeto");
      DATA.projects.forEach(function(p) {
        var opt = document.createElement("option");
        opt.value = p.project_slug;
        opt.textContent = p.project_slug + " (" + p.mode + ")";
        if (p.project_slug === state.selectedSlug) opt.selected = true;
        sel.appendChild(opt);
      });
      sel.addEventListener("change", function() {
        state.selectedSlug = sel.value;
        renderMain();
      });
      meta.appendChild(sel);
    }
  }

  function renderTabs() {
    var nav = document.getElementById("nav-tabs");
    clear(nav);
    CATEGORIES.forEach(function(cat) {
      var b = el("button", cat.id === state.activeTab ? "active" : "", cat.label);
      b.type = "button";
      b.addEventListener("click", function() {
        state.activeTab = cat.id;
        renderTabs();
        renderMain();
      });
      nav.appendChild(b);
    });
  }

  function renderOnboarding(root) {
    var card = el("div", "card");
    card.appendChild(el("h2", null, "Bem-vindo ao promotion_pipe"));
    card.appendChild(el("p", "muted", "Nenhum workspace de projeto foi cadastrado ainda. Escolha como deseja iniciar pelo chat do Meta Muse:"));

    var grid = el("div", "grid");
    var cZero = el("div", "card");
    cZero.appendChild(el("h3", null, "Modo 1: Projeto Novo (zero)"));
    cZero.appendChild(el("p", "muted", "Ideal para iniciar um novo nicho do zero, definindo estratégia, marca, canais e conteúdo passo a passo."));
    cZero.appendChild(buildActionControl(
      "Copiar pedido: Iniciar modo zero",
      "Quero iniciar um projeto novo no promotion_pipe em modo zero com o project_slug meu_projeto. Use a skill pp_orchestrator, verifique a integridade, crie o workspace e me guie pela etapa de estratégia.",
      "cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe init-workspace --project-slug meu_projeto --mode zero --connector-accounts '{}'"
    ));
    grid.appendChild(cZero);

    var cRo = el("div", "card");
    cRo.appendChild(el("h3", null, "Modo 2: Conta Existente (existing_readonly)"));
    cRo.appendChild(el("p", "muted", "Conecta canais já ativos em modo seguro somente leitura para auditar e planejar antes de liberar publicações."));
    cRo.appendChild(buildActionControl(
      "Copiar pedido: Iniciar modo existing_readonly",
      "Quero iniciar um projeto no promotion_pipe com conta já existente em modo seguro existing_readonly com o project_slug meu_projeto. Use pp_orchestrator, verifique a integridade, vincule minhas contas em modo leitura e faça a auditoria inicial.",
      "cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe init-workspace --project-slug meu_projeto --mode existing_readonly --connector-accounts '{}'"
    ));
    grid.appendChild(cRo);

    card.appendChild(grid);
    root.appendChild(card);
  }

  function renderThermometerSvg(reports) {
    var svgNS = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("viewBox", "0 0 560 170");
    svg.setAttribute("width", "100%");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Termômetro de 30, 60 e 90 dias");

    var horizons = ["30_days", "60_days", "90_days"];
    var labels = { "30_days": "30 dias", "60_days": "60 dias", "90_days": "90 dias" };
    var colors = { ok: "#16a34a", warning: "#d97706", critical: "#dc2626", none: "#cbd5e1" };

    horizons.forEach(function(h, idx) {
      var rep = reports && reports[h] ? reports[h] : null;
      var therm = rep && rep.thermometer ? rep.thermometer : null;
      var st = therm ? therm.overall_status : "none";
      var y = 24 + idx * 46;

      var txt = document.createElementNS(svgNS, "text");
      txt.setAttribute("x", "10");
      txt.setAttribute("y", String(y + 18));
      txt.setAttribute("font-size", "13");
      txt.setAttribute("fill", "#0f172a");
      txt.textContent = labels[h] + " (" + (st === "none" ? "sem relatório" : st) + ")";
      svg.appendChild(txt);

      var bgRect = document.createElementNS(svgNS, "rect");
      bgRect.setAttribute("x", "190");
      bgRect.setAttribute("y", String(y + 4));
      bgRect.setAttribute("width", "340");
      bgRect.setAttribute("height", "18");
      bgRect.setAttribute("rx", "9");
      bgRect.setAttribute("fill", "#e2e8f0");
      svg.appendChild(bgRect);

      var fillWidth = st === "ok" ? 340 : (st === "warning" ? 210 : (st === "critical" ? 105 : 24));
      var fgRect = document.createElementNS(svgNS, "rect");
      fgRect.setAttribute("x", "190");
      fgRect.setAttribute("y", String(y + 4));
      fgRect.setAttribute("width", String(fillWidth));
      fgRect.setAttribute("height", "18");
      fgRect.setAttribute("rx", "9");
      fgRect.setAttribute("fill", colors[st] || colors.none);
      svg.appendChild(fgRect);
    });
    return svg;
  }

  function renderOverview(root, p) {
    var grid = el("div", "grid");
    var kpis = [
      ["Modo do Workspace", p.mode],
      ["Peças de Conteúdo", String(p.content.total_pieces)],
      ["Itens na Fila", String(p.publishing.queue_items.length)],
      ["Alertas Pós-Publicação", String(p.publishing.pending_alerts.length)]
    ];
    kpis.forEach(function(item) {
      var c = el("div", "card");
      c.appendChild(el("div", "muted", item[0]));
      c.appendChild(el("div", "kpi-val", item[1]));
      grid.appendChild(c);
    });
    root.appendChild(grid);

    var att = el("div", "card");
    att.appendChild(el("h2", null, "Precisa da sua atenção agora"));
    if (!p.attention_items || p.attention_items.length === 0) {
      att.appendChild(el("p", "muted", "Nenhuma pendência crítica ou item desatualizado no momento."));
    } else {
      var ul = el("ul");
      p.attention_items.forEach(function(it) {
        var li = el("li");
        li.appendChild(freshnessBadge(it.severity === "critical" ? "stale" : "warning", it.kind));
        li.appendChild(document.createTextNode(" " + it.message));
        ul.appendChild(li);
      });
      att.appendChild(ul);
    }
    att.appendChild(buildActionControl(
      "Copiar pedido: Revisar pendências do projeto",
      "Analise as pendências atuais do projeto " + p.project_slug + " no promotion_pipe e me diga o próximo passo recomendado sem alterar dados automaticamente.",
      "cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe dashboard-export"
    ));
    root.appendChild(att);
  }

  function renderChannels(root, p) {
    var card = el("div", "card");
    card.appendChild(el("h2", null, "Contas Vinculadas (ProjectBinding)"));
    var accounts = (p.channels && p.channels.binding && p.channels.binding.connector_accounts) || {};
    var tbl = el("table");
    var thead = el("thead");
    var hr = el("tr");
    hr.appendChild(el("th", null, "Conector"));
    hr.appendChild(el("th", null, "Contas Autorizadas"));
    thead.appendChild(hr);
    tbl.appendChild(thead);
    var tbody = el("tbody");
    Object.keys(accounts).forEach(function(conn) {
      var tr = el("tr");
      tr.appendChild(el("td", null, conn));
      tr.appendChild(el("td", null, (accounts[conn] || []).join(", ") || "nenhuma"));
      tbody.appendChild(tr);
    });
    tbl.appendChild(tbody);
    card.appendChild(tbl);
    root.appendChild(card);

    var epCard = el("div", "card");
    epCard.appendChild(el("h2", null, "Páginas Publicadas & Estados de Canal"));
    var endpoints = p.channels.published_endpoints || [];
    if (endpoints.length === 0) {
      epCard.appendChild(el("p", "muted", "Nenhum endpoint publicado registrado."));
    } else {
      endpoints.forEach(function(ep) {
        var row = el("p");
        row.appendChild(el("strong", null, ep.endpoint_type + ": "));
        if (isSafeHttpUrl(ep.url)) {
          var a = document.createElement("a");
          a.href = ep.url;
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.textContent = ep.url;
          row.appendChild(a);
        } else {
          row.appendChild(el("span", "badge badge-stale", "URL bloqueada por esquema inválido"));
        }
        epCard.appendChild(row);
      });
    }
    var states = p.channels.channel_states || [];
    if (states.length > 0) {
      var stbl = el("table");
      var stbody = el("tbody");
      states.forEach(function(st) {
        var tr = el("tr");
        tr.appendChild(el("td", null, st.channel));
        tr.appendChild(el("td", null, st.step_key));
        tr.appendChild(el("td", null, st.status));
        tr.appendChild(el("td", null, st.updated_at));
        stbody.appendChild(tr);
      });
      stbl.appendChild(stbody);
      epCard.appendChild(stbl);
    }
    root.appendChild(epCard);
  }

  function renderContent(root, p) {
    var c = el("div", "card");
    c.appendChild(el("h2", null, "Conteúdo & Vídeo"));
    var counts = p.content.counts_by_status || {};
    c.appendChild(el("p", null, "Rascunhos (draft): " + (counts.draft || 0) + " | Aprovados (approved): " + (counts.approved || 0) + " | Rejeitados (rejected): " + (counts.rejected || 0)));
    var modes = p.content.video_modes || {};
    c.appendChild(el("p", null, "Modos de vídeo — image_local_edit: " + (modes.image_local_edit || 0) + " | flow_clips_local_edit: " + (modes.flow_clips_local_edit || 0)));
    c.appendChild(el("p", null, "Cenas bloqueadas por FinOps: " + (p.content.finops_blocked_scenes || []).length));
    c.appendChild(el("p", null, "Peças com comment_automation configurado: " + (p.content.comment_automation_pieces || []).length));

    var dossiers = p.content.product_dossiers || [];
    if (dossiers.length > 0) {
      var tbl = el("table");
      var tbody = el("tbody");
      dossiers.forEach(function(d) {
        var tr = el("tr");
        tr.appendChild(el("td", null, d.product_id));
        tr.appendChild(el("td", null, d.model_name));
        var tdAge = el("td");
        tdAge.appendChild(freshnessBadge(d.freshness.status, d.freshness.label + " (" + d.freshness.age_days + "d)"));
        tr.appendChild(tdAge);
        tbody.appendChild(tr);
      });
      tbl.appendChild(tbody);
      c.appendChild(tbl);
    } else {
      c.appendChild(el("p", "muted", "Nenhum dossiê de produto cadastrado."));
    }
    root.appendChild(c);
  }

  function renderSchedule(root, p) {
    var c = el("div", "card");
    c.appendChild(el("h2", null, "Agenda & Alertas (-03:00)"));
    var items = p.publishing.queue_items || [];
    if (items.length === 0) {
      c.appendChild(el("p", "muted", "Nenhum item na fila de publicação."));
    } else {
      var tbl = el("table");
      var thead = el("thead");
      var hr = el("tr");
      ["Agendado (-03:00)", "Canal", "Status", "Automação", "Rótulo IA", "Alertas"].forEach(function(h) {
        hr.appendChild(el("th", null, h));
      });
      thead.appendChild(hr);
      tbl.appendChild(thead);
      var tbody = el("tbody");
      items.forEach(function(it) {
        var tr = el("tr");
        tr.appendChild(el("td", null, it.scheduled_at));
        tr.appendChild(el("td", null, it.channel + " (" + it.target_account_id + ")"));
        tr.appendChild(el("td", null, it.status));
        tr.appendChild(el("td", null, it.automation_status || "not_applicable"));
        tr.appendChild(el("td", null, it.native_ai_label_status || "not_applicable"));
        tr.appendChild(el("td", null, String((it.alerts || []).length)));
        tbody.appendChild(tr);
      });
      tbl.appendChild(tbody);
      c.appendChild(tbl);
    }
    root.appendChild(c);
  }

  function renderAnalytics(root, p) {
    var c = el("div", "card");
    c.appendChild(el("h2", null, "Frescor dos Dados"));
    var f = p.analytics.freshness || {};
    [
      ["Última coleta social", f.social_collection],
      ["Última importação de marketplace", f.marketplace_import],
      ["Dossiês de produto", f.product_dossiers]
    ].forEach(function(row) {
      var pEl = el("p");
      pEl.appendChild(el("strong", null, row[0] + ": "));
      if (row[1]) {
        pEl.appendChild(freshnessBadge(row[1].status, row[1].label));
        pEl.appendChild(document.createTextNode(" — " + (row[1].timestamp || "sem registro")));
      }
      c.appendChild(pEl);
    });
    root.appendChild(c);

    var thermCard = el("div", "card");
    thermCard.appendChild(el("h2", null, "Termômetro 30 / 60 / 90 dias"));
    thermCard.appendChild(renderThermometerSvg(p.analytics.thermometer_reports));
    thermCard.appendChild(buildActionControl(
      "Copiar pedido: Atualizar coleta e gerar relatório",
      "Atualize os snapshots sociais/marketplaces do projeto " + p.project_slug + " e gere o relatório analytics-report de 30_days.",
      "cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe analytics-report --project-slug " + p.project_slug + " --horizon 30_days"
    ));
    root.appendChild(thermCard);
  }

  function renderAudit(root, p) {
    var c = el("div", "card");
    c.appendChild(el("h2", null, "Auditoria, Consentimentos & Quarentena (Somente Leitura)"));
    var controls = el("div", "meta-bar");
    var sel = document.createElement("select");
    [["all", "Todos"], ["audit", "Audit Log"], ["consents", "Consentimentos"], ["quarantine", "Quarentena (untrusted)"]].forEach(function(o) {
      var opt = document.createElement("option");
      opt.value = o[0];
      opt.textContent = o[1];
      if (o[0] === state.auditFilter) opt.selected = true;
      sel.appendChild(opt);
    });
    sel.addEventListener("change", function() {
      state.auditFilter = sel.value;
      renderMain();
    });
    var search = document.createElement("input");
    search.type = "search";
    search.placeholder = "Filtrar registros...";
    search.value = state.auditSearch;
    search.addEventListener("input", function() {
      state.auditSearch = search.value.toLowerCase();
      renderMain();
    });
    controls.appendChild(sel);
    controls.appendChild(search);
    c.appendChild(controls);

    var rows = [];
    if (state.auditFilter === "all" || state.auditFilter === "audit") {
      (p.audit.audit_log || []).forEach(function(a) {
        rows.push({ kind: "audit_log", trust: "trusted", time: a.created_at, summary: a.event_type + ": " + JSON.stringify(a.details) });
      });
    }
    if (state.auditFilter === "all" || state.auditFilter === "consents") {
      (p.audit.consents || []).forEach(function(co) {
        rows.push({ kind: "consent", trust: co.approved_by_user ? "approved" : "pending", time: co.created_at, summary: co.source + " (" + co.query_scope + ")" });
      });
    }
    if (state.auditFilter === "all" || state.auditFilter === "quarantine") {
      (p.audit.quarantine || []).forEach(function(q) {
        rows.push({ kind: "quarantine", trust: q.trust_level || "untrusted", time: q.ingested_at, summary: "[" + (q.injection_detected ? "injection_detected" : "clean") + "] " + q.sanitized_text });
      });
    }

    var filtered = rows.filter(function(r) {
      if (!state.auditSearch) return true;
      return (r.kind + " " + r.trust + " " + r.summary).toLowerCase().indexOf(state.auditSearch) !== -1;
    });

    var tbl = el("table");
    var tbody = el("tbody");
    filtered.forEach(function(r) {
      var tr = el("tr");
      tr.appendChild(el("td", null, r.kind));
      var tdTrust = el("td");
      tdTrust.appendChild(el("span", r.trust === "untrusted" ? "badge badge-stale" : "badge badge-neutral", r.trust));
      tr.appendChild(tdTrust);
      tr.appendChild(el("td", null, r.time));
      tr.appendChild(el("td", null, r.summary));
      tbody.appendChild(tr);
    });
    tbl.appendChild(tbody);
    c.appendChild(tbl);
    root.appendChild(c);
  }

  function renderGuide(root) {
    var c = el("div", "card");
    c.appendChild(el("h2", null, "Como Usar este Painel"));
    c.appendChild(el("p", null, "Este painel é 100% offline e somente leitura. Ele roda dentro do sandbox do Space no Meta Muse sem alterar seus arquivos nem disparar comandos diretamente."));
    c.appendChild(el("p", null, "Cores de frescor: Verde (Atualizado) = dentro do prazo; Amarelo (Atenção) = próximo do vencimento; Vermelho (Desatualizado) = exige atualização ou sem registro."));
    c.appendChild(el("p", null, "Por que os botões copiam pedidos? Por segurança (HITL e sandbox), você copia o pedido pronto, cola no chat do Meta Muse e confirma as ações quando solicitado."));
    c.appendChild(buildActionControl(
      "Copiar exemplo: Atualizar painel agora",
      "Execute dashboard-export no promotion_pipe e me mostre o resumo atualizado do painel.",
      "cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe dashboard-export"
    ));
    root.appendChild(c);
  }

  function renderMain() {
    var root = document.getElementById("app-root");
    clear(root);
    if (state.activeTab === "guide") {
      renderGuide(root);
      return;
    }
    var p = currentProject();
    if (!p) {
      renderOnboarding(root);
      return;
    }
    if (state.activeTab === "overview") renderOverview(root, p);
    else if (state.activeTab === "channels") renderChannels(root, p);
    else if (state.activeTab === "content") renderContent(root, p);
    else if (state.activeTab === "schedule") renderSchedule(root, p);
    else if (state.activeTab === "analytics") renderAnalytics(root, p);
    else if (state.activeTab === "audit") renderAudit(root, p);
  }

  renderHeader();
  renderTabs();
  renderMain();
})();
</script>
</body>
</html>
"""


class DashboardEngine:
    """Agrega estado read-only dos workspaces e exporta dashboard.json + dashboard.html."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.workspaces_dir = self.root_dir / "workspaces"

    def _resolve_output_dir(self, output_dir: Path | None) -> Path:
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
                raise PathTraversalError(
                    f"Symlink externo bloqueado para {label}."
                )

    @staticmethod
    def _open_readonly_db(db_path: Path) -> contextlib.closing[sqlite3.Connection]:
        conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return contextlib.closing(conn)

    @staticmethod
    def _existing_tables(conn: sqlite3.Connection) -> set[str]:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        return {str(r["name"]) for r in rows}

    @staticmethod
    def _evaluate_freshness(
        timestamp_raw: str | None,
        ref_time: datetime,
        thresholds: FreshnessThresholds,
    ) -> dict[str, Any]:
        dt = _parse_iso_utc(timestamp_raw)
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

    def _read_workspace_project(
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
                    d_fresh = self._evaluate_freshness(r["updated_at"], ref_time, thresholds)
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
                    consents.append(
                        {
                            **dict(r),
                            "approved_by_user": bool(r["approved_by_user"]),
                        }
                    )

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
                    thermometer_reports[horizon] = json.loads(
                        rep_file.read_text(encoding="utf-8")
                    )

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
            "social_collection": self._evaluate_freshness(last_social_ts, ref_time, thresholds),
            "marketplace_import": self._evaluate_freshness(last_mkt_ts, ref_time, thresholds),
            "product_dossiers": self._evaluate_freshness(latest_dossier_ts, ref_time, thresholds),
        }

        pending_alerts: list[dict[str, Any]] = []
        for qi in queue_items:
            if qi["status"] == "published" and qi["alerts"]:
                pending_alerts.append(
                    {"queue_id": qi["queue_id"], "alerts": qi["alerts"]}
                )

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
            "attention_items": attention_items,
            "channels": {
                "binding": binding.to_dict(),
                "published_endpoints": published_endpoints,
                "channel_states": channel_states,
            },
            "content": {
                "total_pieces": len(pieces),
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
                "freshness": freshness,
                "thermometer_reports": thermometer_reports,
            },
            "audit": {
                "audit_log": audit_rows,
                "consents": consents,
                "quarantine": quarantine_records,
            },
        }

    def export_dashboard(self, options: DashboardExportOptions) -> dict[str, Any]:
        """Executa varredura somente leitura e exporta dashboard.json + dashboard.html."""
        out_dir = self._resolve_output_dir(options.output_dir)
        ref_time = _normalize_utc(options.reference_time or datetime.now(timezone.utc))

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
                        self._read_workspace_project(
                            entry.name, entry, ref_time, options.thresholds
                        )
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

        payload: dict[str, Any] = {
            "schema_version": "1.0",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "reference_time": ref_time.isoformat(),
            "integrity": {
                "status": "ok",
                "verified_files": options.integrity_verified_files,
            },
            "freshness_thresholds": {
                "warning_days": options.thresholds.warning_days,
                "stale_days": options.thresholds.stale_days,
            },
            "onboarding": {
                "active": len(projects) == 0,
                "modes": ["zero", "existing_readonly"],
            },
            "projects": _redact_secrets(projects),
            "invalid_workspaces": _redact_secrets(invalid_workspaces),
        }

        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / "dashboard.json"
        html_path = out_dir / "dashboard.html"

        for target in (json_path, html_path):
            if target.is_symlink():
                raise PathTraversalError(
                    f"Destino de exportação não pode ser symlink: {target.name}"
                )

        json_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        neutralized = _neutralize_embedded_json(payload)
        html_content = _SPA_HTML_TEMPLATE.replace("__DASHBOARD_JSON__", neutralized)
        html_path.write_text(html_content, encoding="utf-8", newline="\n")

        return {
            "projects_count": len(projects),
            "invalid_workspaces_count": len(invalid_workspaces),
            "integrity_verified_files": options.integrity_verified_files,
            "json_path": str(json_path),
            "html_path": str(html_path),
        }
