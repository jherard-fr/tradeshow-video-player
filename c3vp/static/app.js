/* Tradeshow Video Player - logique de l'interface */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const thumb = (p) => "/api/thumb?path=" + encodeURIComponent(p);
const base = (p) => (p || "").split("/").pop();
const human = (k) => (k || "").replace(/^KEY_|^BTN_/, "").replace(/_/g, " ");

const ICON = {
  play: '<svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z" fill="currentColor" stroke="none"/></svg>',
  pause: '<svg viewBox="0 0 24 24"><path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z" fill="currentColor" stroke="none"/></svg>',
  home: '<svg viewBox="0 0 24 24"><path d="M4 11.5 12 5l8 6.5V20a1 1 0 0 1-1 1h-5v-6h-4v6H5a1 1 0 0 1-1-1z" fill="currentColor" stroke="none"/></svg>',
  image: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="m21 16-5-5-8 8"/></svg>',
  trash: '<svg viewBox="0 0 24 24"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>',
  mute: '<svg viewBox="0 0 24 24"><path d="M11 5 6 9H3v6h3l5 4zM22 9l-6 6M16 9l6 6"/></svg>',
  sound: '<svg viewBox="0 0 24 24"><path d="M11 5 6 9H3v6h3l5 4zM15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg>',
};
const ACTION_LABEL = { video: t("Vidéo"), image: t("Image tenue"), pause: t("Pause"), home: t("Retour stand alone") };
const MODE_LABEL = { boot: t("Démarrage"), idle: t("En attente"), standalone: t("Stand alone en boucle"), manual: t("Vidéo lancée"), end_pause: t("Fin de vidéo"), preparing: t("Préparation"), confirm: t("Sens à confirmer") };

let S = null;          // état complet renvoyé par l'API
let filter = "new";
let refreshing = null;

/* ---------- API ---------- */
async function api(method, url, data) {
  const opt = { method, headers: {} };
  if (data !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(data); }
  const r = await fetch(url, opt);
  let j = null;
  try { j = await r.json(); } catch { /* vide */ }
  if (r.status === 401) showLogin();
  if (!r.ok) { const e = new Error((j && tr(j.error)) || t("Erreur {code}", { code: r.status })); e.status = r.status; throw e; }
  return j;
}

function toast(msg, kind = "") {
  const el = document.createElement("div");
  el.className = "toast" + (kind ? " toast--" + kind : "");
  el.textContent = msg;
  $("#toasts").append(el);
  setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 320); }, 3800);
}

async function load() {
  try { setState(await api("GET", "/api/state")); }
  catch (e) { if (e.status !== 401) toast(e.message, "err"); }
}

function setState(s) {
  S = s;
  renderAll();
}

/* ---------- navigation ---------- */
function go(view) {
  $$(".tab").forEach((tab) => tab.classList.toggle("is-active", tab.dataset.go === view));
  const show = () => $$(".view").forEach((v) => v.classList.toggle("is-active", v.dataset.view === view));
  document.startViewTransition ? document.startViewTransition(show) : show();
  window.scrollTo({ top: 0, behavior: "smooth" });
  history.replaceState(null, "", "#" + view);
  if (view === "settings") { loadBt(); loadNet(); loadUpd(); loadAuth(); api("GET", "/api/monitor").then(renderMonitor).catch(() => {}); }
}
$$(".tab").forEach((tab) => tab.addEventListener("click", () => go(tab.dataset.go)));

/* ---------- réglages : rubriques repliées ---------- */
const FOLDS = $$('.view[data-view="settings"] > .section-head').map((head) => {
  const body = document.createElement("div");
  body.className = "fold__body";
  body.hidden = true;
  while (head.nextElementSibling && !head.nextElementSibling.classList.contains("section-head")) body.append(head.nextElementSibling);
  head.after(body);
  head.classList.add("fold");
  const title = $("h2", head);
  title.tabIndex = 0;
  title.setAttribute("role", "button");
  title.setAttribute("aria-expanded", "false");
  const set = (open) => {
    body.hidden = !open;
    head.classList.toggle("is-open", open);
    title.setAttribute("aria-expanded", String(open));
  };
  head.addEventListener("click", (e) => { if (!e.target.closest("button, a, input")) set(body.hidden); });
  title.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); set(body.hidden); } });
  return { head, body, set };
});
function openFold(el) { const f = FOLDS.find((x) => x.head.contains(el) || x.body.contains(el)); if (f) f.set(true); }

/* ---------- état du lecteur, en tête des réglages ---------- */
const gigabytes = (n) => (n / 1e9).toLocaleString(LANG === "en" ? "en-GB" : "fr-FR", { maximumFractionDigits: n < 1e10 ? 1 : 0 }) + (LANG === "en" ? " GB" : " Go");

function meter(id, text, percent, level, detail) {
  const el = $(id);
  $("output", el).textContent = text;
  el.dataset.level = level || "";
  const bar = $(".prep__bar i", el);
  if (bar) bar.style.width = (percent || 0) + "%";
  const small = $("small", el);
  if (small) small.textContent = detail || "";
}

function renderStorage(id, s, absent) {
  if (!s || !s.total) return meter(id, absent, 0, "", "");
  const percent = Math.round((s.used / s.total) * 100);
  meter(id, percent + " %", percent, percent >= 95 ? "hot" : percent >= 85 ? "warm" : "",
    t("{used} utilisés sur {total}, {free} libres", { used: gigabytes(s.used), total: gigabytes(s.total), free: gigabytes(s.free) }));
}

function renderMonitor(m) {
  const unknown = t("indisponible");
  meter("#mCpu", m.cpu == null ? unknown : m.cpu + " %", m.cpu, "");
  const warm = m.warm || 70;
  const scale = $("#mTemp .scale");
  scale.style.setProperty("--warm", ((warm - 30) / 60) * 100 + "%");
  $("b", scale).hidden = m.temp == null;
  if (m.temp != null) $("b", scale).style.left = Math.min(100, Math.max(0, ((m.temp - 30) / 60) * 100)) + "%";
  meter("#mTemp", m.temp == null ? unknown : m.temp + " °C", 0, m.temp >= 80 ? "hot" : m.temp >= warm ? "warm" : "");
  renderStorage("#mKey", m.key, t("Aucune clé USB"));
  renderStorage("#mCard", m.card, unknown);
}

/* Relevé toutes les trois secondes, seulement quand les réglages sont à l'écran */
async function watchMonitor() {
  if (!document.hidden && $('.view[data-view="settings"]').classList.contains("is-active")) {
    try { renderMonitor(await api("GET", "/api/monitor")); } catch { /* redémarrage ou session fermée */ }
  }
  setTimeout(watchMonitor, 3000);
}
setTimeout(watchMonitor, 600);

/* ---------- rendu ---------- */
function renderAll() {
  if (!S) return;
  renderNow();
  renderPrep();
  renderPads();
  renderStandalone();
  renderBindings();
  renderProfiles();
  renderFiles();
  renderSettings();
  renderInputs();
  renderUpdateNotice();
  renderWorking();
  $("#foot").textContent = "Tradeshow Video Player - v" + S.version;
}

function renderUpdateNotice() {
  const u = S.update || {};
  $("#updBanner").hidden = !u.available;
  $("#updBadge").hidden = !u.available;
  if (u.available) $("#updBannerText").textContent = t("Mise à jour {version} disponible", { version: u.latest });
}

function renderWorking() {
  const m = S.media || {};
  const busy = !!m.busy;
  $("#working").hidden = !busy;
  document.body.classList.toggle("is-working", busy);
  if (!busy) return;
  const p = m.progress;
  $("#workingText").textContent = p && p.total
    ? t("Analyse des fichiers : {done} sur {total}", { done: Math.min(p.done + 1, p.total), total: p.total })
    : t("Lecture des fichiers en cours...");
}

function renderNow() {
  const st = S.status;
  const card = $("#now");
  card.classList.toggle("is-paused", st.paused);
  card.classList.toggle("is-idle", st.mode === "idle" || st.mode === "boot");
  $("#nowMode").textContent = (MODE_LABEL[st.mode] || st.mode) + (st.paused ? " - " + t("en pause") : "");
  let title = t("Aucune vidéo");
  if (st.countdown) title = t("Démarrage dans {seconds} s", { seconds: st.countdown });
  else if (st.mode === "idle") title = S.status.usb || S.media.videos.length ? t("Choisissez une vidéo stand alone") : t("Insérez une clé USB ou envoyez des fichiers");
  else if (st.current) title = st.current_label || base(st.current);
  $("#nowTitle").textContent = title;
  const img = $("#nowThumb");
  const src = st.current ? thumb(st.current) : "";
  if (img.dataset.src !== src) { img.dataset.src = src; src ? (img.src = src) : img.removeAttribute("src"); }
  img.onerror = () => img.removeAttribute("src");
  const meta = [];
  if (st.current_key != null) {
    const b = S.bindings.find((x) => x.key_code === st.current_key);
    if (b) meta.push(t("Bouton {key}", { key: human(b.key_name || String(b.key_code)) }));
  }
  if (st.image_key != null) meta.push(t("Image affichée"));
  if (S.settings.mute_all) meta.push(t("Son coupé"));
  $("#nowMeta").textContent = meta.join(" - ");
  $("#lblPause").textContent = st.paused ? t("Lecture") : t("Pause");
  $("#icoPause").innerHTML = st.paused ? '<path d="M8 5v14l11-7z"/>' : '<path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/>';
}

function renderPrep() {
  const c = S.status.conversion;
  const failed = c ? c.failed : [];
  $("#prep").hidden = !failed.length;
  $("#prepText").textContent = failed.map((f) => t(f.reason === "space" ? "Place insuffisante sur la carte pour {file}" : "Conversion impossible de {file}", { file: base(f.path) })).join(" - ");
  const confirming = !!S.status.confirm;
  if (confirming) closeSheet();
  const wasConfirming = !$("#confirmView").hidden;
  $("#confirmView").hidden = !confirming;
  if (wasConfirming && !confirming) load();
  const locked = !!S.status.preparing;
  const wasLocked = !$("#lock").hidden;
  $("#lock").hidden = !locked;
  document.body.classList.toggle("is-locked", locked || confirming);
  $("#app").inert = locked || confirming;
  renderReport();
  if (wasLocked && !locked) load();
  if (!locked || !c) return;
  closeSheet();
  $("#lockTotal").textContent = t("Total : {percent} %", { percent: c.total });
  $("#lockTotalBar").style.width = c.total + "%";
  const label = { done: t("Prête"), waiting: t("En attente"), failed: t("Échec") };
  renderGauges(S.status.health);
  $("#lockList").innerHTML = c.items.map((i) => `<li class="is-${i.state}"><div class="lock__row"><span>${esc(base(i.path))}</span><small>${i.state === "active" ? i.percent + " %" : label[i.state]}</small></div>
    <div class="prep__bar"><i style="width:${i.state === "failed" ? 0 : i.percent}%"></i></div></li>`).join("");
}

function renderGauges(h) {
  const cpu = h && h.cpu != null, temp = h && h.temp != null;
  $("#gauges").hidden = !(cpu || temp);
  $("#cpuGauge").hidden = !cpu;
  $("#tempGauge").hidden = !temp;
  if (cpu) { $("#cpuValue").textContent = h.cpu + " %"; $("#cpuBar").style.width = h.cpu + "%"; }
  if (temp) {
    const warm = h.warm || 70;
    $("#tempGauge .scale").style.setProperty("--warm", ((warm - 30) / 60 * 100) + "%");
    $("#tempValue").textContent = h.temp + " °C";
    $("#tempMark").style.left = Math.min(100, Math.max(0, (h.temp - 30) / 60 * 100)) + "%";
    $("#tempText").textContent = h.temp >= 80 ? t("Trop chaud : le Pi ralentit fortement, aérez le boîtier.")
      : h.temp >= warm ? t("Chaud : le Pi peut ralentir un peu. Sans danger ; un dissipateur ou un ventilateur aiderait.") : t("Tout va bien.");
  }
}

function reasonText(reason) {
  return { space: t("Place insuffisante sur la carte SD"), stalled: t("La conversion n'avançait plus"),
    incomplete: t("La copie pivotée est incomplète"), unreadable: t("Fichier illisible") }[reason] || t("La conversion a échoué");
}

function renderReport() {
  const list = S.status.report || [];
  $("#report").hidden = !list.length;
  if (!list.length) return;
  $("#reportList").innerHTML = list.map((e) => `<li><b>${esc(base(e.path))}</b><span>${esc(reasonText(e.reason))}</span>
    <small class="muted">${esc(new Date(e.t * 1000).toLocaleTimeString())} - ${esc(e.detail || "")}</small></li>`).join("");
}
$("#reportOk").addEventListener("click", () => api("POST", "/api/report/ack").then(setState).catch((e) => toast(e.message, "err")));

function setOrientation(value) {
  api("PUT", "/api/settings", { orientation: value }).then(setState).catch((e) => toast(e.message, "err"));
}
const otherDirection = () => (S.settings.orientation === "portrait_right" ? "portrait_left" : "portrait_right");
$("#confirmYes").addEventListener("click", () => api("POST", "/api/orientation/confirm").then(setState).catch((e) => toast(e.message, "err")));
$("#confirmFlip").addEventListener("click", () => setOrientation(otherDirection()));
$("#confirmCancel").addEventListener("click", () => setOrientation("landscape"));
$("#lockCancel").addEventListener("click", () => {
  if (confirm(t("Arrêter la préparation et revenir en paysage ?"))) setOrientation("landscape");
});
$("#lockFlip").addEventListener("click", () => {
  if (confirm(t("Changer de sens ? La préparation recommence."))) setOrientation(otherDirection());
});

function keyCap(b) {
  return `<span class="kc">${esc(human(b.key_name) || "#" + b.key_code)}</span>`;
}

function renderPads() {
  const st = S.status;
  const pads = S.bindings.filter((b) => b.action === "video" || b.action === "image");
  if (!pads.length) {
    $("#pads").innerHTML = `<div class="empty">${t("Aucun bouton affecté pour l'instant. Rendez-vous dans l'onglet Clé USB pour affecter une vidéo ou une image à un bouton.")}</div>`;
    return;
  }
  $("#pads").innerHTML = pads.map((b) => {
    const active = (b.action === "video" && st.current_key === b.key_code && st.mode !== "standalone") || st.image_key === b.key_code;
    return `<button class="pad${active ? " is-active" : ""}" data-code="${b.key_code}" data-action="${b.action}"
      style="background-image:url('${thumb(b.target)}')">${keyCap(b)}
      <span class="kind">${b.action === "image" ? t("Image") : t("Vidéo")}${b.mute ? " - " + t("muet") : ""}</span>
      <b>${esc(b.label || base(b.target))}</b></button>`;
  }).join("");
}

// Appui / relâchement sur les pads (les images restent tant que le doigt est posé)
$("#pads").addEventListener("pointerdown", (e) => {
  const pad = e.target.closest(".pad");
  if (!pad) return;
  e.preventDefault();
  pad.classList.add("is-down");
  pad.setPointerCapture?.(e.pointerId);
  const code = +pad.dataset.code;
  api("POST", "/api/press", { key_code: code, type: "down" }).catch((er) => toast(er.message, "err"));
  const up = () => {
    pad.classList.remove("is-down");
    api("POST", "/api/press", { key_code: code, type: "up" }).catch(() => {});
    pad.removeEventListener("pointerup", up); pad.removeEventListener("pointercancel", up);
  };
  pad.addEventListener("pointerup", up); pad.addEventListener("pointercancel", up);
});
$("#pads").addEventListener("contextmenu", (e) => e.preventDefault());

$("#btnPause").addEventListener("click", () => api("POST", "/api/control/pause").catch((e) => toast(e.message, "err")));
$("#btnHome").addEventListener("click", () => api("POST", "/api/control/home").catch((e) => toast(e.message, "err")));

function renderStandalone() {
  const sa = S.standalone;
  const el = $("#standaloneCard");
  if (!sa) {
    el.innerHTML = `<div class="grow"><b>${t("Aucune vidéo stand alone")}</b><small class="muted">${t('Dans l\'onglet Clé USB, choisissez "Stand alone" sur la vidéo à diffuser en boucle.')}</small></div>
      <button class="btn btn--sm" data-go-to="usb">${t("Choisir")}</button>`;
  } else {
    el.innerHTML = `<img src="${thumb(sa.path)}" alt="" onerror="this.style.visibility='hidden'">
      <div class="grow"><b>${esc(base(sa.path))}</b><small class="muted">${esc(sa.path)}</small></div>
      <button class="icon-btn${sa.mute ? " is-on" : ""}" id="saMute" title="${sa.mute ? t("Son coupé") : t("Son actif")}">${sa.mute ? ICON.mute : ICON.sound}</button>
      <button class="icon-btn" id="saRemove" title="${t("Retirer la vidéo stand alone")}" aria-label="${t("Retirer la vidéo stand alone")}">${ICON.trash}</button>`;
    $("#saRemove").onclick = () => {
      if (!confirm(t("Retirer la vidéo stand alone ? L'écran au logo la remplacera."))) return;
      api("PUT", "/api/standalone", { path: null }).then(setState).catch((e) => toast(e.message, "err"));
    };
    $("#saMute").onclick = () => api("PUT", "/api/standalone", { path: sa.path, mute: !sa.mute }).then(setState).catch((e) => toast(e.message, "err"));
  }
  $$("[data-go-to]", el).forEach((b) => (b.onclick = () => go(b.dataset.goTo)));
}

function renderBindings() {
  const list = [...S.bindings].sort((a, b) => ["home", "pause", "video", "image"].indexOf(a.action) - ["home", "pause", "video", "image"].indexOf(b.action));
  if (!list.length) {
    $("#bindings").innerHTML = `<div class="empty">${t("Aucun bouton affecté. Commencez par affecter la pause et le retour stand alone, puis vos vidéos depuis l'onglet Clé USB.")}</div>`;
    return;
  }
  $("#bindings").innerHTML = list.map((b, i) => {
    const media = b.target
      ? `<img src="${thumb(b.target)}" alt="" onerror="this.style.visibility='hidden'">`
      : `<div class="ph">${ICON[b.action] || ""}</div>`;
    const sub = b.target ? (b.missing ? t("Fichier absent de la clé : {file}", { file: b.target }) : b.target) : t("Action de lecture");
    return `<article class="card bind${b.missing ? " is-missing" : ""}" style="animation-delay:${i * 40}ms">
      ${keyCap(b)}${media}
      <div class="t"><span class="kind">${ACTION_LABEL[b.action]}</span><b>${esc(b.label || (b.target ? base(b.target) : ACTION_LABEL[b.action]))}</b><small>${esc(sub)}</small></div>
      <div class="acts">
        ${b.action === "video" ? `<button class="icon-btn${b.mute ? " is-on" : ""}" data-mute="${b.key_code}" title="${b.mute ? t("Son coupé") : t("Son actif")}">${b.mute ? ICON.mute : ICON.sound}</button>` : ""}
        <button class="icon-btn" data-del="${b.key_code}" title="${t("Retirer l'affectation")}">${ICON.trash}</button>
      </div></article>`;
  }).join("");
}

$("#bindings").addEventListener("click", async (e) => {
  const del = e.target.closest("[data-del]");
  const mute = e.target.closest("[data-mute]");
  try {
    if (del) {
      const b = S.bindings.find((x) => x.key_code === +del.dataset.del);
      if (!confirm(t("Retirer l'affectation du bouton {key} ?", { key: human(b.key_name) || b.key_code }))) return;
      setState(await api("DELETE", "/api/bindings/" + del.dataset.del));
      toast(t("Affectation retirée"), "ok");
    } else if (mute) {
      const b = S.bindings.find((x) => x.key_code === +mute.dataset.mute);
      setState(await api("PATCH", "/api/bindings/" + b.key_code, { mute: !b.mute }));
    }
  } catch (er) { toast(er.message, "err"); }
});

/* ---------- configurations enregistrées ---------- */
function renderProfiles() {
  const list = S.profiles || [];
  $("#profiles").innerHTML = list.length ? list.map((p) => {
    const parts = [t("{n} bouton(s)", { n: p.buttons })];
    if (p.standalone) parts.push(t("stand alone : {file}", { file: base(p.standalone) }));
    if (p.orientation && p.orientation !== "landscape") parts.push(t("portrait"));
    if (p.saved_at) parts.push(new Date(p.saved_at * 1000).toLocaleDateString(LANG === "en" ? "en-GB" : "fr-FR", { day: "numeric", month: "short", year: "numeric" }));
    return `<div class="li li--profile"><div><b>${esc(p.name)}</b><small>${esc(parts.join(" - "))}</small></div>
      <div class="row profile-acts">${p.current ? `<span class="state on">${t("En cours")}</span>` : `<button class="btn btn--sm btn--primary" data-profile-load="${esc(p.id)}">${t("Rappeler")}</button>`}
      <button class="icon-btn" data-profile-del="${esc(p.id)}" title="${t("Supprimer la configuration")}" aria-label="${t("Supprimer la configuration")}">${ICON.trash}</button></div></div>`;
  }).join("") : `<div class="muted">${t("Aucune configuration enregistrée.")}</div>`;
}

$("#profileForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = $("#profileName").value.trim();
  if (!name) { toast(t("Donnez un nom à la configuration"), "err"); return; }
  const same = (S.profiles || []).find((p) => p.name.toLowerCase() === name.toLowerCase());
  if (same && !confirm(t("Remplacer la configuration {name} par le réglage en cours ?", { name: same.name }))) return;
  try {
    setState(await api("POST", "/api/profiles", { name }));
    $("#profileName").value = "";
    toast(t("Configuration enregistrée"), "ok");
  } catch (er) { toast(er.message, "err"); }
});

$("#profiles").addEventListener("click", async (e) => {
  const load = e.target.closest("[data-profile-load]"), del = e.target.closest("[data-profile-del]");
  const id = load ? load.dataset.profileLoad : del ? del.dataset.profileDel : null;
  const p = (S.profiles || []).find((x) => x.id === id);
  if (!p) return;
  try {
    if (load) {
      const saved = (S.profiles || []).some((x) => x.current);
      const msg = saved ? t("Rappeler la configuration {name} ? La stand alone, les boutons, les réglages de lecture et l'orientation seront remplacés.", { name: p.name })
        : t("Rappeler la configuration {name} ? Le réglage en cours n'est enregistré dans aucune configuration et sera perdu.", { name: p.name });
      if (!confirm(msg)) return;
      const s = await api("POST", `/api/profiles/${encodeURIComponent(p.id)}/load`);
      setState(s);
      if (s.profile_missing) toast(t("Configuration rappelée : {n} fichier(s) absent(s) de la clé", { n: s.profile_missing }), "err");
      else toast(t("Configuration rappelée"), "ok");
    } else if (del) {
      if (!confirm(t("Supprimer la configuration {name} ?", { name: p.name }))) return;
      setState(await api("DELETE", `/api/profiles/${encodeURIComponent(p.id)}`));
      toast(t("Configuration supprimée"), "ok");
    }
  } catch (er) { toast(er.message, "err"); }
});

function compatPill(p) {
  if (!p || p.compat === "unknown") return "";
  if (p.compat === "ok") return `<span class="pill pill--ok">${t("Fluide")}</span>`;
  if (p.compat === "warn") return `<span class="pill pill--warn">${t("À tester")}</span>`;
  return `<span class="pill pill--ko">${t("Lecture risquée")}</span>`;
}
/* Dossier d'un fichier, sans le préfixe sd: des fichiers de la carte */
function folderOf(p) { const r = (p || "").replace(/^sd:/, ""); return r.includes("/") ? r.slice(0, r.lastIndexOf("/")) : ""; }
function fmtDur(s) { if (!s) return ""; const m = Math.floor(s / 60), r = Math.round(s % 60); return `${m} min ${String(r).padStart(2, "0")} s`; }

function renderFiles() {
  const m = S.media;
  $("#usbLabel").textContent = m.label || "";
  const vids = m.videos, imgs = m.images;
  const nNew = [...vids, ...imgs].filter((f) => f.new).length;
  const badge = $("#newBadge");
  badge.hidden = !nNew; badge.textContent = nNew;
  if (m.busy) $("#usbInfo").textContent = t("Lecture des fichiers en cours...");
  else if (!S.status.usb && !vids.length && !imgs.length) $("#usbInfo").textContent = t("Aucune clé USB détectée. Insérez-la dans le lecteur, ou envoyez des fichiers sur sa carte SD.");
  else $("#usbInfo").textContent = [
    vids.length > 1 ? t("{n} vidéos", { n: vids.length }) : t("{n} vidéo", { n: vids.length }),
    imgs.length > 1 ? t("{n} images", { n: imgs.length }) : t("{n} image", { n: imgs.length }),
    nNew > 1 ? t("dont {n} nouveaux fichiers", { n: nNew }) : nNew ? t("dont {n} nouveau fichier", { n: nNew }) : "",
    S.status.usb ? "" : t("aucune clé USB"),
  ].filter(Boolean).join(", ");
  $("#btnScan").classList.toggle("is-busy", !!m.busy);
  $("#btnScan").disabled = !!m.busy;
  renderUploadSpace();
  renderSpace();

  const pass = (f) => filter === "all" || (filter === "new" ? f.new : !f.keys.length && !f.standalone);
  const card = (f, kind, i) => {
    const p = f.probe || {};
    const meta = kind === "video"
      ? [p.codec && p.codec.toUpperCase(), p.width && `${p.width}x${p.height}`, p.fps && `${p.fps} ${t("i/s")}`, fmtDur(p.duration)].filter(Boolean).join(" - ")
      : (f.size / 1048576).toFixed(1) + " " + t("Mo");
    const keys = f.keys.map((k) => `<span class="kc">${esc(human(k.name) || "#" + k.code)}</span>`).join(" ");
    return `<article class="card file" style="animation-delay:${Math.min(i, 12) * 35}ms">
      <div class="file__img"><img loading="lazy" src="${thumb(f.path)}" alt="" onload="this.classList.add('ok')" onerror="this.remove()">
        <div class="file__badges">${f.source === "sd" ? `<span class="pill pill--sd">${t("Carte SD")}</span>` : ""}${f.new ? `<span class="pill pill--new">${t("Nouveau")}</span>` : ""}${f.standalone ? '<span class="pill pill--sa">Stand alone</span>' : ""}${kind === "video" ? compatPill(p) : ""}</div></div>
      <div class="file__body">
        <div class="file__name">${esc(f.name)}</div>
        <div class="file__meta">${esc(meta)}${folderOf(f.path) ? " - " + esc(folderOf(f.path)) : ""}</div>
        ${p.reasons && p.reasons.length ? `<div class="file__why">${esc(p.reasons.map(tr).join(", "))}</div>` : ""}
        ${keys ? `<div>${keys}</div>` : ""}
        <div class="file__acts">
          <button class="btn btn--sm btn--primary" data-assign-file="${esc(f.path)}" data-kind="${kind}">${t("Affecter un bouton")}</button>
          ${kind === "video" && !f.standalone ? `<button class="btn btn--sm" data-sa="${esc(f.path)}">Stand alone</button>` : ""}
        </div>
      </div></article>`;
  };
  const vv = vids.filter(pass), ii = imgs.filter(pass);
  const none = (kind) => `<div class="empty">${filter !== "new" ? (kind === "image" ? t("Aucune image.") : t("Aucune vidéo."))
    : kind === "image" ? t("Aucune nouvelle image depuis la dernière lecture.") : t("Aucune nouvelle vidéo depuis la dernière lecture.")}</div>`;
  $("#videos").innerHTML = vv.length ? vv.map((f, i) => card(f, "video", i)).join("") : none("video");
  $("#images").innerHTML = ii.length ? ii.map((f, i) => card(f, "image", i)).join("") : none("image");
}

$$(".filter").forEach((b) => b.addEventListener("click", () => {
  filter = b.dataset.filter;
  $$(".filter").forEach((x) => x.classList.toggle("is-on", x === b));
  renderFiles();
}));

$("#btnScan").addEventListener("click", async () => {
  try {
    $("#btnScan").classList.add("is-busy");
    setState(await api("POST", "/api/scan"));
    const n = [...S.media.videos, ...S.media.images].filter((f) => f.new).length;
    toast(n > 1 ? t("{n} nouveaux fichiers trouvés", { n }) : n ? t("{n} nouveau fichier trouvé", { n }) : t("Aucun nouveau fichier"), "ok");
  } catch (e) { toast(e.message, "err"); }
  finally { $("#btnScan").classList.remove("is-busy"); }
});

/* ---------- envoi de fichiers vers la carte SD ----------
   Par morceaux : une coupure (téléphone en veille, Wi-Fi perdu) ne fait
   perdre que le morceau en cours, l'envoi reprend où il s'était arrêté. */
const CHUNK = 8 * 1024 * 1024;
const uploadQueue = [];       // { file, el, cancelled }
let uploading = false;

function renderUploadSpace() {
  const c = S.media.card;
  $("#uploadSpace").textContent = c && c.total ? t("{free} libres sur la carte SD", { free: gigabytes(Math.max(0, c.free - (S.media.reserve || 0))) }) : "";
}

function uploadRow(file) {
  const el = document.createElement("div");
  el.className = "upload";
  el.innerHTML = `<div class="upload__top"><span class="upload__name"></span><button class="btn btn--sm" data-cancel>${t("Annuler")}</button></div>
    <div class="prep__bar"><i></i></div><span class="upload__state"></span>`;
  $(".upload__name", el).textContent = file.name;
  $("#uploadList").append(el);
  return el;
}

function uploadState(item, state, text, percent) {
  item.el.dataset.state = state;
  $(".upload__state", item.el).textContent = text;
  if (percent != null) $(".prep__bar i", item.el).style.width = percent + "%";
  if (state !== "sending" && state !== "waiting") $("[data-cancel]", item.el).remove();
}

$("#btnUpload").addEventListener("click", () => $("#uploadInput").click());
$("#uploadInput").addEventListener("change", (e) => {
  const files = [...e.target.files];
  e.target.value = "";
  if (!files.length) return;
  const c = S.media.card;
  const need = files.reduce((n, f) => n + f.size, 0);
  const free = c ? c.free - (S.media.reserve || 0) : 0;
  if (c && need > free) {
    toast(t("Place insuffisante sur la carte SD : {need} nécessaires, {free} libres", { need: gigabytes(need), free: gigabytes(Math.max(0, free)) }), "err");
    openFree();
    return;
  }
  $("#uploads").hidden = false;
  for (const file of files) {
    const item = { file, el: uploadRow(file), cancelled: false };
    $("[data-cancel]", item.el).addEventListener("click", () => { item.cancelled = true; uploadState(item, "error", t("Annulé"), null); });
    uploadState(item, "waiting", t("En attente"), 0);
    uploadQueue.push(item);
  }
  if (!uploading) runUploads();
});

window.addEventListener("beforeunload", (e) => { if (uploading) { e.preventDefault(); e.returnValue = ""; } });

async function runUploads() {
  uploading = true;
  try {
    while (uploadQueue.length) {
      const item = uploadQueue.shift();
      if (!item.cancelled) await uploadOne(item);
    }
  } finally { uploading = false; }
}

const pause = (ms) => new Promise((r) => setTimeout(r, ms));

/* Annonce de l'envoi : renvoie { id, offset } ou null (refusé, annulé) */
async function uploadStart(item, replace) {
  const r = await fetch("/api/upload", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: item.file.name, size: item.file.size, replace }) });
  const j = await r.json().catch(() => ({}));
  if (r.status === 401) { showLogin(); throw new Error(t("Mot de passe requis")); }
  if (r.status === 409 && j.exists) {
    if (!replace && confirm(t("{name} existe déjà sur la carte SD. Le remplacer ?", { name: item.file.name }))) return uploadStart(item, true);
    uploadState(item, "error", t("Non envoyé : un fichier porte déjà ce nom"), null);
    return null;
  }
  if (r.status === 507) openFree();
  if (!r.ok) throw new Error((j && tr(j.error)) || t("Erreur {code}", { code: r.status }));
  item.replace = replace;
  return j;
}

async function uploadOne(item) {
  const size = item.file.size;
  let session, failures = 0;
  const started = Date.now();
  let startOffset = null;
  try {
    session = await uploadStart(item, false);
    if (!session) return;
    let offset = session.offset;
    startOffset = offset;
    while (offset < size) {
      if (item.cancelled) { fetch("/api/upload/" + session.id, { method: "DELETE" }).catch(() => {}); return; }
      const sent = offset - startOffset, elapsed = (Date.now() - started) / 1000;
      const left = sent > 0 && elapsed > 2 ? Math.round(((size - offset) / sent) * elapsed) : null;
      uploadState(item, "sending", t("{done} sur {total}", { done: megabytes(offset), total: megabytes(size) })
        + (left != null ? " - " + t("encore {time}", { time: fmtLeft(left) }) : ""), Math.floor((offset / size) * 100));
      let r, j;
      try {
        r = await fetch(`/api/upload/${session.id}?offset=${offset}`, { method: "PUT",
          headers: { "Content-Type": "application/octet-stream" }, body: item.file.slice(offset, offset + CHUNK) });
        j = await r.json().catch(() => ({}));
      } catch {
        // Connexion coupée : on attend qu'elle revienne, puis on reprend
        if (++failures > 40) throw new Error(t("Connexion au lecteur perdue"));
        uploadState(item, "sending", t("Connexion perdue, nouvelle tentative..."), null);
        await pause(3000);
        try { session = await uploadStart(item, !!item.replace) || session; offset = session.offset; } catch { /* encore coupé */ }
        continue;
      }
      if (r.status === 409 && typeof j.offset === "number") { offset = j.offset; continue; }
      if (r.status === 404) { session = await uploadStart(item, !!item.replace); if (!session) return; offset = session.offset; continue; }
      if (r.status === 401) { showLogin(); throw new Error(t("Mot de passe requis")); }
      if (!r.ok) throw new Error((j && tr(j.error)) || t("Erreur {code}", { code: r.status }));
      failures = 0;
      offset = j.offset;
    }
    uploadState(item, "done", t("Reçu sur la carte SD"), 100);
    toast(t("{name} est arrivé sur la carte SD", { name: item.file.name }), "ok");
  } catch (e) {
    uploadState(item, "error", e.message, null);
    toast(e.message, "err");
  }
}

/* ---------- place sur la carte SD et la clé, suppression ---------- */
const LOW_CARD = 2e9;     // en dessous (réserve déduite), la place manque sur la carte
const LOW_KEY = 1e9;

function cardFree() { const c = S.media.card; return c ? Math.max(0, c.free - (S.media.reserve || 0)) : 0; }

function renderSpace() {
  const m = S.media, copies = m.copies || {};
  const withCopies = (id, n) => {
    if (!n) return;
    const small = $(id + " small");
    small.textContent += " - " + t("dont {size} de copies portrait", { size: megabytes(n) });
  };
  renderStorage("#fCard", m.card, t("indisponible"));
  withCopies("#fCard", copies.card);
  $("#fKey").hidden = !m.key;
  if (m.key) { renderStorage("#fKey", m.key, ""); withCopies("#fKey", copies.key); }
  const lowCard = m.card && m.card.total && cardFree() < LOW_CARD;
  const lowKey = m.key && m.key.total && m.key.free < LOW_KEY;
  const warn = $("#spaceWarn");
  warn.hidden = !(lowCard || lowKey);
  warn.dataset.level = (lowCard && cardFree() < 5e8) ? "hot" : "";
  warn.textContent = lowCard && lowKey ? t("Place presque épuisée sur la carte SD et la clé USB.")
    : lowCard ? t("Place presque épuisée sur la carte SD : {free} disponibles pour de nouveaux fichiers.", { free: gigabytes(cardFree()) })
    : t("Place presque épuisée sur la clé USB.");
  if (!$("#freePanel").hidden) renderFreeList();
}

function usageOf(f) {
  if (f.standalone || f.keys.length) return { current: true, text: t("Configuration actuelle") };
  if (f.profiles && f.profiles.length) return { text: t("Utilisé par : {names}", { names: f.profiles.join(", ") }) };
  return { text: f.source === "sd" ? t("Inutilisé") : t("Non utilisé sur ce lecteur") };
}

function renderFreeList() {
  const all = [...S.media.videos, ...S.media.images].sort((a, b) => b.size - a.size);
  $("#freeList").innerHTML = all.length ? all.map((f) => {
    const u = usageOf(f);
    return `<div class="free__row"><span class="free__name">${esc(f.name)}</span>
      <button class="btn btn--sm" data-del="${esc(f.path)}" title="${esc(t("Supprimer"))}">${ICON.trash}<span>${t("Supprimer")}</span></button>
      <span class="free__meta"><span class="pill ${f.source === "sd" ? "pill--sd" : ""}">${f.source === "sd" ? t("Carte SD") : t("Clé USB")}</span>
        <span>${megabytes(f.size)}</span><span class="free__use${u.current ? " free__use--current" : ""}">${esc(u.text)}</span></span></div>`;
  }).join("") : `<div class="empty">${t("Aucun fichier.")}</div>`;
}

function openFree() {
  $("#freePanel").hidden = false;
  renderFreeList();
  $("#space").scrollIntoView({ behavior: "smooth", block: "start" });
}

$("#btnFree").addEventListener("click", () => {
  if ($("#freePanel").hidden) openFree(); else $("#freePanel").hidden = true;
});

$("#freeList").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-del]");
  if (!b) return;
  const f = [...S.media.videos, ...S.media.images].find((x) => x.path === b.dataset.del);
  if (!f) return;
  const where = f.source === "sd" ? t("la carte SD") : t("la clé USB");
  const u = usageOf(f);
  let msg = t("Supprimer définitivement {name} de {where} ?", { name: f.name, where });
  if (u.current) msg = t("{name} sert à la configuration actuelle (boucle ou bouton). Le supprimer quand même ? Les boutons concernés seront signalés en rouge.", { name: f.name });
  else if (f.profiles && f.profiles.length) msg += "\n" + t("Ces configurations le signaleront comme absent : {names}.", { names: f.profiles.join(", ") });
  if (f.source !== "sd") msg += "\n" + t("Il peut servir à un autre lecteur.");
  if (!confirm(msg)) return;
  b.disabled = true;
  try {
    setState(await api("POST", "/api/files/delete", { path: f.path, force: u.current }));
    toast(t("{name} supprimé", { name: f.name }), "ok");
  } catch (er) { toast(er.message, "err"); b.disabled = false; }
});

function megabytes(n) {
  if (n >= 1e9) return gigabytes(n);
  return n >= 1e6 ? Math.round(n / 1e6) + " " + t("Mo") : Math.max(1, Math.round(n / 1e3)) + " " + t("Ko");
}
function fmtLeft(s) { return s >= 60 ? t("{m} min", { m: Math.ceil(s / 60) }) : t("{s} s", { s }); }

$("#app").addEventListener("click", async (e) => {
  const a = e.target.closest("[data-assign-file]");
  const sa = e.target.closest("[data-sa]");
  if (a) openAssign({ action: a.dataset.kind, target: a.dataset.assignFile });
  if (sa) {
    try {
      setState(await api("PUT", "/api/standalone", { path: sa.dataset.sa, mute: false }));
      toast(t("Vidéo stand alone définie"), "ok");
    } catch (er) { toast(er.message, "err"); }
  }
});
$$("[data-assign]").forEach((b) => b.addEventListener("click", () => openAssign({ action: b.dataset.assign })));

/* ---------- affectation d'un bouton ---------- */
let pending = null;   // { action, target, key }
let learning = false;

function openAssign(job) {
  pending = { ...job, key: null };
  const sheet = $("#sheet");
  sheet.hidden = false;
  $("#sheetTitle").textContent = job.action === "video" ? t("Affecter une vidéo") : job.action === "image" ? t("Affecter une image") : t("Affecter : {action}", { action: ACTION_LABEL[job.action].toLowerCase() });
  $("#sheetTarget").innerHTML = job.target
    ? `<img src="${thumb(job.target)}" alt="" onerror="this.remove()"><div><b>${esc(base(job.target))}</b><small class="muted">${job.action === "image" ? t("Affichée tant que le bouton est enfoncé") : t("Lue une fois, puis retour au stand alone")}</small></div>`
    : `<div class="ph">${ICON[job.action]}</div><div><b>${ACTION_LABEL[job.action]}</b></div>`;
  $("#bLabel").value = "";
  $("#bMute").checked = false;
  $("#bMuteRow").hidden = job.action !== "video";
  startLearn();
}

async function startLearn() {
  const learn = $("#learn");
  learn.hidden = false; learn.classList.remove("is-error");
  $("#sheetForm").hidden = true; $("#btnSave").hidden = true; $("#btnRetry").hidden = true;
  $("#learnTxt").textContent = t("Appuyez sur le bouton de la télécommande à utiliser.");
  learning = true;
  try {
    const k = await api("POST", "/api/learn");
    if (!pending) return;
    if (k.assigned) {
      learn.classList.add("is-error");
      const what = k.assigned.label || (k.assigned.target ? base(k.assigned.target) : ACTION_LABEL[k.assigned.action]);
      $("#learnTxt").textContent = t("Le bouton {key} est déjà affecté ({what}). Choisissez un autre bouton, ou retirez d'abord son affectation.", { key: human(k.name) || "#" + k.code, what });
      $("#btnRetry").hidden = false;
      navigator.vibrate?.(120);
      return;
    }
    pending.key = k;
    learn.hidden = true;
    $("#keycap").innerHTML = `<span class="kc">${esc(human(k.name) || "#" + k.code)}</span>`;
    $("#sheetForm").hidden = false; $("#btnSave").hidden = false; $("#btnRetry").hidden = false;
    navigator.vibrate?.(30);
  } catch (e) {
    if (!pending) return;
    learn.classList.add("is-error");
    $("#learnTxt").textContent = e.status === 408 ? t("Aucun bouton reçu. Vérifiez que la télécommande est connectée, puis réessayez.") : e.message;
    $("#btnRetry").hidden = false;
  } finally { learning = false; }
}

function closeSheet() {
  if (learning) api("DELETE", "/api/learn").catch(() => {});
  pending = null;
  $("#sheet").hidden = true;
}
$$("[data-close]").forEach((b) => b.addEventListener("click", closeSheet));
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#sheet").hidden) closeSheet(); });
$("#btnRetry").addEventListener("click", startLearn);
$("#btnSave").addEventListener("click", async () => {
  if (!pending || !pending.key) return;
  try {
    setState(await api("POST", "/api/bindings", {
      key_code: pending.key.code, key_name: pending.key.name, action: pending.action,
      target: pending.target || null, label: $("#bLabel").value.trim(), mute: $("#bMute").checked,
    }));
    toast(t("Bouton {key} affecté", { key: human(pending.key.name) || "#" + pending.key.code }), "ok");
    closeSheet();
  } catch (e) { toast(e.message, "err"); }
});

/* ---------- réglages ---------- */
const OUT = { fade_s: ["#oFade", (v) => (+v).toFixed(1) + " s"], end_pause_s: ["#oPause", (v) => (+v).toFixed(1) + " s"], volume: ["#oVol", (v) => v + " %" + (S?.status.muted ? " - " + t("coupé à la télécommande") : "")] };
function paintRange(r) { r.style.setProperty("--p", ((r.value - r.min) / (r.max - r.min)) * 100 + "%"); const o = OUT[r.dataset.setting]; if (o) $(o[0]).textContent = o[1](r.value); }

function renderSettings() {
  const s = S.settings;
  $$("[data-setting]").forEach((el) => {
    if (document.activeElement === el) return;
    const v = s[el.dataset.setting];
    if (el.type === "checkbox") el.checked = !!v;
    else el.value = v ?? "";
    if (el.type === "range") paintRange(el);
  });
  $$("[data-setting-seg]").forEach((seg) => $$("button", seg).forEach((b) => b.classList.toggle("is-on", b.dataset.v === s[seg.dataset.settingSeg])));
}

const saveSetting = debounce(async (key, value) => {
  try { setState(await api("PUT", "/api/settings", { [key]: value })); }
  catch (e) { toast(e.message, "err"); }
}, 350);
$$("[data-setting]").forEach((el) => {
  const ev = el.type === "range" ? "input" : "change";
  el.addEventListener(ev, () => {
    if (el.type === "range") paintRange(el);
    saveSetting(el.dataset.setting, el.type === "checkbox" ? el.checked : el.type === "range" ? +el.value : el.value);
  });
});
$$("[data-setting-seg]").forEach((seg) => seg.addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  $$("button", seg).forEach((x) => x.classList.toggle("is-on", x === b));
  saveSetting(seg.dataset.settingSeg, b.dataset.v);
}));

function debounce(fn, ms) { const timers = {}; return (k, v) => { clearTimeout(timers[k]); timers[k] = setTimeout(() => fn(k, v), ms); }; }

/* ---------- Bluetooth ---------- */
function renderBt(devs) {
  $("#btList").innerHTML = devs.length ? devs.map((d) => `<div class="li"><div><b>${esc(d.name)}</b><small>${esc(d.mac)}</small></div>
    <div class="row"><span class="state${d.connected ? " on" : ""}">${d.connected ? t("Connectée") : d.paired ? t("Appairée") : t("Détectée")}</span>
    ${d.paired ? `<button class="btn btn--sm btn--ghost" data-bt-rm="${esc(d.mac)}">${t("Oublier")}</button>` : `<button class="btn btn--sm btn--primary" data-bt-pair="${esc(d.mac)}">${t("Appairer")}</button>`}</div></div>`).join("")
    : `<div class="muted">${t("Aucun appareil. Lancez une recherche avec la télécommande en mode appairage.")}</div>`;
}
async function loadBt() { try { renderBt((await api("GET", "/api/bt")).devices); } catch { /* ignoré */ } }
$("#btnBtScan").addEventListener("click", async () => {
  const b = $("#btnBtScan"); b.classList.add("is-busy"); b.disabled = true;
  try { renderBt((await api("POST", "/api/bt/scan")).devices); } catch (e) { toast(e.message, "err"); }
  finally { b.classList.remove("is-busy"); b.disabled = false; }
});
$("#btList").addEventListener("click", async (e) => {
  const p = e.target.closest("[data-bt-pair]"), r = e.target.closest("[data-bt-rm]");
  try {
    if (p) { p.disabled = true; p.textContent = t("Appairage..."); await api("POST", "/api/bt/pair", { mac: p.dataset.btPair }); return; }
    if (r) { await api("POST", "/api/bt/remove", { mac: r.dataset.btRm }); toast(t("Appareil oublié"), "ok"); }
  } catch (er) { toast(er.message, "err"); }
  loadBt();
});
function renderInputs() {
  const list = S.remotes || [];
  $("#inputList").innerHTML = list.length
    ? `<div class="mono muted">${t("Périphériques d'entrée actifs")}</div>` + list.map((d) => `<div class="li"><div><b>${esc(d.name)}</b><small>${esc(d.path)}</small></div><span class="state on">${t("Actif")}</span></div>`).join("")
    : S.remote_support ? `<div class="muted">${t("Aucune télécommande active. Appuyez sur un bouton pour la réveiller.")}</div>` : "";
}

/* ---------- réseau, système ---------- */
let netBand = "bg";
async function loadNet() {
  try {
    const n = await api("GET", "/api/network");
    if (document.activeElement !== $("#netSsid")) $("#netSsid").value = n.ssid || "";
    netBand = n.band || "bg";
    $$("#netBand button").forEach((b) => b.classList.toggle("is-on", b.dataset.v === netBand));
  } catch { /* ignoré */ }
}
$("#netBand").addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; netBand = b.dataset.v; $$("#netBand button").forEach((x) => x.classList.toggle("is-on", x === b)); });
$("#btnNet").addEventListener("click", async () => {
  if (!confirm(t("Le Wi-Fi du lecteur va redémarrer : ce téléphone sera déconnecté quelques secondes. Continuer ?"))) return;
  try {
    const r = await api("PUT", "/api/network", { ssid: $("#netSsid").value.trim(), password: $("#netPass").value || null, band: netBand });
    $("#netPass").value = "";
    toast(tr(r.message), "ok");
  } catch (e) { toast(e.message, "err"); }
});
$("#btnDiag").addEventListener("click", async () => {
  try {
    const d = await api("GET", "/api/diagnostics");
    const pre = $("#diag"); pre.hidden = false; pre.textContent = JSON.stringify(d, null, 2);
    const sel = $("#audioSel"), cur = S.settings.audio_device;
    sel.innerHTML = d.audio_devices.map((a) => `<option value="${esc(a.id)}">${esc(tr(a.label))}</option>`).join("");
    sel.value = cur;
  } catch (e) { toast(e.message, "err"); }
});
$$("[data-power]").forEach((b) => b.addEventListener("click", async () => {
  const off = b.dataset.power === "poweroff";
  if (!confirm(off ? t("Éteindre le lecteur ? Il faudra le débrancher et le rebrancher pour le rallumer.") : t("Redémarrer le lecteur ?"))) return;
  try { await api("POST", "/api/system/" + b.dataset.power); toast(off ? t("Extinction en cours") : t("Redémarrage en cours"), "ok"); } catch (e) { toast(e.message, "err"); }
}));


/* ---------- mot de passe ---------- */
function showLogin() {
  if (!$("#login").hidden) return;
  $("#login").hidden = false;
  $("#loginPass").focus();
}
$("#loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try { await api("POST", "/api/auth/login", { password: $("#loginPass").value }); location.reload(); }
  catch (err) { $("#loginError").textContent = err.message; $("#loginError").hidden = false; }
});
async function loadAuth() {
  try {
    const a = await api("GET", "/api/auth");
    $("#pwState").textContent = a.required ? t("Administration protégée par un mot de passe.")
      : t("Aucun mot de passe : toute personne connectée au réseau du lecteur peut l'administrer.");
    $("#pwCurrentField").hidden = $("#pwMore").hidden = !a.required;
  } catch { /* lecteur injoignable */ }
}
async function savePassword(password) {
  try {
    await api("PUT", "/api/auth/password", { current: $("#pwCurrent").value, password });
    $$("#pwForm input").forEach((i) => (i.value = ""));
    toast(password ? t("Mot de passe enregistré") : t("Mot de passe supprimé"), "ok");
    await loadAuth();
  } catch (e) { toast(e.message, "err"); }
}
$("#pwForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const password = $("#pwNew").value;
  if (password.length < 6) return toast(t("Mot de passe : 6 caractères minimum"), "err");
  if (password !== $("#pwConfirm").value) return toast(t("Les deux saisies sont différentes"), "err");
  savePassword(password);
});
$("#pwRemove").addEventListener("click", () => { if (confirm(t("Supprimer le mot de passe de l'administration ?"))) savePassword(""); });
$("#pwLogout").addEventListener("click", async () => { await api("POST", "/api/auth/logout"); location.reload(); });

/* ---------- mises à jour ---------- */
let updPoll = null;
const UPD_STATE = { running: t("Installation en cours"), done: t("Mise à jour installée"), rolled_back: t("Échec : retour à la version précédente"), error: t("Échec de la mise à jour"), idle: "" };
function renderUpd(u) {
  $("#updVersion").textContent = t("Version en service : {version} - dépôt {repo}", { version: u.current, repo: u.repo });
  $("#tokState").textContent = u.has_token ? t("(enregistré)") : t("(aucun)");
  const st = u.status || {};
  const running = st.state === "running";
  $("#updProgress").hidden = !running && !(st.log && st.log.length && st.state !== "idle");
  $(".upd-bar").hidden = !running;
  $("#updLog").textContent = (st.log || []).map((line) => tr(line)).join("\n");
  const info = $("#updInfo");
  let html = "";
  if (st.state && st.state !== "idle") html += `<div class="${st.state === "done" ? "ok-txt" : running ? "" : "err-txt"}"><b>${UPD_STATE[st.state] || st.state}</b>${st.error ? " - " + esc(tr(st.error)) : ""}</div>`;
  const c = u.last_check;
  if (S && c) { S.update = { available: c.available, latest: c.latest }; renderUpdateNotice(); }
  if (c) {
    html += c.available
      ? `<div class="upd-new"><div><span class="eyebrow">${t("Nouvelle version")}</span><br><b>${esc(c.latest)}</b></div><button class="btn btn--primary" id="btnUpdApply"${running ? " disabled" : ""}>${t("Installer")}</button></div>${c.notes ? `<span class="eyebrow">${t("Ce que contient la mise à jour")}</span><div class="notes">${esc(c.notes)}</div>` : ""}`
      : `<div class="ok-txt">${t("Le lecteur est à jour (dernière version publiée : {version}).", { version: esc(c.latest) })}</div>`;
  }
  if (html) info.innerHTML = html;
  $("#updUsb").innerHTML = (u.usb_archives || []).map((a) => `<button class="btn btn--sm" data-upd-usb="${esc(a.path)}"${running ? " disabled" : ""}>${t("Installer {file} depuis la clé", { file: esc(a.path) })}</button>`).join("");
  $("#btnUpdApply")?.addEventListener("click", () => applyUpdate("github"));
  clearTimeout(updPoll);
  if (running) updPoll = setTimeout(loadUpd, 2000);
}
async function loadUpd() {
  try { renderUpd(await api("GET", "/api/update")); }
  catch { clearTimeout(updPoll); updPoll = setTimeout(loadUpd, 3000); }  // service en cours de redémarrage
}
async function applyUpdate(source) {
  if (!confirm(t("Installer la mise à jour ? La lecture sera interrompue quelques secondes. En cas d'échec, la version actuelle est remise en service automatiquement."))) return;
  try { await api("POST", "/api/update/apply", { source }); toast(t("Mise à jour lancée"), "ok"); setTimeout(loadUpd, 800); }
  catch (e) { toast(e.message, "err"); }
}
$("#btnUpdCheck").addEventListener("click", async () => {
  const b = $("#btnUpdCheck"); b.classList.add("is-busy"); b.disabled = true;
  try { await api("POST", "/api/update/check"); await loadUpd(); }
  catch (e) { toast(e.message, "err"); }
  finally { b.classList.remove("is-busy"); b.disabled = false; }
});
$("#updUsb").addEventListener("click", (e) => { const b = e.target.closest("[data-upd-usb]"); if (b) applyUpdate(b.dataset.updUsb); });
$("#btnToken").addEventListener("click", async () => {
  try { await api("PUT", "/api/update/token", { token: $("#updToken").value }); $("#updToken").value = ""; toast(t("Jeton enregistré"), "ok"); loadUpd(); }
  catch (e) { toast(e.message, "err"); }
});
$("#btnRollback").addEventListener("click", async () => {
  if (!confirm(t("Revenir à la version précédente du lecteur ?"))) return;
  try { await api("POST", "/api/update/rollback"); toast(t("Retour arrière lancé"), "ok"); setTimeout(loadUpd, 800); }
  catch (e) { toast(e.message, "err"); }
});

const PAIR_STEP = { searching: t("Recherche de la télécommande..."), pairing: t("Appairage..."), connecting: t("Connexion..."), done: t("Télécommande appairée"), failed: t("Appairage incomplet : remettez la télécommande en mode appairage et réessayez") };
let pairStep = null;
function renderPairing(p) {
  const box = $("#btStep");
  box.hidden = !p;
  if (p) box.textContent = PAIR_STEP[p.step] || p.step;
  const step = p ? p.step : null;
  if (step !== pairStep && (step === "done" || step === "failed")) { toast(PAIR_STEP[step], step === "done" ? "ok" : "err"); loadBt(); }
  pairStep = step;
}

/* ---------- temps réel (SSE) ---------- */
function connect() {
  const conn = $("#conn");
  const es = new EventSource("/api/events");
  es.onopen = () => { conn.className = "conn is-on"; $(".conn__txt").textContent = t("Connecté"); };
  es.onerror = async () => {
    conn.className = "conn is-off"; $(".conn__txt").textContent = t("Hors ligne");
    try { if (!(await api("GET", "/api/auth")).authenticated) { es.close(); showLogin(); } } catch { /* redémarrage */ }
  };
  es.onmessage = (ev) => {
    const d = JSON.parse(ev.data);
    if (!S) return;
    const usbChanged = S.status.usb !== d.status.usb;
    const busyEnded = S.media.busy && !d.busy;
    const newUpdate = d.update && d.update.latest !== S.update?.latest;
    S.status = d.status; S.remotes = d.remotes; S.media.busy = d.busy; S.media.progress = d.progress; S.update = d.update;
    renderUpdateNotice();
    renderPairing(d.status.pairing);
    renderWorking();
    renderPrep();
    if (newUpdate && $('.view[data-view="settings"]').classList.contains("is-active")) loadUpd();
    if (d.status.volume !== undefined) S.settings.volume = d.status.volume;
    renderNow(); renderPads(); renderInputs(); renderSettings();
    if (usbChanged || busyEnded) { clearTimeout(refreshing); refreshing = setTimeout(load, 300); }
  };
}

$("#updBanner").addEventListener("click", () => {
  go("settings");
  openFold($("#updCard"));
  setTimeout(() => $("#updCard").scrollIntoView({ behavior: "smooth", block: "center" }), 450);
});

const start = (location.hash || "#live").slice(1);
if (["buttons", "usb", "settings", "about"].includes(start)) go(start);
window.addEventListener("hashchange", () => { const v = location.hash.slice(1); if (["live", "buttons", "usb", "settings", "about"].includes(v) && !$(`.view[data-view="${v}"]`).classList.contains("is-active")) go(v); });
load().then(connect);
