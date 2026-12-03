/* Palle Girate — single page app senza dipendenze esterne. */
"use strict";

// ------------------------------------------------------------------ utilità
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const euro = (cents) => (cents / 100).toLocaleString("it-IT", { style: "currency", currency: "EUR", minimumFractionDigits: cents % 100 ? 2 : 0 });
const dObj = (iso) => new Date(iso.slice(0, 10) + "T12:00:00");
const isoOf = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const addDays = (iso, n) => { const d = dObj(iso); d.setDate(d.getDate() + n); return isoOf(d); };
const longDate = (iso) => dObj(iso).toLocaleDateString("it-IT", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
const shortDate = (iso) => dObj(iso).toLocaleDateString("it-IT", { day: "2-digit", month: "2-digit", year: "numeric" });
const chipDate = (iso) => dObj(iso).toLocaleDateString("it-IT", { weekday: "short", day: "numeric", month: "short" });
const hm = (iso) => iso.slice(11, 16);
const minutesOf = (hhmm) => { const [h, m] = hhmm.split(":").map(Number); return h * 60 + m; };
const SLOT_INDEX = (hhmm) => (minutesOf(hhmm) - 540) / 15; // 09:00 = 0
const cardLabel = (n) => String(n).padStart(5, "0");
const STATUS_LABEL = { da_pagare: "Da pagare", pagata: "Pagata", no_show: "No-show / non pagata", cancellata: "Cancellata", interna: "Attività interna",
  aperta: "Da saldare", saldata: "Saldata", giustificata: "Giustificata" };
const badge = (s) => `<span class="badge ${esc(s)}">${esc(STATUS_LABEL[s] || s)}</span>`;
const img = (code, cls = "pic") => `<img class="${cls}" src="/static/img/${esc(code)}.svg" alt="" onerror="this.onerror=null;this.src='/static/img/logo.svg'">`;

const state = { config: null, sports: [], courts: [], me: null };

async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(path, {
    method, credentials: "same-origin",
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try { data = await res.json(); } catch (_) { /* risposta vuota */ }
  if (!res.ok) {
    const err = new Error((data && data.message) || `Errore ${res.status}`);
    err.status = res.status; err.code = data && data.code;
    throw err;
  }
  return data;
}

function toast(msg, kind = "") {
  const t = document.createElement("div");
  t.className = `toast ${kind}`;
  t.textContent = msg;
  $("#toasts").appendChild(t);
  setTimeout(() => t.remove(), kind === "err" ? 6500 : 4000);
}

/** Finestra modale. actions: [{label, cls, value, onClick(el) → false per lasciarla aperta}] */
function modal({ title, html, kind = "", actions = [{ label: "Chiudi", value: null }], onOpen }) {
  return new Promise((resolve) => {
    const bd = document.createElement("div");
    bd.className = "backdrop";
    bd.innerHTML = `<div class="modal ${kind}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <h2>${title}</h2><div class="mbody">${html}</div><div class="foot"></div></div>`;
    const close = (v) => { bd.remove(); document.removeEventListener("keydown", onKey); resolve(v); };
    const onKey = (e) => { if (e.key === "Escape") close(null); };
    document.addEventListener("keydown", onKey);
    actions.forEach((a) => {
      const b = document.createElement("button");
      b.className = `btn ${a.cls || "light"}`;
      b.textContent = a.label;
      b.type = "button";
      b.onclick = async () => {
        if (a.onClick) {
          b.disabled = true;
          try { const r = await a.onClick(bd); if (r === false) { b.disabled = false; return; } close(r === undefined ? a.value : r); }
          catch (e) { b.disabled = false; const m = $(".merr", bd); if (m) { m.textContent = e.message; m.hidden = false; } else toast(e.message, "err"); }
        } else close(a.value);
      };
      $(".foot", bd).appendChild(b);
    });
    document.body.appendChild(bd);
    if (onOpen) onOpen(bd);
    const first = $("input, select", bd) || $(".foot .btn:last-child", bd);
    if (first) first.focus();
  });
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); toast("Link copiato negli appunti", "ok"); }
  catch (_) { window.prompt("Copia il link:", text); }
}

// ------------------------------------------------------------------ sessione e avvisi
async function loadMe() {
  try { state.me = (await api("/api/session")).user; } catch (_) { state.me = null; }
}

function loginModal(afterLogin, presetEmail = "") {
  return modal({
    title: "Accedi per prenotare",
    html: `<p class="muted">La bacheca è pubblica: l'accesso serve solo per prenotare. Le credenziali le crei dal link che ti ha dato l'amministratore quando hai fatto la tessera.</p>
      <form class="grid" onsubmit="return false">
        <label class="full">Email o numero di tessera<input name="identifier" type="text" autocomplete="username" value="${esc(presetEmail)}" required></label>
        <label class="full">Password<input name="password" type="password" autocomplete="current-password" required></label>
      </form><p class="notice error merr" hidden></p>`,
    actions: [
      { label: "Annulla", value: null },
      { label: "Accedi", cls: "accent", onClick: async (bd) => {
          const f = $("form", bd);
          await api("/api/auth/login", { method: "POST", body: { identifier: f.identifier.value, password: f.password.value } });
          await loadMe();
          renderChrome();
          toast(`Ciao ${state.me.first_name}!`, "ok");
          return true;
        } },
    ],
    onOpen: (bd) => $("form", bd).addEventListener("keydown", (e) => { if (e.key === "Enter") $(".foot .accent", bd).click(); }),
  }).then(async (ok) => {
    if (ok) { await showNotices(); if (afterLogin) afterLogin(); else route(); }
    return ok;
  });
}

async function logout() {
  await api("/api/auth/logout", { method: "POST" });
  state.me = null;
  sessionStorage.clear();
  renderChrome();
  location.hash = "#/";
  route();
}

/** Avvisi modali al login: penalità a ogni accesso, scadenza tessera con frequenza decisa dal server. */
async function showNotices() {
  if (!state.me || state.me.role !== "socio") return;
  let list = [];
  try { list = await api("/api/me/notices"); } catch (_) { return; }
  for (const n of list.filter((x) => x.modal)) {
    const seenKey = `seen:${state.me.id}:${n.key}`;
    if (n.key !== "tessera_in_scadenza" && sessionStorage.getItem(seenKey)) continue;
    const icon = n.key === "cartellino_rosso" ? '<span class="cardicon red"></span>' : n.key === "ammonizione" ? '<span class="cardicon yellow"></span>' : "⚠️";
    await modal({ title: `${icon} ${esc(n.title)}`, kind: n.severity, html: `<p>${esc(n.message)}</p>`, actions: [{ label: "Ho capito", cls: "accent", value: true }] });
    sessionStorage.setItem(seenKey, "1");
    if (n.key === "tessera_in_scadenza") api("/api/me/notices/tessera_in_scadenza/ack", { method: "POST" }).catch(() => {});
  }
}

// ------------------------------------------------------------------ chrome
function renderChrome() {
  const me = state.me;
  const links = [["#/", "Sport e tariffe"], ["#/bacheca", "Bacheca"], ["#/prenota", "Prenota"]];
  if (me && me.role === "socio") links.push(["#/area", "Area socio"]);
  if (me && me.role === "admin") links.push(["#/admin", "Amministrazione"]);
  const cur = location.hash.split("?")[0] || "#/";
  $("#nav").innerHTML = links.map(([href, label]) => {
    const active = href === "#/" ? cur === "#/" || cur === "" : cur.startsWith(href);
    return `<a href="${href}" class="${active ? "active" : ""}">${label}</a>`;
  }).join("");
  if (me) {
    const tag = me.role === "admin" ? "Amministratore" : me.card ? `Tessera ${me.card.card_label}` : "Socio";
    const card = me.standing && me.standing.level === "cartellino_rosso" ? '<span class="cardicon red" title="Cartellino rosso"></span> '
      : me.standing && me.standing.open > 0 ? '<span class="cardicon yellow" title="Ammonizione"></span> ' : "";
    $("#userbox").innerHTML = `<span class="chip-user">${card}${esc(me.first_name)} ${esc(me.last_name)} · ${esc(tag)}</span>
      <button class="btn ghost small" id="logout">Esci</button>`;
    $("#logout").onclick = logout;
  } else {
    $("#userbox").innerHTML = `<button class="btn accent" id="login">Accedi per prenotare</button>
      <button class="btn ghost small" id="login2" title="Accesso per soci e amministratori">Area Socio &amp; Admin</button>`;
    $("#login").onclick = () => loginModal();
    $("#login2").onclick = () => loginModal();
  }
}

// ------------------------------------------------------------------ router
function parseHash() {
  const raw = location.hash.replace(/^#/, "") || "/";
  const [path, qs] = raw.split("?");
  return { parts: path.split("/").filter(Boolean), q: new URLSearchParams(qs || "") };
}

async function route() {
  const { parts, q } = parseHash();
  renderChrome();
  try { state.config = await api("/api/config"); } catch (_) { /* resta il precedente */ }
  const app = $("#app");
  const view = parts[0] || "";
  try {
    if (view === "") await viewHome(app);
    else if (view === "bacheca") await viewBoard(app, parts[1] || "", q.get("date") || state.config.today);
    else if (view === "prenota") await viewBook(app, q);
    else if (view === "area") await viewArea(app);
    else if (view === "admin") await viewAdmin(app, parts[1] || "giornata", q);
    else if (view === "attiva") await viewActivate(app, parts[1] || "");
    else if (view === "regolamento") viewRules(app);
    else app.innerHTML = `<div class="card empty">Pagina non trovata. <a href="#/">Torna alla home</a></div>`;
  } catch (e) {
    app.innerHTML = `<div class="notice error"><div><b>Errore</b>${esc(e.message)}</div></div>`;
  }
  app.focus({ preventScroll: true });
}

// ------------------------------------------------------------------ componenti
function sportCard(s) {
  return `<article class="sport">
    ${img(s.code)}
    <div class="body">
      <div class="title"><h3>${esc(s.name)}</h3><span class="price">${euro(s.price_cents)} <small>${s.duration_min === 60 ? "all'ora" : "a partita"}</small></span></div>
      <ul class="specs">
        <li><span>Durata prenotazione</span><span>${s.duration_min} minuti</span></li>
        <li><span>Inizi possibili</span><span>ogni 15 min dalle 09:00</span></li>
        <li><span>Ultimo inizio</span><span>${esc(s.last_start)} (fine 23:00)</span></li>
        <li><span>Campi</span><span>${s.courts.length === 1 ? "1 campo" : `${s.courts.length} campi indipendenti`}</span></li>
      </ul>
      <div class="actions">
        <a class="btn light" href="#/bacheca/${esc(s.courts[0].slug)}">Bacheca</a>
        <a class="btn accent" href="#/prenota?sport=${esc(s.code)}">Prenota</a>
      </div>
    </div></article>`;
}

function timelineHTML(board) {
  const cfg = state.config;
  const rows = board.courts;
  let html = `<div class="tl-grid" style="grid-template-rows: auto repeat(${rows.length}, auto)">`;
  for (let h = 9; h < 23; h++) {
    const col = 2 + (h - 9) * 4;
    html += `<div class="tl-hour" style="grid-column:${col} / span 4">${String(h).padStart(2, "0")}:00</div>`;
  }
  rows.forEach((c, i) => {
    const r = i + 2;
    html += `<div class="tl-court" style="grid-row:${r}"><span class="dot ${esc(c.sport)}"></span><a href="#/bacheca/${esc(c.slug)}?date=${esc(board.date)}">${esc(c.name)}</a></div>`;
    html += `<div class="tl-bg" style="grid-row:${r}; grid-column: 2 / 58"></div>`;
    c.busy.forEach((b) => {
      const s = 2 + SLOT_INDEX(b.start), e = 2 + SLOT_INDEX(b.end);
      const title = `${b.label} ${b.start}–${b.end}`;
      html += `<div class="tl-block ${esc(b.kind)}" style="grid-row:${r}; grid-column:${s} / ${e}" title="${esc(title)}">
        <span>${esc(b.label)}</span><small>${esc(b.start)}–${esc(b.end)}</small></div>`;
    });
  });
  if (cfg && board.date === cfg.today) {
    const nowM = minutesOf(cfg.now.slice(11, 16));
    if (nowM >= 540 && nowM <= 1380) {
      const col = 2 + Math.floor((nowM - 540) / 15);
      html += `<div class="tl-now" style="grid-row: 2 / ${rows.length + 2}; grid-column:${col}; margin-left:${((nowM - 540) % 15) / 15 * 100}%" title="Adesso"></div>`;
    }
  }
  return html + `</div>`;
}

const LEGEND = `<div class="legend">
  <span><i style="background:var(--ok-bg);border:1px solid var(--ok)"></i>Libero</span>
  <span><i style="background:var(--busy)"></i>Prenotato</span>
  <span><i style="background:var(--internal)"></i>Attività interna (squadre, tornei)</span>
</div>`;

const SLOT_TEXT = { libero: (s) => `→ ${s.end}`, occupato: () => "occupato", sovrapposto: () => "sovrapposto",
  passato: () => "passato", oltre_finestra: () => "oltre 14 gg", bloccato: () => "tessera non valida" };

/** Griglia degli orari di inizio validi: gli orari non validi non esistono proprio come scelta. */
function slotsHTML(data, cardExpiresOn) {
  const blockedDay = cardExpiresOn && data.date >= cardExpiresOn;
  const groups = new Map(); // Map: mantiene l'ordine 09, 10, 11...
  data.slots.forEach((s) => { const k = s.start.slice(0, 2); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(s); });
  let html = `<div class="slot-grid">`;
  [...groups.entries()].forEach(([hour, list]) => {
    html += `<div class="hour-group"><div class="slot-hour">${hour}</div>`;
    list.forEach((s) => {
      const st = blockedDay && s.state === "libero" ? "bloccato" : s.state;
      const title = st === "sovrapposto" ? `Iniziando alle ${s.start} finiresti alle ${s.end}, ma il campo è già prenotato in quell'intervallo` : "";
      html += `<button type="button" class="slot ${st}" data-start="${s.start}" data-end="${s.end}" ${st === "libero" ? "" : "disabled"} title="${esc(title)}">
        <b>${s.start}</b><small>${SLOT_TEXT[st](s)}</small></button>`;
    });
    html += `</div>`;
  });
  return html + `</div>`;
}

/** Motivo per cui il socio non può prenotare in questo momento (o null). */
function bookingBlocker() {
  const me = state.me;
  if (!me || me.role !== "socio") return null;
  if (!me.card || me.card.expired) return "La tua tessera è scaduta: passa al banchetto per farne una nuova.";
  if (!me.standing.can_book) return "Cartellino rosso: le nuove prenotazioni sono sospese finché non regolarizzi i pagamenti con l'amministratore.";
  if (me.active_bookings >= me.max_active_bookings) return `Hai già ${me.active_bookings} prenotazioni future attive (massimo ${me.max_active_bookings}).`;
  return null;
}

async function confirmBooking({ court, sport, date, start, end }) {
  if (!state.me) {
    const ok = await loginModal(() => {});
    if (!ok) return false;
  }
  if (state.me.role === "admin") {
    location.hash = `#/admin/giornata?date=${date}&court=${court.id}&start=${start}`;
    return false;
  }
  const blocker = bookingBlocker();
  if (blocker) { await modal({ title: "Prenotazione non disponibile", kind: "warning", html: `<p>${esc(blocker)}</p>` }); return false; }
  const res = await modal({
    title: "Confermi la prenotazione?",
    html: `<dl class="summary">
        <dt>Campo</dt><dd>${esc(court.name)}</dd>
        <dt>Data</dt><dd>${esc(longDate(date))}</dd>
        <dt>Orario</dt><dd>${esc(start)} – ${esc(end)} (${sport.duration_min} minuti)</dd>
        <dt>Da pagare al campo</dt><dd>${euro(sport.price_cents)}</dd>
      </dl>
      <p class="muted">La prenotazione è gratuita sulla piattaforma ma ti impegna a pagare l'importo intero al campo.
      Se non ti presenti scatta una penalità. Per disdire devi telefonare all'amministrazione.</p>
      <p class="notice error merr" hidden></p>`,
    actions: [
      { label: "Annulla", value: null },
      { label: "Conferma prenotazione", cls: "accent", onClick: async () => {
          try { return await api("/api/bookings", { method: "POST", body: { court_id: court.id, date, start } }); }
          catch (e) { return { error: e }; }
        } },
    ],
  });
  if (res && res.error) {
    const taken = res.error.code === "SLOT_OCCUPATO";
    await modal({ title: taken ? "Slot appena preso" : "Prenotazione non riuscita", kind: "error", html: `<p>${esc(res.error.message)}</p>` });
    return "reload";
  }
  if (res && res.id) {
    toast(`Prenotato: ${court.name}, ${chipDate(date)} ${start}–${end}`, "ok");
    await loadMe(); renderChrome();
    return true;
  }
  return false;
}

/** Collega i click sugli slot liberi; in caso di errore di concorrenza ricarica gli slot. */
function wireSlots(root, ctx, reload) {
  $$(".slot.libero", root).forEach((b) => {
    b.onclick = async () => {
      $$(".slot.selected", root).forEach((x) => x.classList.remove("selected"));
      b.classList.add("selected");
      try {
        const ok = await confirmBooking({ ...ctx, start: b.dataset.start, end: b.dataset.end });
        if (ok) reload(); // true = prenotato, "reload" = errore (es. slot preso da un altro nel frattempo)
        else b.classList.remove("selected");
      } catch (e) {
        await modal({ title: "Prenotazione non riuscita", kind: "error", html: `<p>${esc(e.message)}</p>` });
        reload();
      }
    };
  });
}

function dateNav(date, onChange, { min, max } = {}) {
  const wrap = document.createElement("div");
  wrap.className = "datenav";
  wrap.innerHTML = `<button class="btn light small" data-d="-1" ${min && date <= min ? "disabled" : ""} aria-label="Giorno precedente">◀</button>
    <span class="label">${esc(longDate(date))}</span>
    <button class="btn light small" data-d="1" ${max && date >= max ? "disabled" : ""} aria-label="Giorno successivo">▶</button>
    <input type="date" value="${esc(date)}" ${min ? `min="${min}"` : ""} ${max ? `max="${max}"` : ""} aria-label="Scegli la data">`;
  $$("button", wrap).forEach((b) => (b.onclick = () => onChange(addDays(date, Number(b.dataset.d)))));
  $("input", wrap).onchange = (e) => e.target.value && onChange(e.target.value);
  return wrap;
}

// ------------------------------------------------------------------ viste pubbliche
async function viewHome(app) {
  const board = await api(`/api/board?date=${state.config.today}`);
  const cfg = state.config;
  app.innerHTML = `
    <section class="hero">
      <div>
        <h1>Scegli lo sport,<br>prenota il campo.</h1>
        <p class="lead">Un'unica bacheca per banchetto, bar convenzionato e web: quello che vedi qui è lo stato reale dei campi, aggiornato in tempo reale. Consultarla è libero; per prenotare serve la tessera di socio.</p>
        <div class="row" style="margin-top:1rem">
          <a class="btn accent" href="#/prenota">Prenota un campo</a>
          <a class="btn ghost" href="#/bacheca">Guarda la bacheca</a>
        </div>
      </div>
      <div class="facts">
        <div class="fact"><b>09:00–23:00</b><span>apertura tutti i giorni, chiusura tassativa alle 23</span></div>
        <div class="fact"><b>ogni 15'</b><span>inizi alle :00, :15, :30, :45</span></div>
        <div class="fact"><b>${cfg.booking_window_days} giorni</b><span>prenotabili in anticipo</span></div>
        <div class="fact"><b>max ${cfg.max_active_bookings}</b><span>prenotazioni future attive per socio</span></div>
      </div>
    </section>
    <section class="section">
      <h2>Gli sport di Palle Girate</h2>
      <p class="muted">5 campi su 4 sport. Prenotazione gratuita sulla piattaforma, si paga l'importo intero di persona al campo. Tessera socio: ${euro(cfg.membership_fee_cents)} l'anno, al banchetto.</p>
      <div class="sports">${state.sports.map(sportCard).join("")}</div>
    </section>
    <section class="section">
      <div class="row"><h2>Bacheca di oggi</h2><span class="spacer"></span>${LEGEND}<a class="btn light small" href="#/bacheca">Apri la bacheca completa</a></div>
      <p class="muted">${esc(longDate(board.date))}</p>
      <div class="timeline">${timelineHTML(board)}</div>
    </section>`;
}

async function viewBoard(app, slug, date) {
  const cfg = state.config;
  const go = (s, d) => { location.hash = `#/bacheca${s ? "/" + s : ""}?date=${d}`; };
  app.innerHTML = `<h1>Bacheca dei campi</h1>
    <p class="lead">Consultabile da tutti, senza login. Seleziona "Tutti i campi" per la panoramica o un singolo campo per vedere gli orari di inizio disponibili.</p>
    <div class="toolbar card" id="tb">
      <label>Bacheca
        <select id="courtSel">
          <option value="">Tutti i campi (bacheca generale)</option>
          ${state.courts.map((c) => `<option value="${esc(c.slug)}" ${c.slug === slug ? "selected" : ""}>${esc(c.name)}</option>`).join("")}
        </select>
      </label>
      <span class="spacer"></span>
    </div>
    <div id="boardBody"></div>`;
  $("#tb").appendChild(dateNav(date, (d) => go(slug, d), { min: cfg.today, max: cfg.window_last_day }));
  $("#courtSel").onchange = (e) => go(e.target.value, date);
  const body = $("#boardBody");

  if (!slug) {
    const board = await api(`/api/board?date=${date}`);
    body.innerHTML = `<div class="row" style="margin-bottom:.6rem">${LEGEND}</div><div class="timeline">${timelineHTML(board)}</div>
      <p class="muted">Clicca sul nome di un campo per vedere i singoli orari prenotabili.</p>`;
    return;
  }
  const load = async () => {
    const data = await api(`/api/courts/${encodeURIComponent(slug)}/slots?date=${date}`);
    const sport = state.sports.find((s) => s.code === data.sport.code);
    const court = state.courts.find((c) => c.slug === slug);
    const blocker = bookingBlocker();
    const cardExp = state.me && state.me.card ? state.me.card.expires_on : null;
    const free = data.slots.filter((s) => s.state === "libero").length;
    body.innerHTML = `<div class="card">
        <div class="court-head">${img(sport.code, "")}<div>
          <h2>${esc(court.name)}</h2>
          <p class="muted" style="margin:0">${esc(sport.name)} · ${sport.duration_min} minuti a prenotazione · ultimo inizio ${esc(sport.last_start)} · ${euro(sport.price_cents)}</p>
          <p style="margin:.3rem 0 0"><b>${free}</b> orari di inizio liberi su ${data.slots.length}</p>
        </div></div>
        ${blocker ? `<div class="notice warning"><div><b>Non puoi prenotare in questo momento</b>${esc(blocker)}</div></div>` : ""}
        ${cardExp && date >= cardExp ? `<div class="notice warning"><div><b>Tessera non valida in questa data</b>La tua tessera scade il ${shortDate(cardExp)}: rinnovala al banchetto per prenotare oltre.</div></div>` : ""}
        ${!state.me ? `<div class="notice info"><div><b>Vuoi prenotare?</b>Clicca su un orario libero: ti chiederemo di accedere.</div></div>` : ""}
        <div class="legend" style="margin-bottom:.8rem">
          <span><i style="background:var(--ok-bg);border:1px solid var(--ok)"></i>Libero (clicca per prenotare)</span>
          <span><i style="background:var(--busy-bg)"></i>Occupato</span>
          <span><i style="background:repeating-linear-gradient(-45deg,#f3eee2 0 3px,#e9e2d0 3px 6px)"></i>Inizio libero ma ${sport.duration_min}' si sovrappongono</span>
          <span><i style="background:#eeebe4"></i>Non prenotabile</span>
        </div>
        ${slotsHTML(data, cardExp)}
      </div>`;
    wireSlots(body, { court, sport, date }, load);
  };
  await load();
}

async function viewBook(app, q) {
  const cfg = state.config;
  const w = { sport: q.get("sport") || "", court: null, date: q.get("date") || "" };
  const me = state.me;
  const cardExp = me && me.card ? me.card.expires_on : null;

  const render = async () => {
    const sport = state.sports.find((s) => s.code === w.sport);
    if (sport && !w.court && sport.courts.length === 1) w.court = sport.courts[0];
    const days = [];
    for (let i = 0; i <= cfg.booking_window_days; i++) days.push(addDays(cfg.today, i));
    const blocker = bookingBlocker();
    app.innerHTML = `<h1>Prenota un campo</h1>
      <p class="lead">Scegli prima lo sport: la durata è fissa (calcio 90 minuti, gli altri 60) e ti mostriamo solo gli orari di inizio validi.</p>
      ${!me ? `<div class="notice info"><div><b>Puoi esplorare liberamente.</b>L'accesso ti verrà chiesto solo al momento di confermare.</div></div>` : ""}
      ${me && me.role === "admin" ? `<div class="notice info"><div><b>Sei un amministratore.</b>Per prenotare per conto di un socio o bloccare un campo usa <a href="#/admin/giornata">Amministrazione → Giornata</a>.</div></div>` : ""}
      ${blocker ? `<div class="notice warning"><div><b>Non puoi prenotare in questo momento</b>${esc(blocker)}</div></div>` : ""}
      <div class="steps">
        <div class="step"><h3><span class="n">1</span>Sport</h3>
          <div class="pick sportpick">${state.sports.map((s) => `<button type="button" data-sport="${s.code}" class="${s.code === w.sport ? "on" : ""}">
            ${img(s.code, "")}<span><b>${esc(s.name)}</b><small>${s.duration_min}' · ${euro(s.price_cents)} · fino alle ${esc(s.last_start)}</small></span></button>`).join("")}</div>
        </div>
        ${sport ? `<div class="step"><h3><span class="n">2</span>Campo</h3>
          <div class="pick">${sport.courts.map((c) => `<button type="button" data-court="${c.id}" class="${w.court && w.court.id === c.id ? "on" : ""}">${esc(c.name)}</button>`).join("")}</div></div>` : ""}
        ${sport && w.court ? `<div class="step"><h3><span class="n">3</span>Giorno <small class="muted" style="font-weight:400">(fino a ${cfg.booking_window_days} giorni in avanti)</small></h3>
          <div class="pick">${days.map((d) => {
            const blocked = cardExp && d >= cardExp;
            return `<button type="button" data-date="${d}" class="${d === w.date ? "on" : ""}" ${blocked ? "disabled" : ""}>
              <b>${esc(chipDate(d))}</b><small>${d === cfg.today ? "oggi" : blocked ? "tessera scaduta" : "&nbsp;"}</small></button>`;
          }).join("")}</div></div>` : ""}
        ${sport && w.court && w.date ? `<div class="step"><h3><span class="n">4</span>Orario di inizio</h3><div id="slots"><p class="muted">Caricamento orari…</p></div></div>` : ""}
      </div>`;
    $$("[data-sport]", app).forEach((b) => (b.onclick = () => { w.sport = b.dataset.sport; w.court = null; render(); }));
    $$("[data-court]", app).forEach((b) => (b.onclick = () => { w.court = sport.courts.find((c) => c.id === Number(b.dataset.court)); render(); }));
    $$("[data-date]", app).forEach((b) => (b.onclick = () => { w.date = b.dataset.date; render(); }));
    if (sport && w.court && w.date) {
      const box = $("#slots");
      const load = async () => {
        const data = await api(`/api/courts/${w.court.slug}/slots?date=${w.date}`);
        box.innerHTML = `<p class="muted">${esc(w.court.name)} · ${esc(longDate(w.date))} · clicca un orario libero per confermare</p>${slotsHTML(data, cardExp)}`;
        wireSlots(box, { court: w.court, sport, date: w.date }, async () => { await loadMe(); render(); });
      };
      await load();
      box.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  };
  await render();
}

// ------------------------------------------------------------------ area socio
async function viewArea(app) {
  if (!state.me) { app.innerHTML = `<div class="card empty">Accedi per vedere la tua area. <button class="btn accent" id="lg">Accedi</button></div>`; $("#lg").onclick = () => loginModal(); return; }
  if (state.me.role !== "socio") { location.hash = "#/admin"; return; }
  await loadMe();
  const me = state.me;
  const [notices, list] = await Promise.all([api("/api/me/notices"), api("/api/me/bookings")]);
  const now = state.config.now;
  const future = list.filter((b) => b.starts_at > now && ["da_pagare", "pagata"].includes(b.status)).reverse();
  const past = list.filter((b) => !future.includes(b));
  const st = me.standing;
  const disc = st.level === "cartellino_rosso" ? `<span class="cardicon red"></span> Cartellino rosso`
    : st.level === "ammonizione" ? `<span class="cardicon yellow"></span> Ammonizione${st.open ? "" : " (saldata)"}` : "Nessuna penalità";
  const row = (b) => `<tr><td>${esc(b.court_name)}</td><td class="num">${esc(chipDate(b.starts_at))}</td>
      <td class="num">${hm(b.starts_at)}–${hm(b.ends_at)}</td><td class="num">${euro(b.price_cents)}</td><td>${badge(b.status)}</td></tr>`;
  app.innerHTML = `<h1>Ciao ${esc(me.first_name)}</h1>
    ${notices.map((n) => `<div class="notice ${esc(n.severity)}"><div><b>${esc(n.title)}</b>${esc(n.message)}</div></div>`).join("")}
    <div class="grid2">
      <div>
        <div class="membercard">
          <img src="/static/img/logo.svg" alt="">
          <div class="lbl">Tessera socio Palle Girate</div>
          <div class="no">${me.card ? esc(me.card.card_label) : "—"}</div>
          <div>${esc(me.first_name)} ${esc(me.last_name)}</div>
          <div class="lbl" style="margin-top:.6rem">${me.card ? (me.card.expired ? `Scaduta il ${shortDate(me.card.expires_on)}` : `Valida fino al ${shortDate(me.card.last_valid_day)}`) : "Nessuna tessera"}</div>
        </div>
        <div class="kpis">
          <div class="kpi"><b>${me.active_bookings}/${me.max_active_bookings}</b><span>prenotazioni future attive</span></div>
          <div class="kpi"><b style="font-size:1.05rem;padding:.35rem 0">${disc}</b><span>stato disciplinare</span></div>
          <div class="kpi"><b>${me.card && !me.card.expired ? me.card.days_left : 0}</b><span>giorni alla scadenza tessera</span></div>
        </div>
      </div>
      <div class="card">
        <div class="row"><h2>Prossime prenotazioni</h2><span class="spacer"></span><a class="btn accent small" href="#/prenota">Nuova prenotazione</a></div>
        ${future.length ? `<table class="list"><thead><tr><th>Campo</th><th>Giorno</th><th>Orario</th><th>Importo</th><th>Stato</th></tr></thead><tbody>${future.map(row).join("")}</tbody></table>`
          : `<p class="empty">Nessuna prenotazione futura.</p>`}
        <p class="muted" style="font-size:.85rem">Per disdire una prenotazione telefona all'amministrazione: non è possibile cancellare dal sito.</p>
      </div>
    </div>
    <section class="section card"><h2>Storico</h2>
      ${past.length ? `<table class="list"><thead><tr><th>Campo</th><th>Giorno</th><th>Orario</th><th>Importo</th><th>Stato</th></tr></thead><tbody>${past.map(row).join("")}</tbody></table>` : `<p class="empty">Nessuna prenotazione passata.</p>`}
    </section>`;
}

// ------------------------------------------------------------------ attivazione account
async function viewActivate(app, token) {
  let info;
  try { info = await api(`/api/activation/${encodeURIComponent(token)}`); }
  catch (e) { app.innerHTML = `<div class="card" style="max-width:40rem;margin:auto"><h1>Link non utilizzabile</h1><div class="notice error"><div>${esc(e.message)}</div></div></div>`; return; }
  const reset = info.purpose === "reset";
  app.innerHTML = `<div class="card" style="max-width:40rem;margin:auto">
    <h1>${reset ? "Reimposta la password" : `Benvenuto in Palle Girate, ${esc(info.first_name)}!`}</h1>
    <p class="muted">${reset ? "Scegli una nuova password." : "Scegli la password del tuo account."} Il link funziona una sola volta. Accederai con la tua email <b>${esc(info.email)}</b> (o con il numero di tessera).</p>
    <form class="grid" id="actForm">
      <label class="full">Password (almeno 8 caratteri)<input name="p1" type="password" autocomplete="new-password" minlength="8" required></label>
      <label class="full">Ripeti la password<input name="p2" type="password" autocomplete="new-password" minlength="8" required></label>
      <div class="full"><button class="btn accent">Imposta password</button></div>
    </form>
    <p class="notice error" id="actErr" hidden></p></div>`;
  $("#actForm").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target;
    const err = $("#actErr");
    if (f.p1.value !== f.p2.value) { err.textContent = "Le due password non coincidono."; err.hidden = false; return; }
    try {
      await api(`/api/activation/${encodeURIComponent(token)}`, { method: "POST", body: { password: f.p1.value, password_confirm: f.p2.value } });
      app.innerHTML = `<div class="card" style="max-width:40rem;margin:auto"><h1>Fatto!</h1><p>La password è impostata. Ora puoi accedere e prenotare.</p>
        <button class="btn accent" id="go">Accedi</button></div>`;
      $("#go").onclick = () => loginModal(() => { location.hash = "#/area"; }, info.email);
    } catch (ex) { err.textContent = ex.message; err.hidden = false; }
  };
}

// ------------------------------------------------------------------ amministrazione
async function viewAdmin(app, tab, q) {
  if (!state.me || state.me.role !== "admin") {
    app.innerHTML = `<div class="card empty">Area riservata agli amministratori. ${state.me ? "" : '<button class="btn accent" id="lg">Accedi</button>'}</div>`;
    const lg = $("#lg"); if (lg) lg.onclick = () => loginModal();
    return;
  }
  const open = await api("/api/admin/penalties?status=aperta");
  const tabs = [["giornata", "Giornata e prenotazioni"], ["soci", "Soci e tessere"], ["penalita", `Penalità${open.length ? `<span class="count">${open.length}</span>` : ""}`]];
  app.innerHTML = `<h1>Amministrazione</h1>
    <div class="tabs">${tabs.map(([k, l]) => `<button data-tab="${k}" class="${k === tab ? "on" : ""}">${l}</button>`).join("")}</div>
    <div id="tabBody"></div>`;
  $$("[data-tab]", app).forEach((b) => (b.onclick = () => { location.hash = `#/admin/${b.dataset.tab}`; }));
  const body = $("#tabBody");
  if (tab === "soci") return adminMembers(body);
  if (tab === "penalita") return adminPenalties(body, q.get("all") === "1");
  return adminDay(body, q);
}

async function adminDay(body, q) {
  const date = q.get("date") || state.config.today;
  const [board, list, members] = await Promise.all([
    api(`/api/board?date=${date}`), api(`/api/admin/bookings?date=${date}`), api("/api/admin/members"),
  ]);
  const presetCourt = Number(q.get("court")) || state.courts[0].id;
  const presetStart = q.get("start") || "";
  const times = []; for (let m = 540; m <= 1380; m += 15) times.push(`${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`);
  body.innerHTML = `
    <div class="toolbar card" id="dtb"><b>Giornata</b><span class="spacer"></span></div>
    <div class="timeline" style="margin-bottom:1.2rem">${timelineHTML(board)}</div>
    <div class="stack" style="grid-template-columns:minmax(0,1.7fr) minmax(0,1fr);align-items:start">
      <div class="card">
        <h2>Prenotazioni del giorno</h2>
        ${list.length ? `<table class="list"><thead><tr><th>Campo</th><th>Orario</th><th>Socio / attività</th><th>Importo</th><th>Stato</th><th></th></tr></thead><tbody>
          ${list.map((b) => `<tr data-id="${b.id}">
            <td>${esc(b.court_name)}</td><td class="num nowrap">${hm(b.starts_at)}–${hm(b.ends_at)}</td>
            <td>${b.member ? `${esc(b.member)} <span class="muted num">#${cardLabel(b.card_number)}</span>` : `<i>${esc(b.label)}</i>`}</td>
            <td class="num">${b.kind === "socio" ? euro(b.price_cents) : "—"}</td>
            <td>${badge(b.status)}${b.penalty_status ? ` ${badge(b.penalty_status)}` : ""}</td>
            <td class="actions">${adminBookingActions(b)}</td></tr>`).join("")}
          </tbody></table>` : `<p class="empty">Nessuna prenotazione in questa giornata.</p>`}
      </div>
      <div class="card">
        <h2>Nuova prenotazione</h2>
        <p class="muted">Per un socio arrivato al banchetto, al bar o al telefono (valgono le sue regole: tessera, 3 attive, cartellino), oppure un blocco per attività interne (durata libera).</p>
        <form class="grid" id="nb">
          <label>Tipo<select name="type"><option value="socio">Per conto di un socio</option><option value="interna">Blocco attività interna</option></select></label>
          <label>Campo<select name="court">${state.courts.map((c) => `<option value="${c.id}" ${c.id === presetCourt ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>
          <label class="full" data-for="socio">Socio<select name="user">${members.map((m) => `<option value="${m.id}">${esc(m.last_name)} ${esc(m.first_name)}${m.card ? ` — #${m.card.card_label}` : ""}${m.standing.level === "cartellino_rosso" ? " — CARTELLINO ROSSO" : ""}</option>`).join("")}</select></label>
          <label class="full" data-for="interna" hidden>Motivo<input name="label" type="text" placeholder="es. Allenamento Pulcini"></label>
          <label>Data<input name="date" type="date" value="${esc(date)}" min="${esc(state.config.today)}"></label>
          <label data-for="socio">Inizio<select name="start"></select></label>
          <label data-for="interna" hidden>Inizio<select name="istart">${times.slice(0, -1).map((t) => `<option ${t === "14:00" ? "selected" : ""}>${t}</option>`).join("")}</select></label>
          <label data-for="interna" hidden>Fine<select name="iend">${times.slice(1).map((t) => `<option ${t === "18:00" ? "selected" : ""}>${t}</option>`).join("")}</select></label>
          <div class="full"><button class="btn accent">Registra</button></div>
        </form>
      </div>
    </div>`;
  $("#dtb").appendChild(dateNav(date, (d) => { location.hash = `#/admin/giornata?date=${d}`; }));
  const f = $("#nb");
  const syncType = () => $$("[data-for]", f).forEach((el) => (el.hidden = el.dataset.for !== f.type.value));
  const loadStarts = async () => {
    const court = state.courts.find((c) => c.id === Number(f.court.value));
    if (!f.date.value) return;
    const data = await api(`/api/courts/${court.slug}/slots?date=${f.date.value}`);
    const free = data.slots.filter((s) => s.state === "libero");
    f.start.innerHTML = free.length ? free.map((s) => `<option value="${s.start}" ${s.start === presetStart ? "selected" : ""}>${s.start} – ${s.end}</option>`).join("")
      : `<option value="">Nessun orario libero</option>`;
  };
  f.type.onchange = syncType;
  f.court.onchange = loadStarts;
  f.date.onchange = loadStarts;
  syncType(); await loadStarts();
  f.onsubmit = async (e) => {
    e.preventDefault();
    const payload = f.type.value === "socio"
      ? { type: "socio", user_id: Number(f.user.value), court_id: Number(f.court.value), date: f.date.value, start: f.start.value }
      : { type: "interna", court_id: Number(f.court.value), date: f.date.value, start: f.istart.value, end: f.iend.value, label: f.label.value };
    try {
      await api("/api/admin/bookings", { method: "POST", body: payload });
      toast("Prenotazione registrata", "ok");
      location.hash = `#/admin/giornata?date=${f.date.value}`;
      route();
    } catch (ex) { modal({ title: "Non registrata", kind: "error", html: `<p>${esc(ex.message)}</p>` }); }
  };
  $$("[data-act]", body).forEach((b) => (b.onclick = async () => {
    const id = b.closest("tr").dataset.id;
    const act = b.dataset.act;
    const labels = { pagata: "Segnare come PAGATA (importo intero)?", no_show: "Segnare NO-SHOW / mancato pagamento? Verrà generata una penalità.",
      cancellata: "Cancellare la prenotazione (es. su richiesta telefonica)? Nessuna penalità.", da_pagare: "Riportare a 'da pagare' (correzione)?" };
    const ok = await modal({ title: "Conferma", html: `<p>${labels[act]}</p><label class="muted" style="display:flex;flex-direction:column;gap:.3rem">Nota (facoltativa)<input id="note" type="text"></label>`,
      actions: [{ label: "Annulla", value: null }, { label: "Conferma", cls: act === "cancellata" || act === "no_show" ? "danger" : "accent", onClick: (bd) => ({ note: $("#note", bd).value }) }] });
    if (!ok) return;
    try {
      const r = await api(`/api/admin/bookings/${id}/status`, { method: "POST", body: { status: act, note: ok.note || null } });
      if (r.standing) {
        const lv = r.standing.level === "cartellino_rosso" ? "CARTELLINO ROSSO: il socio non può fare nuove prenotazioni (le future restano)." : "Ammonizione registrata: il socio vedrà l'avviso al prossimo accesso.";
        await modal({ title: "Penalità registrata", kind: r.standing.level === "cartellino_rosso" ? "error" : "warning", html: `<p>${lv}</p>` });
      } else toast("Stato aggiornato", "ok");
      route();
    } catch (ex) { toast(ex.message, "err"); }
  }));
}

function adminBookingActions(b) {
  const btn = (act, label, cls = "light", disabled = false, title = "") =>
    `<button class="btn ${cls} small" data-act="${act}" ${disabled ? "disabled" : ""} title="${esc(title)}">${label}</button>`;
  if (b.status === "da_pagare") return btn("pagata", "Pagata", "accent") + btn("no_show", "No-show", "light", !b.started, b.started ? "" : "Disponibile dopo l'orario di inizio") + btn("cancellata", "Cancella");
  if (b.status === "pagata") return btn("da_pagare", "Annulla pagamento") + btn("cancellata", "Cancella");
  if (b.status === "interna") return btn("cancellata", "Rimuovi blocco");
  if (b.status === "no_show") return `<a class="btn light small" href="#/admin/penalita">Penalità</a>`;
  return "";
}

async function adminMembers(body) {
  const render = async (qtext = "") => {
    const list = await api(`/api/admin/members${qtext ? `?q=${encodeURIComponent(qtext)}` : ""}`);
    $("#mlist").innerHTML = list.length ? `<table class="list"><thead><tr><th>Tessera</th><th>Socio</th><th>Validità</th><th>Account</th><th>Disciplina</th><th>Attive</th><th></th></tr></thead><tbody>
      ${list.map((m) => {
        const c = m.card;
        const val = !c ? "—" : c.expired ? `<span class="badge no_show">Scaduta il ${shortDate(c.expires_on)}</span>`
          : c.expiring_soon ? `<span class="badge da_pagare">Scade tra ${c.days_left} gg</span>` : `<span class="muted">fino al ${shortDate(c.last_valid_day)}</span>`;
        const disc = m.standing.level === "cartellino_rosso" ? `<span class="cardicon red"></span> Rosso` : m.standing.level === "ammonizione" ? `<span class="cardicon yellow"></span> Ammonito${m.standing.open ? "" : " (saldato)"}` : "—";
        return `<tr data-id="${m.id}"><td class="num"><b>${c ? esc(c.card_label) : "—"}</b></td>
          <td>${esc(m.last_name)} ${esc(m.first_name)}<br><small class="muted">${esc(m.email)}</small></td>
          <td>${val}</td><td>${m.activated ? "Attivo" : `<span class="badge da_pagare">Da attivare</span>`}</td>
          <td>${disc}</td><td class="num">${m.active_bookings}/${state.config.max_active_bookings}</td>
          <td class="actions">
            ${c && c.renewable ? `<button class="btn accent small" data-act="renew">Rinnova</button>` : ""}
            ${!c || c.expired ? `<button class="btn accent small" data-act="newcard">Nuova tessera</button>` : ""}
            <button class="btn light small" data-act="link">${m.activated ? "Link reset" : "Link attivazione"}</button>
            <button class="btn light small" data-act="detail">Scheda</button>
          </td></tr>`;
      }).join("")}</tbody></table>` : `<p class="empty">Nessun socio trovato.</p>`;
    $$("[data-act]", $("#mlist")).forEach((b) => (b.onclick = () => memberAction(b.dataset.act, Number(b.closest("tr").dataset.id), () => render($("#q").value))));
  };
  body.innerHTML = `<div class="grid2">
    <div class="card"><div class="row"><h2>Soci</h2><span class="spacer"></span><input id="q" type="search" placeholder="Cerca nome, email o n. tessera"></div><div id="mlist"></div></div>
    <div>
      <div class="card"><h2>Nuovo socio</h2>
        <p class="muted">Registra il socio dopo che ha pagato la tessera (${euro(state.config.membership_fee_cents)}) al banchetto. Il numero di tessera è progressivo e assegnato dal sistema. La piattaforma <b>non invia email</b>: copia il link di attivazione e invialo tu al socio.</p>
        <form class="grid" id="nm">
          <label>Nome<input name="first_name" required></label><label>Cognome<input name="last_name" required></label>
          <label>Email<input name="email" type="email" required></label><label>Telefono<input name="phone" type="text"></label>
          <div class="full"><button class="btn accent">Registra socio e genera link</button></div>
        </form><div id="nmres"></div>
      </div>
      <div class="card section"><h3>Aggiungi amministratore</h3>
        <form class="grid" id="na">
          <label>Nome<input name="first_name" required></label><label>Cognome<input name="last_name" required></label>
          <label class="full">Email<input name="email" type="email" required></label>
          <div class="full"><button class="btn light">Crea amministratore</button></div>
        </form><div id="nares"></div>
      </div>
    </div></div>`;
  let t; $("#q").oninput = (e) => { clearTimeout(t); t = setTimeout(() => render(e.target.value), 250); };
  const linkBox = (url, who) => `<div class="linkbox"><code title="${esc(url)}">${esc(url)}</code><button class="btn small" type="button" data-copy="${esc(url)}">Copia</button></div>
    <p class="muted" style="font-size:.85rem">Invia questo link a ${esc(who)}: funziona una sola volta e scade tra 7 giorni.</p>`;
  const wireCopy = (root) => $$("[data-copy]", root).forEach((b) => (b.onclick = () => copyText(b.dataset.copy)));
  $("#nm").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target;
    try {
      const r = await api("/api/admin/members", { method: "POST", body: { first_name: f.first_name.value, last_name: f.last_name.value, email: f.email.value, phone: f.phone.value || null } });
      $("#nmres").innerHTML = `<div class="notice info"><div><b>Socio registrato: tessera n. ${esc(r.card.card_label)}</b>Valida fino al ${shortDate(r.card.last_valid_day)}.</div></div>${linkBox(r.activation_url, `${r.first_name} ${r.last_name}`)}`;
      wireCopy($("#nmres")); f.reset(); render();
    } catch (ex) { toast(ex.message, "err"); }
  };
  $("#na").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target;
    try {
      const r = await api("/api/admin/admins", { method: "POST", body: { first_name: f.first_name.value, last_name: f.last_name.value, email: f.email.value } });
      $("#nares").innerHTML = linkBox(r.activation_url, "il nuovo amministratore"); wireCopy($("#nares")); f.reset();
    } catch (ex) { toast(ex.message, "err"); }
  };
  await render();
}

async function memberAction(act, id, refresh) {
  try {
    if (act === "renew") {
      const ok = await modal({ title: "Rinnovo tessera", html: `<p>Il socio ha pagato ${euro(state.config.membership_fee_cents)}? La tessera viene estesa di un anno a partire dalla scadenza attuale (nessun giorno perso).</p>`,
        actions: [{ label: "Annulla", value: null }, { label: "Rinnova", cls: "accent", value: true }] });
      if (!ok) return;
      const r = await api(`/api/admin/members/${id}/renew`, { method: "POST" });
      toast(`Tessera ${r.card.card_label} valida fino al ${shortDate(r.card.last_valid_day)}`, "ok");
    } else if (act === "newcard") {
      const ok = await modal({ title: "Nuova tessera", html: `<p>La tessera è scaduta: viene rilasciata una <b>nuova tessera con un nuovo numero</b> (il vecchio numero non verrà più usato). Il socio ha pagato ${euro(state.config.membership_fee_cents)}?</p>`,
        actions: [{ label: "Annulla", value: null }, { label: "Rilascia nuova tessera", cls: "accent", value: true }] });
      if (!ok) return;
      const r = await api(`/api/admin/members/${id}/new-card`, { method: "POST" });
      toast(`Nuova tessera n. ${r.card.card_label}`, "ok");
    } else if (act === "link") {
      const r = await api(`/api/admin/members/${id}/link`, { method: "POST" });
      await modal({ title: r.purpose === "reset" ? "Link per reimpostare la password" : "Link di attivazione",
        html: `<p class="muted">Copia il link e invialo tu al socio (email, messaggio…). Funziona una sola volta, scade tra 7 giorni e annulla i link precedenti.</p>
          <div class="linkbox"><code>${esc(r.activation_url)}</code></div>`,
        actions: [{ label: "Chiudi", value: null }, { label: "Copia link", cls: "accent", onClick: () => { copyText(r.activation_url); return false; } }] });
    } else if (act === "detail") {
      const m = await api(`/api/admin/members/${id}`);
      await modal({ title: `${esc(m.first_name)} ${esc(m.last_name)}`, html: `
        <p class="muted">${esc(m.email)}${m.phone ? " · " + esc(m.phone) : ""}</p>
        <h3>Tessere</h3><ul>${m.cards.map((c) => `<li>n. ${cardLabel(c.card_number)} — dal ${shortDate(c.issued_on)}, scade il ${shortDate(c.expires_on)}${c.current ? " <b>(attuale)</b>" : ""}</li>`).join("")}</ul>
        <h3>Penalità</h3>${m.penalties.length ? `<ul>${m.penalties.map((p) => `<li>${badge(p.status)} prenotazione #${p.booking_id}, ${euro(p.amount_cents)}</li>`).join("")}</ul>` : "<p class='muted'>Nessuna.</p>"}
        <h3>Ultime prenotazioni</h3>${m.bookings.length ? `<ul>${m.bookings.slice(0, 8).map((b) => `<li>${esc(b.court_name)} ${chipDate(b.starts_at)} ${hm(b.starts_at)} ${badge(b.status)}</li>`).join("")}</ul>` : "<p class='muted'>Nessuna.</p>"}` });
    }
    refresh();
  } catch (ex) { modal({ title: "Operazione non riuscita", kind: "error", html: `<p>${esc(ex.message)}</p>` }); }
}

async function adminPenalties(body, all) {
  const list = await api(`/api/admin/penalties${all ? "?status=tutte" : ""}`);
  body.innerHTML = `<div class="card">
    <div class="row"><h2>${all ? "Tutte le penalità" : "Penalità da saldare"}</h2><span class="spacer"></span>
      <a class="btn light small" href="#/admin/penalita${all ? "" : "?all=1"}">${all ? "Solo da saldare" : "Mostra tutte"}</a></div>
    <p class="muted">1ª penalità valida = ammonizione (avviso). 2ª = cartellino rosso: niente nuove prenotazioni finché non salda; le prenotazioni future già fatte restano (puoi cancellarle a mano dalla Giornata). "Giustificata" annulla la penalità (eccezione accettata).</p>
    ${list.length ? `<table class="list"><thead><tr><th>Socio</th><th>Prenotazione</th><th>Importo</th><th>Stato</th><th>Livello attuale</th><th></th></tr></thead><tbody>
      ${list.map((p) => `<tr data-id="${p.id}"><td>${esc(p.member)}</td><td>${esc(p.court_name)}, ${chipDate(p.booking_starts_at)} ${hm(p.booking_starts_at)}</td>
        <td class="num">${euro(p.amount_cents)}</td><td>${badge(p.status)}</td>
        <td>${p.standing.level === "cartellino_rosso" ? '<span class="cardicon red"></span> Rosso' : p.standing.level === "ammonizione" ? '<span class="cardicon yellow"></span> Ammonizione' : "—"}</td>
        <td class="actions">${p.status === "aperta" ? `<button class="btn accent small" data-act="saldata">Saldata</button>` : ""}
          ${p.status !== "giustificata" ? `<button class="btn light small" data-act="giustificata">Giustifica</button>` : ""}</td></tr>`).join("")}
    </tbody></table>` : `<p class="empty">Nessuna penalità ${all ? "" : "da saldare"}.</p>`}</div>`;
  $$("[data-act]", body).forEach((b) => (b.onclick = async () => {
    const id = b.closest("tr").dataset.id;
    const act = b.dataset.act;
    const ok = await modal({ title: act === "saldata" ? "Registra saldo" : "Giustifica penalità",
      html: `<p>${act === "saldata" ? "Il socio ha pagato l'importo intero della prenotazione?" : "La penalità viene annullata e non conta più per il cartellino."}</p>
        <label class="muted" style="display:flex;flex-direction:column;gap:.3rem">Nota<input id="note" type="text" placeholder="${act === "giustificata" ? "es. ricovero ospedaliero" : ""}"></label>`,
      actions: [{ label: "Annulla", value: null }, { label: "Conferma", cls: "accent", onClick: (bd) => ({ note: $("#note", bd).value }) }] });
    if (!ok) return;
    try {
      const s = await api(`/api/admin/penalties/${id}/resolve`, { method: "POST", body: { action: act, note: ok.note || null } });
      toast(s.can_book ? "Fatto: il socio può prenotare." : "Fatto: il socio ha ancora penalità da saldare.", "ok");
      route();
    } catch (ex) { toast(ex.message, "err"); }
  }));
}

// ------------------------------------------------------------------ regolamento
function viewRules(app) {
  const cfg = state.config;
  app.innerHTML = `<div class="card" style="max-width:60rem">
    <h1>Regolamento di prenotazione</h1>
    <ul class="rules">
      <li>La struttura è aperta dalle 09:00 alle 23:00. Alle 23:00 il campo deve essere libero e le luci spente.</li>
      <li>Si prenota solo da soci con tessera valida (${euro(cfg.membership_fee_cents)}, un anno dalla data di rilascio). La tessera deve essere valida <b>nel giorno</b> della prenotazione.</li>
      <li>Durate fisse: calcio 90 minuti (ultimo inizio 21:30), tennis, basket e bocce 60 minuti (ultimo inizio 22:00). Inizi ogni 15 minuti.</li>
      <li>Tariffe: calcio ${euro(6000)} a partita, tennis ${euro(1800)}/ora per campo, basket ${euro(2500)}/ora, bocce ${euro(1000)}/ora. Non sono ammessi pagamenti parziali.</li>
      <li>Si prenota al massimo ${cfg.booking_window_days} giorni in avanti e si possono avere al massimo ${cfg.max_active_bookings} prenotazioni future attive.</li>
      <li>La prenotazione sul sito è gratuita; si paga di persona al campo prima di giocare. La disdetta si chiede per telefono all'amministrazione, che decide.</li>
      <li>Mancata presentazione = mancato pagamento: alla prima penalità ammonizione, alla seconda cartellino rosso (nuove prenotazioni sospese finché non si salda). Le prenotazioni già fatte restano valide salvo decisione dell'amministrazione.</li>
      <li>Rinnovo tessera: nell'ultimo mese di validità, il nuovo anno parte dalla scadenza precedente. Una tessera scaduta non si rinnova: se ne rilascia una nuova con un nuovo numero.</li>
    </ul>
    <h2>Privacy in breve</h2>
    <p>Trattiamo nome, cognome, email, telefono, numero di tessera e storico prenotazioni per gestire l'associazione e le prenotazioni. La bacheca pubblica mostra solo se un campo è occupato, mai chi lo ha prenotato. Le password sono conservate solo in forma cifrata (Argon2id) e nessuno può leggerle. Usiamo un solo cookie tecnico di sessione, nessun cookie di profilazione. L'informativa completa è disponibile in segreteria.</p>
  </div>`;
}

// ------------------------------------------------------------------ avvio
async function init() {
  const [cfg, sports] = await Promise.all([api("/api/config"), api("/api/sports"), loadMe()]);
  state.config = cfg;
  state.sports = sports;
  state.courts = sports.flatMap((s) => s.courts.map((c) => ({ ...c, sport: s.code })));
  window.addEventListener("hashchange", route);
  await route();
  showNotices();
}

init().catch((e) => { $("#app").innerHTML = `<div class="notice error"><div><b>Impossibile caricare la piattaforma</b>${esc(e.message)}</div></div>`; });
