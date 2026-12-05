/* Langues de l'interface. Le français est la langue source : chaque texte
   sert de clé. "ui" : textes de la page ; "server" : messages envoyés par le
   lecteur, les parties variables étant notées {nom}. */
"use strict";

const I18N = /*JSON*/{
 "ui": {
  "Connexion au lecteur": "Connection to the player",
  "Les commandes reviennent dès que c'est terminé. La télécommande reste utilisable.": "Controls come back as soon as this is done. The remote keeps working.",
  "Analyse de la clé : {done} sur {total} fichiers": "Analysing the key: {done} of {total} files",
  "Retirer la vidéo stand alone": "Remove the stand-alone video",
  "Retirer la vidéo stand alone ? L'écran au logo la remplacera.": "Remove the stand-alone video? The logo screen will replace it.",
  "Recherche de la télécommande...": "Looking for the remote...",
  "Connexion...": "Connecting...",
  "Appairage incomplet : remettez la télécommande en mode appairage et réessayez": "Pairing incomplete: put the remote back in pairing mode and try again",
  "Mot de passe de l'administration": "Administration password",
  "Mot de passe actuel": "Current password",
  "Nouveau mot de passe (6 caractères minimum)": "New password (at least 6 characters)",
  "Confirmer le nouveau mot de passe": "Confirm the new password",
  "Enregistrer le mot de passe": "Save password",
  "Se déconnecter": "Sign out",
  "Supprimer le mot de passe": "Remove password",
  "Mot de passe": "Password",
  "L'administration de ce lecteur est protégée.": "The administration of this player is protected.",
  "Se connecter": "Sign in",
  "Démarrage dans {seconds} s": "Starting in {seconds} s",
  "Administration protégée par un mot de passe.": "Administration is password protected.",
  "Aucun mot de passe : toute personne connectée au réseau du lecteur peut l'administrer.": "No password: anyone connected to the player's network can administer it.",
  "Mot de passe enregistré": "Password saved",
  "Mot de passe supprimé": "Password removed",
  "Mot de passe : 6 caractères minimum": "Password: at least 6 characters",
  "Les deux saisies sont différentes": "The two entries do not match",
  "Supprimer le mot de passe de l'administration ?": "Remove the administration password?",
  "Voir le détail": "See details",
  "Mise à jour {version} disponible": "Update {version} available",
  "Ce que contient la mise à jour": "What is in this update",
  "Retour arrière et jeton GitHub": "Rollback and GitHub token",
  "Le jeton ne sert que si le lecteur suit un dépôt privé.": "The token is only needed if the player follows a private repository.",
  "Connexion": "Connecting",
  "Démarrage": "Starting up",
  "Retour à la vidéo stand alone": "Back to the stand-alone video",
  "Pause / lecture": "Pause / play",
  "Pause": "Pause",
  "Télécommande virtuelle": "Virtual remote",
  "Les boutons affectés, utilisables depuis ce téléphone. Les images restent affichées tant que vous appuyez.": "Your assigned buttons, usable from this phone. Pictures stay on screen as long as you press.",
  "Vidéo stand alone": "Stand-alone video",
  "Lue au démarrage en boucle à l'infini, avec un fondu au noir entre deux répétitions, et reprise à la fin de chaque vidéo lancée à la télécommande.": "Played at start-up in an endless loop, with a fade to black between repeats, and resumed after every video launched from the remote.",
  "Réglage en cours": "Current setup",
  "Quel bouton de la télécommande lance quoi.": "Which remote button launches what.",
  "Affecter la pause": "Assign pause",
  "Affecter le retour stand alone": "Assign back to stand-alone",
  "Clé USB": "USB key",
  "Relisez la clé pour voir les nouveaux fichiers.": "Re-read the key to see new files.",
  "Relire la clé": "Re-read key",
  "Nouveaux": "New",
  "Non affectés": "Unassigned",
  "Tous": "All",
  "Vidéos": "Videos",
  "Images": "Pictures",
  "Lecture": "Playback",
  "Fondu au noir entre deux vidéos": "Fade to black between videos",
  "À chaque changement : stand alone vers vidéo, vidéo vers vidéo, retour au stand alone, et entre deux répétitions du stand alone.": "On every change: stand-alone to video, video to video, back to stand-alone, and between stand-alone repeats.",
  "Pause à la fin d'une vidéo lancée": "Hold at the end of a launched video",
  "La dernière image reste affichée, puis fondu vers la vidéo stand alone.": "The last frame stays on screen, then fades to the stand-alone video.",
  "Volume": "Volume",
  "Couper le son de toutes les vidéos": "Mute all videos",
  "Chaque bouton peut aussi être muet individuellement.": "Each button can also be muted individually.",
  "Relancer la vidéo si on rappuie sur son bouton": "Restart the video when its button is pressed again",
  "Tant que le bouton est enfoncé": "While the button is held",
  "Un appui affiche, un appui masque": "Press to show, press to hide",
  "Le second mode sert aux télécommandes qui n'indiquent pas le relâchement du bouton.": "The second mode is for remotes that do not report button release.",
  "Mettre la vidéo en pause sous l'image": "Pause the video under the picture",
  "Télécommande Bluetooth": "Bluetooth remote",
  "Mettez la télécommande en mode appairage, puis recherchez.": "Put the remote in pairing mode, then search.",
  "Rechercher": "Search",
  "Wi-Fi du lecteur": "Player Wi-Fi",
  "Nom du réseau": "Network name",
  "Nouveau mot de passe (8 caractères minimum)": "New password (at least 8 characters)",
  "Laisser vide pour ne pas changer": "Leave empty to keep the current one",
  "2,4 GHz": "2.4 GHz",
  "Enregistrer le Wi-Fi": "Save Wi-Fi",
  "Mises à jour": "Updates",
  "Le lecteur interroge le dépôt GitHub. Il lui faut un accès à Internet : branchez un câble Ethernet le temps de la mise à jour.": "The player checks the GitHub repository. It needs Internet access: plug in an Ethernet cable for the update.",
  "Jeton GitHub en lecture seule": "Read-only GitHub token",
  "Enregistrer le jeton": "Save token",
  "Revenir à la version précédente": "Roll back to previous version",
  "Réglages avancés et diagnostic": "Advanced settings and diagnostics",
  "Décodage matériel (hwdec)": "Hardware decoding (hwdec)",
  "v4l2m2m (recommandé Pi 3)": "v4l2m2m (recommended for Pi 3)",
  "v4l2m2m-copy (saccade en 1080p)": "v4l2m2m-copy (stutters at 1080p)",
  "aucun (processeur)": "none (CPU)",
  "Sortie vidéo": "Video output",
  "gpu (fondus possibles)": "gpu (fades available)",
  "drm (sans fondu)": "drm (no fades)",
  "Méthode de fondu": "Fade method",
  "fondu au noir": "fade to black",
  "fondu par la luminosité": "brightness fade",
  "coupure franche": "hard cut",
  "Mode d'affichage forcé": "Forced display mode",
  "vide = mode de la TV, ex. 1920x1080@60": "empty = TV mode, e.g. 1920x1080@60",
  "Sortie audio": "Audio output",
  "Automatique": "Automatic",
  "Afficher le diagnostic": "Show diagnostics",
  "Redémarrer": "Restart",
  "Éteindre": "Shut down",
  "En direct": "Live",
  "Boutons": "Buttons",
  "Réglages": "Settings",
  "Affecter un bouton": "Assign a button",
  "Appuyez sur le bouton de la télécommande à utiliser.": "Press the remote button you want to use.",
  "Nom affiché (facultatif)": "Display name (optional)",
  "Couper le son de cette vidéo": "Mute this video",
  "Annuler": "Cancel",
  "Autre bouton": "Another button",
  "Enregistrer": "Save",
  "Vidéo": "Video",
  "Image tenue": "Held picture",
  "Retour stand alone": "Back to stand-alone",
  "En attente": "Waiting",
  "Stand alone en boucle": "Stand-alone loop",
  "Vidéo lancée": "Video launched",
  "Fin de vidéo": "End of video",
  "Erreur {code}": "Error {code}",
  "en pause": "paused",
  "Aucune vidéo": "No video",
  "Choisissez une vidéo stand alone": "Choose a stand-alone video",
  "Insérez une clé USB": "Insert a USB key",
  "Bouton {key}": "Button {key}",
  "Image affichée": "Picture shown",
  "Son coupé": "Muted",
  "Son actif": "Sound on",
  "Aucun bouton affecté pour l'instant. Rendez-vous dans l'onglet Clé USB pour affecter une vidéo ou une image à un bouton.": "No button assigned yet. Open the USB key tab to assign a video or a picture to a button.",
  "Image": "Picture",
  "muet": "muted",
  "Aucune vidéo stand alone": "No stand-alone video",
  "Dans l'onglet Clé USB, choisissez \"Stand alone\" sur la vidéo à diffuser en boucle.": "In the USB key tab, choose \"Stand alone\" on the video to loop.",
  "Choisir": "Choose",
  "Aucun bouton affecté. Commencez par affecter la pause et le retour stand alone, puis vos vidéos depuis l'onglet Clé USB.": "No button assigned. Start with pause and back to stand-alone, then your videos from the USB key tab.",
  "Fichier absent de la clé : {file}": "File missing from the key: {file}",
  "Action de lecture": "Playback action",
  "Retirer l'affectation": "Remove assignment",
  "Retirer l'affectation du bouton {key} ?": "Remove the assignment of button {key}?",
  "Affectation retirée": "Assignment removed",
  "Fluide": "Smooth",
  "À tester": "To be tested",
  "Lecture risquée": "May not play well",
  "Aucune clé USB détectée. Insérez-la dans le lecteur.": "No USB key detected. Plug it into the player.",
  "Lecture de la clé en cours...": "Reading the key...",
  "{n} vidéo": "{n} video",
  "{n} vidéos": "{n} videos",
  "{n} image": "{n} picture",
  "{n} images": "{n} pictures",
  "dont {n} nouveau fichier": "including {n} new file",
  "dont {n} nouveaux fichiers": "including {n} new files",
  "i/s": "fps",
  "Mo": "MB",
  "Nouveau": "New",
  "Aucune nouvelle vidéo depuis la dernière lecture.": "No new video since the last read.",
  "Aucune nouvelle image depuis la dernière lecture.": "No new picture since the last read.",
  "Aucune vidéo.": "No video.",
  "Aucune image.": "No picture.",
  "{n} nouveau fichier trouvé": "{n} new file found",
  "{n} nouveaux fichiers trouvés": "{n} new files found",
  "Aucun nouveau fichier": "No new file",
  "Vidéo stand alone définie": "Stand-alone video set",
  "Affecter une vidéo": "Assign a video",
  "Affecter une image": "Assign a picture",
  "Affecter : {action}": "Assign: {action}",
  "Affichée tant que le bouton est enfoncé": "Shown while the button is held",
  "Lue une fois, puis retour au stand alone": "Played once, then back to stand-alone",
  "Le bouton {key} est déjà affecté ({what}). Choisissez un autre bouton, ou retirez d'abord son affectation.": "Button {key} is already assigned ({what}). Choose another button, or remove its assignment first.",
  "Aucun bouton reçu. Vérifiez que la télécommande est connectée, puis réessayez.": "No button received. Check that the remote is connected, then try again.",
  "Bouton {key} affecté": "Button {key} assigned",
  "coupé à la télécommande": "muted from the remote",
  "Connectée": "Connected",
  "Appairée": "Paired",
  "Détectée": "Found",
  "Oublier": "Forget",
  "Appairer": "Pair",
  "Aucun appareil. Lancez une recherche avec la télécommande en mode appairage.": "No device. Search with the remote in pairing mode.",
  "Appairage...": "Pairing...",
  "Télécommande appairée": "Remote paired",
  "Appareil oublié": "Device forgotten",
  "Périphériques d'entrée actifs": "Active input devices",
  "Actif": "Active",
  "Aucune télécommande active. Appuyez sur un bouton pour la réveiller.": "No active remote. Press a button to wake it up.",
  "Le Wi-Fi du lecteur va redémarrer : ce téléphone sera déconnecté quelques secondes. Continuer ?": "The player Wi-Fi will restart: this phone will be disconnected for a few seconds. Continue?",
  "Éteindre le lecteur ? Il faudra le débrancher et le rebrancher pour le rallumer.": "Shut down the player? You will have to unplug it and plug it back to start it again.",
  "Redémarrer le lecteur ?": "Restart the player?",
  "Extinction en cours": "Shutting down",
  "Redémarrage en cours": "Restarting",
  "Installation en cours": "Installing",
  "Mise à jour installée": "Update installed",
  "Échec : retour à la version précédente": "Failed: rolled back to previous version",
  "Échec de la mise à jour": "Update failed",
  "Version en service : {version} - dépôt {repo}": "Running version: {version} - repository {repo}",
  "(enregistré)": "(saved)",
  "(aucun)": "(none)",
  "Nouvelle version": "New version",
  "Installer": "Install",
  "Le lecteur est à jour (dernière version publiée : {version}).": "The player is up to date (latest release: {version}).",
  "Installer {file} depuis la clé": "Install {file} from the key",
  "Installer la mise à jour ? La lecture sera interrompue quelques secondes. En cas d'échec, la version actuelle est remise en service automatiquement.": "Install the update? Playback will stop for a few seconds. If it fails, the current version is restored automatically.",
  "Mise à jour lancée": "Update started",
  "Jeton enregistré": "Token saved",
  "Revenir à la version précédente du lecteur ?": "Roll back to the previous player version?",
  "Retour arrière lancé": "Rollback started",
  "Connecté": "Connected",
  "Hors ligne": "Offline",
  "Navigation": "Navigation",
  "Langue de l'interface": "Interface language",
  "À propos": "About",
  "Le dispositif": "What it does",
  "Site du lecteur": "Player website",
  "Qui est Crystal Trois": "About Crystal Trois",
  "IA, data et automatisation : accompagnement des fonds, des comités de direction et des dirigeants, et outils conçus et mis en production.": "AI, data and automation: advising funds, executive committees and leaders, and building tools that run in production.",
  "Nos autres réalisations": "Our other projects",
  "Ces liens demandent un accès à Internet, que le Wi-Fi du lecteur ne fournit pas.": "These links need Internet access, which the player Wi-Fi does not provide.",
  "Une réalisation de Crystal Trois.": "Designed and built by Crystal Trois.",
  "Un lecteur vidéo autonome sur Raspberry Pi, relié à un téléviseur en HDMI : à l'écran, uniquement vos contenus.": "A self-contained video player on a Raspberry Pi, connected to a TV over HDMI: nothing on screen but your content.",
  "Une vidéo stand alone démarre à l'allumage et tourne en boucle, avec un fondu au noir.": "A stand-alone video starts at power-up and loops, with a fade to black.",
  "Chaque bouton de la télécommande lance une vidéo de la clé USB ou affiche une image tant qu'il est enfoncé.": "Each remote button launches a video from the USB key or shows a picture while it is held.",
  "Tout se règle depuis un téléphone ou un ordinateur, par le Wi-Fi du lecteur ou par le réseau local en Ethernet, sans application à installer.": "Everything is set up from a phone or a computer, over the player Wi-Fi or the local network over Ethernet, with no app to install.",
  "Un Minitel des années 80 transformé en terminal de conversation avec une IA.": "A 1980s French Minitel turned into an AI chat terminal.",
  "L'application iPhone qui annonce vos morceaux à la voix, comme à la radio dans les années 80.": "The iPhone app that announces your tracks out loud, like 1980s radio.",
  "Enregistrement et transcription par IA des réunions, conférences et entretiens.": "AI recording and transcription for meetings, conferences and interviews.",
  "Aide à la décision : un collège d'experts tenus par plusieurs IA débat de votre projet et remet un rapport.": "Decision support: a panel of experts played by several AIs debates your project and delivers a report."
 },
 "server": {
  "JSON invalide": "Invalid JSON",
  "Objet JSON attendu": "JSON object expected",
  "Aucune clé USB détectée": "No USB key detected",
  "Pas de vignette": "No thumbnail",
  "Aucun bouton reçu": "No button received",
  "Bouton invalide": "Invalid button",
  "Action invalide": "Invalid action",
  "Fichier introuvable sur la clé": "File not found on the key",
  "Ce bouton est déjà affecté ({what})": "This button is already assigned ({what})",
  "Ce bouton est déjà affecté": "This button is already assigned",
  "Bouton inconnu": "Unknown button",
  "Vidéo introuvable sur la clé": "Video not found on the key",
  "Action inconnue": "Unknown action",
  "Le hotspot redémarre : reconnectez-vous au nouveau réseau.": "The hotspot is restarting: reconnect to the new network.",
  "Mise à jour interrompue (coupure ou arrêt). Vérifiez la version en service ci-dessus ; vous pouvez relancer ou revenir à la version précédente.": "Update interrupted (power cut or shutdown). Check the running version above; you can retry or roll back.",
  "Une mise à jour est déjà en cours": "An update is already running",
  "Lancement impossible : {detail}": "Could not start: {detail}",
  "Archive introuvable sur la clé": "Archive not found on the key",
  "Valeur invalide pour {name}": "Invalid value for {name}",
  "Mode image invalide": "Invalid picture mode",
  "Méthode de fondu invalide": "Invalid fade method",
  "Adresse Bluetooth invalide": "Invalid Bluetooth address",
  "Nom de réseau invalide (1 à 32 caractères)": "Invalid network name (1 to 32 characters)",
  "Mot de passe Wi-Fi : 8 à 63 caractères": "Wi-Fi password: 8 to 63 characters",
  "Bande invalide": "Invalid band",
  "nmcli a échoué": "nmcli failed",
  "codec {codec} décodé par le processeur": "{codec} codec decoded by the CPU",
  "résolution {size} supérieure au 1080p": "{size} resolution above 1080p",
  "{fps} images/s en haute définition": "{fps} fps in high definition",
  "H.264 10 bits non accéléré": "10-bit H.264 not accelerated",
  "aucun flux vidéo": "no video stream",
  "Automatique": "Automatic",
  "Jeton GitHub invalide": "Invalid GitHub token",
  "Un appairage est déjà en cours": "A pairing is already in progress",
  "Mot de passe requis": "Password required",
  "Mot de passe incorrect": "Wrong password",
  "Trop d'essais : patientez une minute": "Too many attempts: wait a minute",
  "Mot de passe : 6 à 128 caractères": "Password: 6 to 128 characters",
  "Jeton GitHub refusé : corrigez-le ou effacez-le": "GitHub token rejected: fix it or clear it",
  "GitHub limite temporairement les demandes : réessayez plus tard": "GitHub is rate limiting requests: try again later",
  "Aucune version publiée, ou dépôt inaccessible": "No release published, or repository not reachable",
  "GitHub a répondu {code}": "GitHub answered {code}",
  "Pas d'accès à Internet (branchez un câble Ethernet sur le lecteur)": "No Internet access (plug an Ethernet cable into the player)",
  "archive dangereuse": "unsafe archive",
  "liens interdits dans l'archive": "links are not allowed in the archive",
  "archive invalide : dossier c3vp absent": "invalid archive: c3vp folder missing",
  "version introuvable dans l'archive": "version not found in the archive",
  "{command} a échoué : {detail}": "{command} failed: {detail}",
  "retour arrière demandé": "rollback requested",
  "Aucune version précédente disponible": "No previous version available",
  "Retour à la version précédente ({name}) : {reason}": "Rolling back to previous version ({name}): {reason}",
  "{reason} ; la version précédente ne répond pas non plus": "{reason}; the previous version does not respond either",
  "Version disponible : {latest} (en service : {current})": "Available version: {latest} (running: {current})",
  "Déjà à jour": "Already up to date",
  "Téléchargement depuis GitHub": "Downloading from GitHub",
  "archive introuvable": "archive not found",
  "Lecture de l'archive {name}": "Reading archive {name}",
  "la version {version} est déjà en service": "version {version} is already running",
  "Autotest de la version {version}": "Self-test of version {version}",
  "Mise à jour des composants système": "Updating system components",
  "Bascule vers la nouvelle version": "Switching to the new version",
  "Contrôle de santé": "Health check",
  "la nouvelle version ne répond pas après redémarrage": "the new version does not respond after restart",
  "Version {version} installée": "Version {version} installed",
  "Échec : {message}": "Failed: {message}"
 }
}/*FIN*/;

const LANG = (() => {
  let saved = null;
  try { saved = localStorage.getItem("c3vp-lang"); } catch { /* navigation privée */ }
  saved = new URLSearchParams(location.search).get("lang") || saved;
  if (saved === "fr" || saved === "en") return saved;
  return (navigator.language || "fr").toLowerCase().startsWith("fr") ? "fr" : "en";
})();

const fill = (s, vars) => s.replace(/\{(\w+)\}/g, (m, k) => (vars && k in vars ? vars[k] : m));

/** Texte de l'interface. */
function t(fr, vars) {
  return fill((LANG === "en" && I18N.ui[fr]) || fr, vars);
}

const SERVER_PATTERNS = Object.keys(I18N.server).filter((k) => k.includes("{"))
  .sort((a, b) => b.replace(/\{\w+\}/g, "").length - a.replace(/\{\w+\}/g, "").length)
  .map((key) => {
    const names = [];
    const source = key.split(/\{(\w+)\}/).map((part, i) => {
      if (i % 2) { names.push(part); return "([\\s\\S]*?)"; }
      return part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    }).join("");
    return { key, names, re: new RegExp("^" + source + "$") };
  });

/** Message envoyé par le lecteur (en français), traduit s'il est connu. */
function tr(msg) {
  if (LANG !== "en" || typeof msg !== "string" || !msg) return msg;
  const step = /^(\d\d:\d\d:\d\d )([\s\S]*)$/.exec(msg);     // journal de mise à jour
  if (step) return step[1] + tr(step[2]);
  if (Object.hasOwn(I18N.server, msg)) return I18N.server[msg];
  for (const p of SERVER_PATTERNS) {
    const m = p.re.exec(msg);
    if (m) return fill(I18N.server[p.key], Object.fromEntries(p.names.map((n, i) => [n, tr(m[i + 1])])));
  }
  return msg;
}

/* Traduction de la page telle qu'elle est écrite, et choix de la langue */
(() => {
  document.documentElement.lang = LANG;
  if (LANG === "en") {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const raw = node.nodeValue.trim();
      const text = raw.replace(/\s+/g, " ");
      if (Object.hasOwn(I18N.ui, text)) node.nodeValue = node.nodeValue.replace(raw, () => I18N.ui[text]);
    }
    for (const attr of ["title", "placeholder", "aria-label"]) {
      for (const el of document.querySelectorAll(`[${attr}]`)) el.setAttribute(attr, t(el.getAttribute(attr)));
    }
  }
  for (const button of document.querySelectorAll("[data-lang]")) {
    button.classList.toggle("is-on", button.dataset.lang === LANG);
    button.setAttribute("aria-pressed", String(button.dataset.lang === LANG));
    button.addEventListener("click", () => {
      if (button.dataset.lang === LANG) return;
      try { localStorage.setItem("c3vp-lang", button.dataset.lang); } catch { /* choix non retenu */ }
      const url = new URL(location.href);
      url.searchParams.set("lang", button.dataset.lang);
      location.replace(url);
    });
  }
})();
