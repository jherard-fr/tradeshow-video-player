/* Fiche A4 imprimable : quel bouton de la télécommande fait quoi */
"use strict";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const thumb = (p) => "/api/thumb?path=" + encodeURIComponent(p);
const base = (p) => (p || "").split("/").pop();

/* ---------- Boxput BPR1S Plus : position des boutons et codes envoyés ---------- */
const BOXPUT = [
  // identifiant, nom, x, y, symbole, codes Linux
  ["power", t("Marche / arrêt"), 254, 52, "power", [116]],
  ["mute", t("Muet"), 372, 52, "mute", [113]],
  ["menu", t("Menu (carré)"), 254, 104, "square", [127, 139]],
  ["home", t("Accueil (triangle)"), 313, 104, "triangle", [172, 102]],
  ["voice", t("Voix (rond bleu)"), 372, 104, "circle", [217, 582]],
  ["up", t("Flèche haut"), 313, 167, "up", [103]],
  ["left", t("Flèche gauche"), 258, 222, "left", [105]],
  ["ok", t("OK (centre)"), 313, 222, "ok", [272, 28, 96, 164, 207, 352, 353]],
  ["right", t("Flèche droite"), 368, 222, "right", [106]],
  ["down", t("Flèche bas"), 313, 277, "down", [108]],
  ["delete", t("Effacer"), 254, 337, "delete", [14, 111]],
  ["mouse", t("Souris"), 313, 337, "mouse", []],
  ["back", t("Retour"), 372, 337, "back", [158, 1]],
  ["volm", t("Volume moins"), 274, 391, "volm", [114]],
  ["volp", t("Volume plus"), 352, 391, "volp", [115]],
].map(([id, name, x, y, icon, codes], order) => ({ id, name, x, y, icon, codes, order }));
const buttonFor = (code) => BOXPUT.find((b) => b.codes.includes(code));

/* Fonctions assurées d'office tant que le bouton n'est pas affecté */
const BUILTIN = [
  ["ok", t("Pause et reprise")],
  ["delete", t("Retour au début de la vidéo en boucle")],
  ["volp", t("Monter le son")],
  ["volm", t("Baisser le son")],
  ["mute", t("Couper et remettre le son")],
];

const line = (d) => `<path d="${d}" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>`;
const SPEAKER = '<path d="M-10 -4h5l7-6v20l-7-6h-5z" fill="currentColor"/>';
const GLYPH = {
  power: line("M-6 -7a10 10 0 1 0 12 0M0 -11v10"),
  mute: SPEAKER + line("M6 -4l7 8M13 -4l-7 8"),
  square: line("M-8 -8h16v16h-16z"),
  triangle: line("M0 -9 10 8H-10z"),
  circle: '<circle r="9" fill="none" stroke="#2aa9e0" stroke-width="2.8"/>',
  up: line("M-7 4 0 -4l7 8"), down: line("M-7 -4 0 4l7-8"), left: line("M4 -7 -4 0l8 7"), right: line("M-4 -7 4 0l-8 7"),
  ok: '<text y="5" text-anchor="middle" font-size="15" font-weight="700" fill="currentColor">OK</text>',
  delete: line("M-12 0l6-7h17v14h-17zM-1 -3.5l7 7M6 -3.5l-7 7"),
  mouse: '<path d="M-6 -10 8 2H1l4 8-4 2-4-8-4 4z" fill="#2aa9e0"/>',
  back: line("M-5 -9l-6 6 6 6M-11 -3h14a6.5 6.5 0 0 1 0 13h-8"),
  volm: SPEAKER + line("M7 0h8"),
  volp: SPEAKER + line("M7 0h8M11 -4v8"),
};
/** Petit dessin d'un bouton, pour les listes. */
const badge = (b) => `<svg viewBox="-20 -20 40 40" aria-hidden="true" style="color:#fff"><circle r="19" fill="${b.id === "power" ? "#d8503f" : "#23282b"}"/>${GLYPH[b.icon]}</svg>`;

function remoteSvg(numbers, builtins) {
  const mark = (b) => numbers.has(b.id) ? 'stroke="#17b076" stroke-width="5"'
    : builtins.has(b.id) ? 'stroke="#e8eee9" stroke-width="2" stroke-dasharray="4 4"' : 'stroke="#111416" stroke-width="2"';
  const shapes = BOXPUT.map((b) => {
    const fill = b.id === "power" ? "#d8503f" : "#1b1f22";
    let shape;
    if (["up", "down", "left", "right"].includes(b.id)) shape = `<circle cx="${b.x}" cy="${b.y}" r="15" fill="#2b3135" ${mark(b)}/>`;
    else if (b.id === "ok") shape = `<circle cx="${b.x}" cy="${b.y}" r="35" fill="#5c6266" ${mark(b)}/>`;
    else if (b.id === "volm" || b.id === "volp") shape = `<rect x="${b.x - 38}" y="${b.y - 18}" width="76" height="36" rx="18" fill="${fill}" ${mark(b)}/>`;
    else shape = `<circle cx="${b.x}" cy="${b.y}" r="21" fill="${fill}" ${mark(b)}/>`;
    return `${shape}<g transform="translate(${b.x} ${b.y})" color="#fff">${GLYPH[b.icon]}</g>`;
  }).join("");
  const tags = BOXPUT.filter((b) => numbers.has(b.id)).map((b) => {
    const dx = b.id === "ok" ? 27 : b.id.startsWith("vol") ? 34 : 18;
    const dy = b.id === "ok" ? -27 : -17;
    return `<g transform="translate(${b.x + dx} ${b.y + dy})"><circle r="12" fill="#17b076" stroke="#fff" stroke-width="2.5"/><text y="4.8" text-anchor="middle" font-size="13.5" font-weight="700" fill="#fff">${numbers.get(b.id)}</text></g>`;
  }).join("");
  return `<svg viewBox="206 8 214 536" role="img" aria-label="BOXPUT BPR1S Plus">
    <rect x="218" y="16" width="190" height="520" rx="42" fill="#3a4044"/>
    <circle cx="313" cy="42" r="3" fill="#0d0f10"/><circle cx="313" cy="62" r="3.5" fill="#0d0f10"/>
    <circle cx="313" cy="222" r="74" fill="#1b1f22"/>
    <rect x="234" y="373" width="158" height="36" rx="18" fill="#1b1f22"/>
    ${shapes}${tags}
    <text x="313" y="500" text-anchor="middle" font-size="21" font-weight="700" letter-spacing="2" fill="#aeb8b2">BOXPUT</text>
  </svg>`;
}

/* ---------- contenu de la fiche ---------- */
function describe(b, settings) {
  const kind = {
    video: t("Lance la vidéo"),
    image: settings.image_mode === "toggle" ? t("Image : un appui affiche, un appui masque") : t("Image affichée tant que le bouton est enfoncé"),
    pause: t("Pause et reprise"),
    home: t("Retour au début de la vidéo en boucle"),
  }[b.action];
  const name = b.target ? base(b.target).replace(/\.[^.]+$/, "") : "";
  const title = b.action === "pause" || b.action === "home" ? kind : (b.label || name);
  const notes = [];
  if (b.target) notes.push(kind);
  if (b.action === "video" && (b.mute || settings.mute_all)) notes.push(t("sans le son"));
  if (b.missing) notes.push(t("fichier absent de la clé"));
  return { title, notes: notes.join(" - "), file: b.target ? base(b.target) : "" };
}

let state = null;

function render() {
  const withRemote = $("#showRemote").checked;
  const order = (b) => buttonFor(b.key_code)?.order ?? 100 + b.key_code;
  const bindings = [...state.bindings].sort((a, b) => order(a) - order(b));
  const numbers = new Map();
  bindings.forEach((b, i) => { const k = buttonFor(b.key_code); if (withRemote && k) numbers.set(k.id, i + 1); });
  const used = new Set(bindings.map((b) => buttonFor(b.key_code)?.id).filter(Boolean));
  const builtins = BUILTIN.filter(([id]) => !used.has(id));

  const sa = state.standalone;
  $("#loop").hidden = !sa;
  if (sa) {
    $("#loop").innerHTML = `<img class="thumb" src="${esc(thumb(sa.path))}" alt="">
      <div class="text"><small>${esc(t("Vidéo en boucle, sans appuyer sur rien"))}</small><b>${esc(base(sa.path).replace(/\.[^.]+$/, ""))}</b><small>${esc(base(sa.path))}</small></div>`;
  }
  $("#list").innerHTML = bindings.length ? bindings.map((b, i) => {
    const d = describe(b, state.settings);
    const k = withRemote ? buttonFor(b.key_code) : null;
    const picture = b.target && !b.missing ? `<img class="thumb" src="${esc(thumb(b.target))}" alt="">`
      : `<div class="thumb thumb--icon">${b.action === "pause" ? "II" : b.action === "home" ? "&#8634;" : "?"}</div>`;
    const key = k ? `${badge(k)}<span>${esc(k.name)}</span>`
      : `<span class="cap">${esc((b.key_name || "").replace(/^KEY_|^BTN_/, "").replace(/_/g, " ") || "#" + b.key_code)}</span>`;
    return `<li class="item"><span class="num">${i + 1}</span>${picture}<div class="text"><b>${esc(d.title)}</b>${d.file ? `<small>${esc(d.file)}</small>` : ""}<small>${esc(d.notes)}</small></div><div class="key">${key}</div></li>`;
  }).join("") : `<li class="empty">${esc(t("Aucun bouton affecté pour l'instant."))}</li>`;

  $("#builtin").hidden = !withRemote || !builtins.length;
  $("#builtinList").innerHTML = builtins.map(([id, what]) => {
    const k = BOXPUT.find((b) => b.id === id);
    return `<li>${badge(k)}<span><b>${esc(k.name)}</b><br>${esc(what)}</span></li>`;
  }).join("");
  $("#remote").hidden = !withRemote;
  $("#cols").classList.toggle("with-remote", withRemote);
  $("#remote").innerHTML = withRemote ? remoteSvg(numbers, new Set(builtins.map(([id]) => id))) : "";
  fit();
}

/** La fiche garde ses proportions A4 sur un petit écran. */
function fit() {
  const sheet = $("#sheet");
  sheet.style.zoom = Math.min(1, (document.documentElement.clientWidth - 40) / 718).toFixed(3);
}

/** Une Boxput connectée, ou endormie mais reconnaissable à ses boutons. */
function looksLikeBoxput(s) {
  if ((s.remotes || []).some((r) => /boxput|bpr1/i.test(r.name))) return true;
  const external = (s.remotes || []).some((r) => !/hdmi/i.test(r.name));
  return !external && s.bindings.length > 0 && s.bindings.every((b) => buttonFor(b.key_code));
}

async function start() {
  const r = await fetch("/api/state");
  if (r.status === 401) { location.href = "/"; return; }
  state = await r.json();
  $("#when").textContent = t("État du {date}", { date: new Date().toLocaleDateString(LANG === "en" ? "en-GB" : "fr-FR", { day: "numeric", month: "long", year: "numeric" }) });
  $("#showRemote").checked = looksLikeBoxput(state);
  render();
  await Promise.all([...document.images].map((i) => i.decode().catch(() => { i.style.visibility = "hidden"; })));
  $("#print").disabled = false;
}

$("#showRemote").addEventListener("change", render);
$("#print").addEventListener("click", () => window.print());
window.addEventListener("resize", fit);
start().catch(() => { $("#list").innerHTML = `<li class="empty">${esc(t("Le lecteur ne répond pas : rechargez la page."))}</li>`; });
