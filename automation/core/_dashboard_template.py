"""Template HTML/CSS/JS/SVG offline, acessível e mobile-first para o painel SPA."""

from __future__ import annotations

_SPA_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Painel de Divulgação — Visão Simples</title>
<style>
:root {
  --bg: #f8fafc;
  --surface: #ffffff;
  --border: #cbd5e1;
  --text: #0f172a;
  --muted: #475569;
  --accent: #1d4ed8;
  --accent-soft: #eff6ff;
  --ok: #15803d;
  --ok-bg: #dcfce7;
  --warn: #92400e;
  --warn-bg: #fef3c7;
  --stale: #991b1b;
  --stale-bg: #fee2e2;
  --neutral: #334155;
  --neutral-bg: #f1f5f9;
  --radius: 12px;
}
* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  overflow-x: hidden;
  font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.55;
}
header {
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  padding: 14px 18px;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
}
.brand { font-weight: 700; font-size: 1.08rem; }
.meta-bar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; font-size: 0.9rem; }
select, input[type="search"] {
  min-height: 44px;
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
  color: var(--text);
  font-size: 0.92rem;
}
select:focus-visible, input:focus-visible, button:focus-visible, a:focus-visible {
  outline: 3px solid #2563eb;
  outline-offset: 2px;
}
nav.tabs {
  display: flex;
  gap: 6px;
  padding: 10px 16px;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}
nav.tabs button {
  flex: 0 0 auto;
  min-height: 44px;
  min-width: 44px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--muted);
  padding: 8px 14px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 0.9rem;
  font-weight: 600;
  white-space: nowrap;
}
nav.tabs button.active {
  background: var(--accent-soft);
  color: var(--accent);
  border-color: #93c5fd;
}
main { max-width: 1040px; margin: 18px auto; padding: 0 14px 44px; }
.purpose-line { margin: 0 0 14px; color: var(--muted); font-size: 0.95rem; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-bottom: 16px; }
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 16px;
  margin-bottom: 14px;
}
.card h2, .card h3 { margin: 0 0 8px; font-size: 1.02rem; }
.kpi-val { font-size: 1.35rem; font-weight: 700; margin-top: 4px; }
.badge {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 600;
  white-space: nowrap;
}
.badge-fresh, .badge-ok { background: var(--ok-bg); color: var(--ok); }
.badge-warning, .badge-warn { background: var(--warn-bg); color: var(--warn); }
.badge-stale { background: var(--stale-bg); color: var(--stale); }
.badge-neutral { background: var(--neutral-bg); color: var(--neutral); }
.action-box { margin-top: 12px; display: flex; flex-direction: column; gap: 8px; align-items: flex-start; }
.btn-primary {
  min-height: 44px;
  min-width: 44px;
  background: var(--accent);
  color: #ffffff;
  border: none;
  border-radius: 8px;
  padding: 10px 16px;
  font-size: 0.92rem;
  font-weight: 600;
  cursor: pointer;
}
.step-hint { font-size: 0.84rem; color: var(--muted); }
.sr-live {
  margin-top: 4px;
  font-size: 0.86rem;
  font-weight: 600;
  color: var(--ok);
}
.manual-copy-box {
  width: 100%;
  padding: 10px;
  border: 1px solid var(--warn);
  background: var(--warn-bg);
  border-radius: 8px;
  font-size: 0.86rem;
}
.manual-copy-box textarea {
  width: 100%;
  min-height: 60px;
  margin-top: 6px;
  font-family: inherit;
  font-size: 0.86rem;
}
.table-wrap { width: 100%; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--border); vertical-align: top; }
th { color: var(--muted); font-weight: 600; }
.muted { color: var(--muted); font-size: 0.9rem; }
.field-group { display: flex; flex-direction: column; gap: 4px; }
.field-group label { font-size: 0.82rem; font-weight: 600; color: var(--muted); }
@media (max-width: 640px) {
  header { padding: 12px 14px; }
  nav.tabs { padding: 8px 12px; }
  main { padding: 0 10px 36px; }
  .card { padding: 14px; }
}
</style>
</head>
<body>
<header>
  <div class="brand">Painel de Acompanhamento</div>
  <div class="meta-bar" id="header-meta"></div>
</header>
<nav class="tabs" id="nav-tabs" aria-label="Seções do painel"></nav>
<main id="app-root"></main>
<div id="copy-status" class="sr-live" aria-live="polite" style="padding: 0 18px 14px;"></div>
<script id="dashboard-data" type="application/json">__DASHBOARD_JSON__</script>
<script>
(function() {
  "use strict";
  var CATEGORIES = [
    { id: "today", label: "Hoje", purpose: "Veja em segundos como está sua operação hoje e o que precisa da sua atenção." },
    { id: "posts", label: "Posts e agenda", purpose: "Acompanhe suas próximas publicações e o que já foi ao ar." },
    { id: "products", label: "Produtos e vídeos", purpose: "Confira os produtos cadastrados e o andamento dos seus conteúdos." },
    { id: "channels", label: "Canais e página de links", purpose: "Veja quais redes estão conectadas e acesse sua página de links." },
    { id: "results", label: "Resultados", purpose: "Acompanhe quando seus números foram atualizados e o retorno das metas." },
    { id: "history", label: "Histórico e segurança", purpose: "Consulte os registros recentes de ações, autorizações e revisões de segurança." },
    { id: "guide", label: "Como usar", purpose: "Entenda de forma simples como navegar e usar os botões do painel." }
  ];

  var dataEl = document.getElementById("dashboard-data");
  var DATA = JSON.parse(dataEl ? dataEl.textContent : "{}");
  var state = {
    activeTab: "today",
    selectedKey: (DATA.projects && DATA.projects.length > 0) ? DATA.projects[0].key : null,
    historyFilter: "all",
    historySearch: "",
    lastCopyMsg: ""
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

  function statusBadge(tone, text) {
    var cls = "badge badge-neutral";
    if (tone === "ok" || tone === "fresh") cls = "badge badge-fresh";
    else if (tone === "warn" || tone === "warning") cls = "badge badge-warning";
    else if (tone === "stale" || tone === "critical") cls = "badge badge-stale";
    var prefix = tone === "stale" || tone === "critical" ? "Atenção: " : (tone === "warn" || tone === "warning" ? "Aviso: " : "");
    return el("span", cls, prefix + String(text || ""));
  }

  async function copyTextWithFallback(text, container) {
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

    var liveEl = document.getElementById("copy-status");
    if (copied) {
      var msg = "Copiado. Agora cole no chat com o Muse.";
      state.lastCopyMsg = msg;
      if (liveEl) liveEl.textContent = msg;
      var feedback = container.querySelector(".copy-feedback");
      if (!feedback) {
        feedback = el("div", "sr-live copy-feedback", msg);
        container.appendChild(feedback);
      } else {
        feedback.textContent = msg;
      }
      return;
    }

    if (liveEl) liveEl.textContent = "Não foi possível copiar automaticamente. Selecione e copie o texto abaixo.";
    var box = el("div", "manual-copy-box");
    box.appendChild(el("div", null, "Cópia automática bloqueada neste navegador. Selecione e copie o texto abaixo:"));
    var manualArea = document.createElement("textarea");
    manualArea.readOnly = true;
    manualArea.value = text;
    box.appendChild(manualArea);
    container.appendChild(box);
    manualArea.focus();
    manualArea.select();
  }

  function buildGuidedButton(label, promptText) {
    var wrap = el("div", "action-box");
    var btn = el("button", "btn-primary", label);
    btn.type = "button";
    btn.addEventListener("click", function() {
      copyTextWithFallback(promptText, wrap);
    });
    wrap.appendChild(btn);
    wrap.appendChild(el("div", "step-hint", "Toque para copiar -> Cole no chat com o Muse -> Confirme quando ele pedir"));
    return wrap;
  }

  function currentProject() {
    if (!DATA.projects || DATA.projects.length === 0) return null;
    for (var i = 0; i < DATA.projects.length; i++) {
      if (DATA.projects[i].key === state.selectedKey) return DATA.projects[i];
    }
    return DATA.projects[0];
  }

  function renderHeader() {
    var meta = document.getElementById("header-meta");
    clear(meta);
    var integ = DATA.integrity_summary || {};
    meta.appendChild(statusBadge(integ.status_ok ? "ok" : "stale", integ.summary_text || "Sistema conferido"));

    if (DATA.projects && DATA.projects.length > 0) {
      var fg = el("div", "field-group");
      var lbl = el("label", null, "Projeto ativo");
      lbl.setAttribute("for", "project-selector");
      var sel = document.createElement("select");
      sel.id = "project-selector";
      DATA.projects.forEach(function(p) {
        var opt = document.createElement("option");
        opt.value = p.key;
        opt.textContent = p.display_name;
        if (p.key === state.selectedKey) opt.selected = true;
        sel.appendChild(opt);
      });
      sel.addEventListener("change", function() {
        state.selectedKey = sel.value;
        renderMain();
      });
      fg.appendChild(lbl);
      fg.appendChild(sel);
      meta.appendChild(fg);
    }
  }

  function renderTabs() {
    var nav = document.getElementById("nav-tabs");
    nav.setAttribute("role", "tablist");
    clear(nav);
    CATEGORIES.forEach(function(cat, idx) {
      var isActive = cat.id === state.activeTab;
      var b = el("button", isActive ? "active" : "", cat.label);
      b.type = "button";
      b.id = "tab-" + cat.id;
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", isActive ? "true" : "false");
      b.setAttribute("tabindex", isActive ? "0" : "-1");
      b.addEventListener("click", function() {
        state.activeTab = cat.id;
        renderTabs();
        renderMain();
      });
      b.addEventListener("keydown", function(ev) {
        var nextIdx = idx;
        if (ev.key === "ArrowRight") nextIdx = (idx + 1) % CATEGORIES.length;
        else if (ev.key === "ArrowLeft") nextIdx = (idx - 1 + CATEGORIES.length) % CATEGORIES.length;
        else if (ev.key === "Home") nextIdx = 0;
        else if (ev.key === "End") nextIdx = CATEGORIES.length - 1;
        else return;
        ev.preventDefault();
        state.activeTab = CATEGORIES[nextIdx].id;
        renderTabs();
        renderMain();
        var targetBtn = document.getElementById("tab-" + CATEGORIES[nextIdx].id);
        if (targetBtn) targetBtn.focus();
      });
      nav.appendChild(b);
    });
  }

  function renderOnboarding(root) {
    var card = el("div", "card");
    card.appendChild(el("h2", null, "Bem-vindo ao seu painel de divulgação"));
    card.appendChild(el("p", "muted", "Você ainda não cadastrou nenhum projeto. Escolha abaixo como prefere começar:"));
    var grid = el("div", "grid");
    var modes = (DATA.onboarding && DATA.onboarding.modes) || [];
    modes.forEach(function(m) {
      var c = el("div", "card");
      c.appendChild(el("h3", null, m.title));
      c.appendChild(el("p", "muted", m.description));
      c.appendChild(buildGuidedButton(m.button_label, m.prompt));
      grid.appendChild(c);
    });
    card.appendChild(grid);
    root.appendChild(card);
  }

  function renderToday(root, p) {
    var t = p.today || {};
    var headCard = el("div", "card");
    headCard.appendChild(el("h2", null, "1. Como estou hoje"));
    headCard.appendChild(statusBadge(p.mode_tone, p.mode_label));
    headCard.appendChild(el("p", null, p.header_summary));
    (t.plain_summary || []).forEach(function(line) {
      headCard.appendChild(el("p", "muted", line));
    });
    root.appendChild(headCard);

    var nextCard = el("div", "card");
    nextCard.appendChild(el("h2", null, "Próxima publicação"));
    if (t.next_publication) {
      var np = t.next_publication;
      nextCard.appendChild(el("p", null, np.piece_title + " — " + np.channel_label + " (" + np.when_human + ")"));
      nextCard.appendChild(statusBadge(np.tone, np.status_label));
    } else {
      nextCard.appendChild(el("p", "muted", "Nenhuma publicação agendada no momento. Isso é normal quando você está começando."));
    }
    if (t.upcoming_summary && t.upcoming_summary.length > 0) {
      var ulUp = el("ul");
      t.upcoming_summary.forEach(function(u) {
        ulUp.appendChild(el("li", null, u));
      });
      nextCard.appendChild(ulUp);
    }
    root.appendChild(nextCard);

    var attCard = el("div", "card");
    attCard.appendChild(el("h2", null, "2. Precisa da sua atenção"));
    var attItems = t.attention_items || [];
    if (attItems.length === 0) {
      attCard.appendChild(el("p", "muted", "Tudo certo por aqui. Nenhuma pendência exige sua ação agora."));
    } else {
      attItems.forEach(function(item) {
        var box = el("div", "card");
        box.appendChild(statusBadge(item.severity, item.title));
        box.appendChild(el("p", null, "O que aconteceu: " + item.what_happened));
        box.appendChild(el("p", "muted", "Por que importa: " + item.why_it_matters));
        box.appendChild(el("p", "muted", "Se não resolver: " + item.consequence));
        box.appendChild(buildGuidedButton(item.action_label, item.action_prompt));
        attCard.appendChild(box);
      });
    }
    root.appendChild(attCard);

    var stepCard = el("div", "card");
    stepCard.appendChild(el("h2", null, "3. Qual é o próximo passo"));
    stepCard.appendChild(buildGuidedButton(
      "Copiar pedido para atualizar este painel",
      "Atualize meu painel de acompanhamento e me mostre o resumo de hoje."
    ));
    root.appendChild(stepCard);
  }

  function renderPosts(root, p) {
    var ps = p.posts || {};
    var card = el("div", "card");
    card.appendChild(el("h2", null, "Situação das publicações"));
    card.appendChild(el("p", null, ps.summary_text || "Sem publicações registradas ainda."));
    var items = ps.items || [];
    if (items.length > 0) {
      var wrap = el("div", "table-wrap");
      var tbl = el("table");
      var thead = el("thead");
      var hr = el("tr");
      ["Conteúdo", "Rede", "Quando", "Situação", "Acompanhamento"].forEach(function(h) {
        hr.appendChild(el("th", null, h));
      });
      thead.appendChild(hr);
      tbl.appendChild(thead);
      var tbody = el("tbody");
      items.forEach(function(it) {
        var tr = el("tr");
        tr.appendChild(el("td", null, it.piece_title));
        tr.appendChild(el("td", null, it.channel_label));
        tr.appendChild(el("td", null, it.when_human));
        var tdSt = el("td");
        tdSt.appendChild(statusBadge(it.tone, it.status_label));
        tr.appendChild(tdSt);
        tr.appendChild(el("td", null, it.post_publish_summary));
        tbody.appendChild(tr);
      });
      tbl.appendChild(tbody);
      wrap.appendChild(tbl);
      card.appendChild(wrap);
    }
    card.appendChild(buildGuidedButton(
      "Copiar pedido para agendar um novo post",
      "Quero agendar o próximo conteúdo aprovado do projeto " + p.display_name + " para o melhor horário."
    ));
    root.appendChild(card);
  }

  function renderProducts(root, p) {
    var pv = p.products_and_videos || {};
    var card = el("div", "card");
    card.appendChild(el("h2", null, "Resumo de produtos e conteúdos"));
    card.appendChild(el("p", null, pv.summary_text || ""));
    card.appendChild(el("p", "muted", pv.video_modes_summary || ""));
    if (pv.finops_blocked_count > 0) {
      card.appendChild(statusBadge("warn", String(pv.finops_blocked_count) + " cena(s) pausada(s) pelo limite de tentativas"));
    }
    var dossiers = pv.dossiers || [];
    if (dossiers.length > 0) {
      var wrap = el("div", "table-wrap");
      var tbl = el("table");
      var tbody = el("tbody");
      dossiers.forEach(function(d) {
        var tr = el("tr");
        tr.appendChild(el("td", null, d.name));
        var tdAge = el("td");
        tdAge.appendChild(statusBadge(d.freshness_status, d.age_label));
        tr.appendChild(tdAge);
        tbody.appendChild(tr);
      });
      tbl.appendChild(tbody);
      wrap.appendChild(tbl);
      card.appendChild(wrap);
    } else {
      card.appendChild(el("p", "muted", "Nenhum produto cadastrado ainda. Quando você cadastrar um produto, ele aparecerá aqui."));
    }
    var caItems = pv.comment_automation_items || [];
    if (caItems.length > 0) {
      card.appendChild(el("h3", null, "Respostas automáticas configuradas"));
      var ul = el("ul");
      caItems.forEach(function(ca) {
        ul.appendChild(el("li", null, ca.piece_title + " — palavra-chave: " + ca.keyword));
      });
      card.appendChild(ul);
    }
    card.appendChild(buildGuidedButton(
      "Copiar pedido para criar um novo vídeo",
      "Quero preparar um novo roteiro e vídeo para o projeto " + p.display_name + " usando as fotos reais do produto."
    ));
    root.appendChild(card);
  }

  function renderChannels(root, p) {
    var ch = p.channels_and_links || {};
    var card = el("div", "card");
    card.appendChild(el("h2", null, "Redes conectadas"));
    card.appendChild(el("p", null, ch.summary_text || ""));
    var conns = ch.connected_channels || [];
    if (conns.length === 0) {
      card.appendChild(el("p", "muted", "Nenhuma rede conectada ainda."));
    } else {
      var ul = el("ul");
      conns.forEach(function(c) {
        ul.appendChild(el("li", null, c.channel_label + ": " + c.accounts_count_label));
      });
      card.appendChild(ul);
    }
    var pages = ch.published_pages || [];
    card.appendChild(el("h3", null, "Página de links publicada"));
    if (pages.length === 0) {
      card.appendChild(el("p", "muted", "Sua página de links ainda não foi publicada."));
    } else {
      pages.forEach(function(pg) {
        var pEl = el("p");
        pEl.appendChild(el("strong", null, pg.label + ": "));
        if (isSafeHttpUrl(pg.url)) {
          var a = document.createElement("a");
          a.href = pg.url;
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.textContent = pg.url;
          pEl.appendChild(a);
        } else {
          pEl.appendChild(statusBadge("stale", "Endereço inválido bloqueado"));
        }
        card.appendChild(pEl);
      });
    }
    card.appendChild(buildGuidedButton(
      "Copiar pedido para revisar canais e página",
      "Revise os canais conectados e a página de links do projeto " + p.display_name + "."
    ));
    root.appendChild(card);
  }

  function renderThermometerSvg(horizons) {
    var svgNS = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("viewBox", "0 0 560 170");
    svg.setAttribute("width", "100%");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Termômetro de resultados para 30, 60 e 90 dias");
    var titleEl = document.createElementNS(svgNS, "title");
    titleEl.textContent = "Termômetro de resultados para 30, 60 e 90 dias";
    svg.appendChild(titleEl);

    var colors = { ok: "#15803d", warn: "#b45309", critical: "#991b1b", neutral: "#94a3b8" };
    horizons.forEach(function(h, idx) {
      var y = 24 + idx * 46;
      var txt = document.createElementNS(svgNS, "text");
      txt.setAttribute("x", "10");
      txt.setAttribute("y", String(y + 18));
      txt.setAttribute("font-size", "13");
      txt.setAttribute("fill", "#0f172a");
      txt.textContent = h.horizon_label + " — " + h.status_label;
      svg.appendChild(txt);

      var bgRect = document.createElementNS(svgNS, "rect");
      bgRect.setAttribute("x", "210");
      bgRect.setAttribute("y", String(y + 4));
      bgRect.setAttribute("width", "320");
      bgRect.setAttribute("height", "18");
      bgRect.setAttribute("rx", "9");
      bgRect.setAttribute("fill", "#e2e8f0");
      svg.appendChild(bgRect);

      var fgRect = document.createElementNS(svgNS, "rect");
      fgRect.setAttribute("x", "210");
      fgRect.setAttribute("y", String(y + 4));
      fgRect.setAttribute("width", String(Math.round(320 * (h.progress_pct / 100))));
      fgRect.setAttribute("height", "18");
      fgRect.setAttribute("rx", "9");
      fgRect.setAttribute("fill", colors[h.tone] || colors.neutral);
      svg.appendChild(fgRect);
    });
    return svg;
  }

  function renderResults(root, p) {
    var res = p.results || {};
    var fCard = el("div", "card");
    fCard.appendChild(el("h2", null, "Quando seus números foram atualizados"));
    (res.freshness_items || []).forEach(function(fi) {
      var row = el("p");
      row.appendChild(el("strong", null, fi.label + ": "));
      row.appendChild(statusBadge(fi.status, fi.badge_text));
      row.appendChild(document.createTextNode(" — " + fi.when_human));
      fCard.appendChild(row);
    });
    root.appendChild(fCard);

    var tCard = el("div", "card");
    tCard.appendChild(el("h2", null, "Acompanhamento de metas (30, 60 e 90 dias)"));
    if (res.thermometer_ready && res.thermometer_horizons && res.thermometer_horizons.length > 0) {
      tCard.appendChild(renderThermometerSvg(res.thermometer_horizons));
      var ul = el("ul");
      res.thermometer_horizons.forEach(function(h) {
        ul.appendChild(el("li", null, h.horizon_label + ": " + h.summary_text));
      });
      tCard.appendChild(ul);
    } else {
      tCard.appendChild(statusBadge("neutral", "Aguardando primeiros resultados"));
      tCard.appendChild(el("p", "muted", res.thermometer_empty_reason || "Ainda não há publicações ou coletas suficientes para desenhar o gráfico de metas. Isso é normal no início."));
    }
    tCard.appendChild(buildGuidedButton(
      "Copiar pedido para atualizar resultados",
      res.next_step_prompt || ("Atualize os resultados recentes do projeto " + p.display_name + ".")
    ));
    root.appendChild(tCard);
  }

  function renderHistory(root, p) {
    var hs = p.history_and_safety || {};
    var card = el("div", "card");
    card.appendChild(el("h2", null, "Histórico e revisões de segurança"));
    var controls = el("div", "meta-bar");

    var fgFilter = el("div", "field-group");
    var lblFilter = el("label", null, "Filtrar por tipo");
    lblFilter.setAttribute("for", "audit-filter");
    var sel = document.createElement("select");
    sel.id = "audit-filter";
    [["all", "Tudo"], ["action", "Ações"], ["consent", "Autorizações"], ["safety", "Revisões de segurança"]].forEach(function(o) {
      var opt = document.createElement("option");
      opt.value = o[0];
      opt.textContent = o[1];
      if (o[0] === state.historyFilter) opt.selected = true;
      sel.appendChild(opt);
    });
    sel.addEventListener("change", function() {
      state.historyFilter = sel.value;
      renderMain();
    });
    fgFilter.appendChild(lblFilter);
    fgFilter.appendChild(sel);

    var fgSearch = el("div", "field-group");
    var lblSearch = el("label", null, "Buscar no histórico");
    lblSearch.setAttribute("for", "audit-search");
    var search = document.createElement("input");
    search.id = "audit-search";
    search.type = "search";
    search.placeholder = "Digite para filtrar...";
    search.value = state.historySearch;
    search.addEventListener("input", function() {
      state.historySearch = search.value.toLowerCase();
      renderMain();
    });
    fgSearch.appendChild(lblSearch);
    fgSearch.appendChild(search);

    controls.appendChild(fgFilter);
    controls.appendChild(fgSearch);
    card.appendChild(controls);

    var items = (hs.items || []).filter(function(it) {
      if (state.historyFilter !== "all" && it.category !== state.historyFilter) return false;
      if (!state.historySearch) return true;
      return (it.kind_label + " " + it.trust_label + " " + it.summary_text).toLowerCase().indexOf(state.historySearch) !== -1;
    });

    if (items.length === 0) {
      card.appendChild(el("p", "muted", "Nenhum registro encontrado para este filtro."));
    } else {
      var wrap = el("div", "table-wrap");
      var tbl = el("table");
      var tbody = el("tbody");
      items.forEach(function(it) {
        var tr = el("tr");
        tr.appendChild(el("td", null, it.kind_label));
        var tdTrust = el("td");
        tdTrust.appendChild(statusBadge(it.is_untrusted ? "warn" : "neutral", it.trust_label));
        tr.appendChild(tdTrust);
        tr.appendChild(el("td", null, it.when_human));
        tr.appendChild(el("td", null, it.summary_text));
        tbody.appendChild(tr);
      });
      tbl.appendChild(tbody);
      wrap.appendChild(tbl);
      card.appendChild(wrap);
    }
    root.appendChild(card);
  }

  function renderGuide(root) {
    var c = el("div", "card");
    c.appendChild(el("h2", null, "Como usar este painel"));
    c.appendChild(el("p", null, "Este painel mostra o resumo da sua operação em tempo de leitura, sem alterar seus dados ou publicar nada sem você."));
    c.appendChild(el("p", null, "Cores e avisos: Verde significa tudo em dia; Amarelo pede sua atenção em breve; Vermelho indica algo vencido ou que precisa de ação sua; Cinza mostra que a área ainda está começando."));
    c.appendChild(el("p", null, "Como agir: toque no botão azul para copiar o pedido pronto, cole na conversa com o Muse e confirme quando ele pedir sua autorização."));
    c.appendChild(buildGuidedButton(
      "Copiar pedido de exemplo para atualizar o painel",
      "Atualize meu painel de acompanhamento e me diga o próximo passo recomendado."
    ));
    root.appendChild(c);
  }

  function renderMain() {
    var root = document.getElementById("app-root");
    clear(root);
    var catObj = CATEGORIES[0];
    for (var i = 0; i < CATEGORIES.length; i++) {
      if (CATEGORIES[i].id === state.activeTab) {
        catObj = CATEGORIES[i];
        break;
      }
    }
    root.appendChild(el("p", "purpose-line", catObj.purpose));

    if (state.activeTab === "guide") {
      renderGuide(root);
      return;
    }
    var p = currentProject();
    if (!p) {
      renderOnboarding(root);
      return;
    }
    if (state.activeTab === "today") renderToday(root, p);
    else if (state.activeTab === "posts") renderPosts(root, p);
    else if (state.activeTab === "products") renderProducts(root, p);
    else if (state.activeTab === "channels") renderChannels(root, p);
    else if (state.activeTab === "results") renderResults(root, p);
    else if (state.activeTab === "history") renderHistory(root, p);
  }

  renderHeader();
  renderTabs();
  renderMain();
})();
</script>
</body>
</html>
"""
