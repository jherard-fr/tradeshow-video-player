# Tradeshow Video Player

*[English version](README.md)*

Un lecteur vidéo autonome pour salons, musées, halls d'accueil, expositions et vitrines : un Raspberry Pi branché en HDMI sur un téléviseur, piloté par une télécommande, réglé depuis un téléphone. Ni cloud, ni compte, ni abonnement, et **rien d'autre à l'écran que vos contenus**.

Une réalisation de [Crystal Trois](https://crystal-trois.com) - [video-player.crystal-trois.com](https://video-player.crystal-trois.com)

![La boucle sur le téléviseur, et l'interface au téléphone : en direct et clé USB](docs/overview-fr.jpg)

## Fonctions

- Une **vidéo stand alone** démarre à l'allumage et tourne en boucle à l'infini, avec un fondu au noir entre deux répétitions.
- Chaque **bouton de la télécommande** peut lancer une vidéo. À la fin, courte pause sur la dernière image, puis fondu et retour à la boucle.
- Un bouton peut afficher une **image de la clé USB tant qu'il est enfoncé**.
- **[Envoi de fichiers depuis un téléphone](#envoi-de-fichiers-depuis-un-téléphone)** : pas de clé USB sous la main ? Envoyez vidéos et images sur la carte SD du lecteur depuis l'interface web ; un envoi interrompu reprend là où il s'était arrêté.
- **[Configurations enregistrées](#configurations-enregistrées)** : la vidéo stand alone, les boutons, les réglages de lecture et l'orientation de l'écran, gardés sous le nom de votre choix et rappelés d'un appui (une configuration par salon, par exemple).
- **Son réglable à la télécommande** : volume plus, volume moins et son coupé, sans passer par l'interface. Pause et retour à la boucle aussi.
- Durée du fondu et pause de fin réglables ; son coupé global ou par vidéo.
- **[Écran en portrait](#écran-en-portrait)** : les vidéos et les images se copient telles quelles, le lecteur les pivote lui-même.
- **[Fiche des boutons à imprimer](#fiche-des-boutons-à-imprimer)** : une page A4 avec les miniatures, les titres et le dessin de la télécommande, enregistrable en PDF depuis un téléphone.
- **[Détection automatique de la connexion](#détection-automatique-de-la-connexion)** : la TV indique seule quoi faire selon qu'un téléphone ou un câble réseau est branché.
- **[Installation simplifiée](#installation-simplifiée)** : une image de carte SD prête à l'emploi, sans ligne de commande.
- Administration web (français et anglais) depuis un téléphone par le **Wi-Fi du lecteur** (en scannant le QR code affiché sur la TV, ou à l'adresse http://10.42.0.1), ou depuis **tout appareil du réseau local** quand le lecteur est relié par un **câble Ethernet**.
- **[Mise à jour en un clic](#mises-à-jour)** : quand le lecteur est relié par un câble Ethernet, l'interface annonce la dernière version publiée sur GitHub, montre son contenu et l'installe d'un seul appui, avec autotest, contrôle de santé et **retour arrière automatique**.
- À l'allumage, et tant qu'il n'y a pas de vidéo stand alone ou de clé USB, l'écran montre le logo, un QR code et **l'adresse IP du lecteur** ; à l'allumage, un compte à rebours de 15 secondes précède la vidéo.
- **Mot de passe d'administration** facultatif, créé dans l'interface web.

## Sommaire

1. [Installation simplifiée](#installation-simplifiée)
2. [Détection automatique de la connexion](#détection-automatique-de-la-connexion)
3. [Écran en portrait](#écran-en-portrait)
4. [Fiche des boutons à imprimer](#fiche-des-boutons-à-imprimer)
5. [Configurations enregistrées](#configurations-enregistrées)
6. [Envoi de fichiers depuis un téléphone](#envoi-de-fichiers-depuis-un-téléphone)
7. [Matériel](#matériel)
8. [Modèles de Raspberry Pi compatibles](#modèles-de-raspberry-pi-compatibles)
9. [Télécommande](#télécommande)
10. [Installation](#installation)
11. [Notice d'utilisation](#notice-dutilisation)
12. [Formats de vidéos et d'images](#formats-de-vidéos-et-dimages)
13. [Mises à jour](#mises-à-jour)
14. [Sécurité](#sécurité)
15. [Dépannage](#dépannage)
16. [Développement et licence](#développement-et-licence)

## Installation simplifiée

Pour un lecteur neuf, aucune ligne de commande : une **image de carte SD prête à l'emploi** est construite et jointe à chaque [version publiée](https://github.com/jherard-fr/tradeshow-video-player/releases).

1. Télécharger l'image et l'écrire sur la carte avec Raspberry Pi Imager.
2. Mettre la carte dans le Pi, brancher la TV et l'alimentation.
3. Avec un téléphone, scanner le QR code affiché sur la TV, puis celui qui le remplace.

Aucun réseau ni compte n'est nécessaire. Le détail, et les autres méthodes, sont dans la rubrique [Installation](#installation).

## Détection automatique de la connexion

Tant qu'aucune vidéo stand alone n'est choisie, le lecteur surveille ses connexions toutes les quelques secondes et **change seul l'écran de la TV** pour montrer la bonne marche à suivre, sans redémarrage ni réglage :

| Situation détectée | Ce que montre la TV |
|---|---|
| Ni câble ni téléphone | Le QR code du **Wi-Fi du lecteur**, le nom du réseau et son mot de passe, et le rappel qu'un câble Ethernet convient aussi |
| Un téléphone a rejoint le Wi-Fi du lecteur | Le QR code qui ouvre la **page de réglage** |
| Un câble réseau est branché | « Network cable detected », avec le QR code et **l'adresse IP** à ouvrir depuis un appareil du même réseau |
| Câble débranché | Retour, en quelques secondes, à l'écran qui convient |

Une fois le lecteur réglé, l'écran au logo n'affiche plus le mot de passe : seulement l'adresse de l'administration. L'appairage d'une télécommande Bluetooth est lui aussi raconté à l'écran, étape par étape. Les textes affichés sur la TV sont en anglais.

## Écran en portrait

Le lecteur fonctionne avec un téléviseur ou un écran posé à la verticale. Les vidéos et les images se copient **telles quelles** sur la clé USB, sans les retoucher.

### Mise en route

1. Dans *Réglages > Orientation de l'écran*, choisir le sens dans lequel l'écran est tourné.
2. La TV affiche une **mire** : une flèche et le mot TOP. L'administration demande de confirmer qu'elle est à l'endroit ; sinon, essayer l'autre sens ou revenir en paysage.
3. Après la confirmation seulement, la préparation des vidéos commence. La laisser se terminer.

### Ce que fait le lecteur

Le Pi 3B+ ne sait pas tourner sa sortie vidéo d'un quart de tour. Le logo, les QR codes, le compte à rebours, les images et l'adresse IP sont composés directement pivotés. Pour les vidéos, le Pi fabrique **une copie pivotée de chaque vidéo affectée** (boucle stand alone et boutons), puis lit cette copie de façon fluide.

### Temps d'attente

Repères mesurés sur un Pi 3B+ :

| Vidéo d'origine | Durée de préparation | Pour une minute de vidéo |
|---|---|---|
| Portrait 1080p (1080 x 1920) | environ 3,5 fois sa durée | environ 3 min 30 |
| Paysage 1080p (affichée réduite, avec bandes noires) | environ 2 fois sa durée | environ 2 min |
| Portrait 720p ou moins | environ sa durée, souvent moins pour les petits formats | environ 1 min ou moins |

Une vidéo d'une heure en portrait 1080p demande donc environ **3 h 30** : à préparer avant le salon, pas le matin même. Cela n'a lieu **qu'une fois par vidéo** : la copie est conservée et reprise immédiatement ensuite. Une vidéo remplacée sur la clé, ou un changement de sens, relance une préparation.

### Pendant la préparation

- Le lecteur est **indisponible** : télécommande et réglages attendent la fin. On peut annuler en revenant en paysage.
- La TV et l'administration montrent la **progression par vidéo et au global**, la charge du processeur et la température. Sur un Pi 3B+, la jauge passe à l'orange vers 60 °C : le processeur ralentit un peu, sans danger. Un dissipateur ou un ventilateur aide pour les longues préparations.
- Une erreur ou un blocage (3 minutes sans avancer) donne un **rapport**, affiché 10 secondes sur la TV et gardé dans l'administration jusqu'à ce que vous l'acquittiez.

### La clé USB

Les copies sont rangées sur la clé, dans le dossier caché `.c3vp-portrait`, et la suivent d'un lecteur à l'autre. **Vos fichiers ne sont jamais modifiés.** L'écriture n'est ouverte que pendant la préparation : **ne pas retirer la clé à ce moment-là**. Prévoir environ 1,2 Mo par seconde de vidéo plein écran. Sur une clé FAT32, un fichier ne peut pas dépasser 4 Go, soit environ 55 minutes de vidéo portrait plein écran : choisir exFAT au-delà. Si la clé est pleine, protégée en écriture ou la copie trop grosse pour elle, la carte SD prend le relais.

### Si l'écran sait pivoter l'image lui-même

Certains écrans, souvent professionnels, offrent une rotation intégrée. C'est la voie **sans aucune attente**, à une condition : laisser le lecteur en *Paysage* et disposer sur l'écran d'une rotation **avec agrandissement** (zoom ou remplissage). Le Pi envoie en effet une image 16:9 dans laquelle une vidéo portrait n'occupe que la bande centrale : sans agrandissement, elle apparaît toute petite.

En contrepartie, la définition utile tombe à environ 608 x 1080, et tout ce qui occupe la largeur (écrans au logo et leurs QR codes, vidéos et images paysage) est rogné : faire les réglages du lecteur avant d'activer le zoom. Cette voie n'a pas été essayée sur le matériel ; le mode portrait du lecteur reste celui qui garde la pleine définition.

## Fiche des boutons à imprimer

Pour que l'équipe d'un stand sache quel bouton lance quoi, le lecteur compose **une fiche A4** à partir des affectations du moment : onglet **Boutons > Fiche A4 à imprimer**.

On y trouve :

- la vidéo qui tourne en boucle ;
- pour chaque bouton affecté : un numéro, la **miniature** de la vidéo ou de l'image, son **titre** (le nom saisi à l'affectation, sinon celui du fichier) et le **bouton** à utiliser ;
- avec la télécommande **Boxput BPR1S Plus**, le **dessin de la télécommande**, les mêmes numéros posés sur les touches, car certains symboles (carré, triangle) ne parlent pas d'eux-mêmes ;
- les fonctions d'origine encore disponibles (pause, retour à la boucle, volume, muet), entourées en pointillés sur le dessin.

Le dessin s'affiche automatiquement avec une Boxput et peut être masqué par une case à cocher. Avec une autre télécommande, la fiche donne le nom de chaque touche tel que le lecteur le reçoit.

### Imprimer ou enregistrer en PDF

Aucun PC ni accès à Internet n'est nécessaire : le Pi sert la page, et le téléphone, la tablette ou l'ordinateur qui la consulte fabrique le PDF.

1. Ouvrir la fiche depuis l'administration.
2. Toucher **Imprimer ou enregistrer en PDF**.
3. Choisir une imprimante, ou *Enregistrer au format PDF* (sur iPhone, partager depuis l'aperçu d'impression).

Si le bouton reste sans effet dans la petite fenêtre qui s'ouvre à la connexion au Wi-Fi du lecteur, ouvrir **http://10.42.0.1** dans le navigateur habituel. La mise en page sur une feuille A4 a été vérifiée avec huit boutons sous Chrome sur ordinateur ; l'impression depuis un téléphone reste à confirmer. Penser à réimprimer la fiche après un changement d'affectation.

## Configurations enregistrées

Un même lecteur sert souvent à plusieurs événements : un salon avec sa boucle et ses six boutons, un autre avec d'autres vidéos et un écran posé en portrait. Plutôt que de tout réaffecter à chaque fois, le réglage du moment s'enregistre sous un nom, puis se rappelle d'un appui : onglet **Boutons > Configurations enregistrées**.

### Ce qu'une configuration contient

| Repris | Non repris |
|---|---|
| La **vidéo stand alone** et son son coupé | Les réglages matériels (décodage vidéo, sortie audio, mode d'affichage de la TV, méthode de fondu) |
| Toutes les **affectations des boutons** : vidéo ou image, nom affiché, son coupé, pause et retour | Le Wi-Fi du lecteur, le mot de passe, les télécommandes appairées |
| Les **réglages de lecture** : fondu, pause de fin, volume, son coupé global, relance par le même bouton, mode et pause des images | Les fichiers eux-mêmes, qui restent sur la clé USB ou la carte SD |
| L'**orientation de l'écran** (paysage ou portrait, et son sens) | |

Les configurations sont gardées sur la carte SD du lecteur, pas sur la clé : elles survivent à un changement de clé et à une mise à jour. Jusqu'à 30 configurations, de 60 caractères de nom au plus.

### Enregistrer, rappeler, supprimer

1. Régler le lecteur comme d'habitude (stand alone, boutons, réglages).
2. Saisir un nom, par exemple *Salon de Lyon*, puis **Enregistrer le réglage en cours**. Un nom déjà utilisé remplace l'ancienne configuration, après confirmation.
3. Pour revenir à une configuration : **Rappeler** dans la liste. Le lecteur demande confirmation, et prévient si le réglage en cours n'est enregistré nulle part, puis repart sur la vidéo stand alone de la configuration.

La configuration identique au réglage du moment porte la mention **En cours**. Dès qu'on modifie un bouton ou un réglage, la mention disparaît : penser à enregistrer de nouveau pour garder la modification.

### Fichiers absents et écran en portrait

- Une configuration désigne les fichiers par leur chemin sur la clé. Si certains manquent sur la clé branchée, le rappel se fait quand même : l'interface indique combien de fichiers sont absents, et les boutons concernés sont signalés comme d'habitude. Ranger chaque événement dans son propre dossier de la clé permet de garder tous les salons sur une seule clé.
- Si la configuration change le sens de l'écran, la TV affiche d'abord la **mire** à confirmer, comme depuis les réglages. Les copies portrait déjà fabriquées sont gardées sur la clé (dossier `.c3vp-portrait`) et **reprises sans nouvelle préparation**. Seules les vidéos jamais préparées dans ce sens, ou remplacées depuis, sont converties. Le lecteur n'efface d'anciennes copies que lorsque la place manque pour en fabriquer de nouvelles.
- Pendant une préparation portrait ou tant que la mire attend sa confirmation, on ne peut pas rappeler de configuration, comme pour les autres réglages : attendre la fin, ou revenir en paysage.

## Envoi de fichiers depuis un téléphone

La clé USB n'est plus le seul chemin : vidéos et images peuvent être **envoyées sur la carte SD du lecteur** depuis l'interface web, depuis un téléphone ou un ordinateur. **Onglet Fichiers > Envoyer des fichiers**, puis choisir un ou plusieurs fichiers.

- Les fichiers envoyés s'ajoutent à ceux de la clé, avec un repère **Carte SD**. Ils s'utilisent exactement de la même façon : vidéo stand alone, boutons, configurations enregistrées, écran en portrait. Ils sont lus **sans aucune clé branchée**.
- L'envoi se fait par morceaux : si le téléphone se met en veille ou si le Wi-Fi décroche, il **reprend là où il s'était arrêté** dès que la connexion revient. Gardez la page ouverte et l'écran allumé jusqu'à la fin.
- Comptez de l'ordre de **3 à 5 minutes par Go** sur le Wi-Fi du lecteur, environ **1 minute par Go** avec un câble Ethernet (estimations, à confirmer sur le matériel). Le temps restant est affiché pour chaque fichier.
- Avant l'envoi, le lecteur vérifie la place : il garde toujours 1 Go libre sur la carte pour le système, les mises à jour et les copies portrait. Une carte de 16 Go ou plus est conseillée pour y garder des vidéos.
- Un fichier du même nom n'est remplacé qu'après confirmation. Les formats acceptés sont ceux de [Formats de vidéos et d'images](#formats-de-vidéos-et-dimages).
- **Rien n'est jamais effacé automatiquement** : les fichiers envoyés restent disponibles pour toutes les configurations enregistrées.

Les copies portrait des vidéos envoyées sur la carte restent sur la carte, même quand une clé est branchée.

### Place disponible et suppression

En haut de l'onglet **Fichiers**, une jauge par support (**carte SD** et **clé USB**) montre la place utilisée et la place libre, dont la part prise par les copies portrait. Quand la place devient juste, un avertissement s'affiche, et un envoi qui ne tient pas ouvre directement la liste ci-dessous.

**Libérer de la place** liste les fichiers du plus gros au plus petit, avec leur support et leur usage :

- **Configuration actuelle** : le fichier sert à la vidéo stand alone ou à un bouton. Sa suppression demande une confirmation renforcée, et les boutons concernés sont ensuite signalés en rouge (rien n'est retiré de la configuration).
- **Utilisé par : …** : le nom des configurations enregistrées qui s'en servent.
- **Inutilisé** : aucune configuration de ce lecteur ne s'en sert. Sur la clé, la mention devient « non utilisé sur ce lecteur », car la clé peut servir à un autre lecteur.

Chaque suppression est confirmée et définitive. Les copies portrait du fichier sont supprimées avec lui. Pour un fichier de la clé, le lecteur la rouvre en écriture le temps de la suppression, puis la repasse en lecture seule.

## Matériel

| Élément | Recommandation |
|---|---|
| Carte | Raspberry Pi 3B+ (voir ci-dessous) |
| Alimentation | Bloc officiel 5,1 V 2,5 A pour un Pi 3B+. Une alimentation faible provoque des saccades. |
| Carte microSD | 8 Go minimum avec l'image prête à l'emploi, 16 Go ou plus conseillés (copies en portrait, mises à jour, fichiers envoyés depuis un téléphone), classe A1 |
| Clé USB | FAT32, exFAT ou NTFS. Montée en lecture seule ; seul le mode portrait y écrit, pendant la préparation, dans un dossier caché. |
| Téléviseur ou écran | Entrée HDMI (le son passe par le HDMI) |
| Télécommande | Bluetooth HID (voir ci-dessous) |
| Câble Ethernet | Pour les mises à jour en ligne et les méthodes d'installation avancées (inutile avec l'image prête à l'emploi ; le Wi-Fi sert au hotspot) |

## Modèles de Raspberry Pi compatibles

L'image d'installation est Raspberry Pi OS Lite **64 bits**. Seul le 3B+ a été essayé sur le matériel ; les autres lignes sont des pronostics.

| Modèle | État | Remarques |
|---|---|---|
| **3B+** | **Validé, recommandé** | H.264 jusqu'au 1080p30, décodé en matériel |
| 3B | Devrait fonctionner, non essayé | Même puce vidéo, un peu moins rapide |
| 3A+ | Devrait fonctionner, non essayé | 512 Mo de mémoire, pas de prise Ethernet (adaptateur USB) |
| Zero 2 W | Probable, non essayé | 512 Mo, mini HDMI, pas de prise Ethernet |
| 4B, 400, CM4 | Bon candidat, non essayé | La sortie son suit la prise HDMI branchée. Le décodage matériel HEVC n'est pas exploité. |
| 5 | Incertain | Pas de décodeur matériel H.264 ; réglages vidéo probablement à adapter |
| 1, 2, Zero, Zero W | Non pris en charge | Trop anciens ou trop faibles |

Si vous essayez un autre modèle, ouvrez une « issue » avec le résultat.

## Télécommande

### Modèle validé : BOXPUT BPR1S Plus, en Bluetooth

Essayée sur un Pi 3B+, Wi-Fi du lecteur actif : **en Bluetooth, tous les appuis passent**. Avec son récepteur USB 2,4 GHz, environ la moitié des signaux se perdaient : ne pas le brancher.

Appairage : récepteur débranché, maintenir **OK + Retour** jusqu'au clignotement, puis dans l'interface *Réglages > Télécommande Bluetooth*, lancer la recherche et choisir `BOXPUT | BPR1S`.

Après une mise sous tension, **le premier appui ne fait que réveiller la télécommande** : le suivant agit.

### Caractéristiques à retenir pour en choisir une autre

Tout ce que Linux voit comme un clavier peut convenir : chaque bouton est appris depuis l'interface.

| Critère | Pourquoi |
|---|---|
| **Bluetooth HID** (classique ou basse consommation) | Le protocole renvoie les signaux perdus. Les récepteurs USB 2,4 GHz sont de qualité très variable. |
| Annoncée compatible **Linux** ou **Android TV** | Même protocole HID |
| Signale **l'appui et le relâchement** | Nécessaire pour l'image tenue. Sinon, réglage « un appui affiche, un appui masque ». |
| Assez de **boutons distincts** | Un par vidéo ou image, plus pause et retour |
| **Flèches avec bouton central OK** | Le centre met en pause sans réglage |
| Touche **effacement** | Relance la boucle sans réglage |
| **Volume plus, moins et muet** | Pris en compte sans réglage |
| **Pas seulement infrarouge** | L'infrarouge demande un récepteur en plus |

Une télécommande 2,4 GHz à récepteur USB, ou celle du téléviseur par HDMI-CEC (si le téléviseur transmet les touches), peuvent aussi fonctionner.

Pour vérifier un modèle sur le Pi : `sudo apt install evtest && sudo evtest`, choisir la télécommande et appuyer. Chaque touche doit afficher `value 1` à l'appui et `value 0` au relâchement.

## Installation

### Il vous faut

Un Raspberry Pi, une carte microSD (8 Go ou plus avec l'image prête à l'emploi), un ordinateur avec lecteur SD, un téléviseur HDMI, une clé USB avec vos vidéos, une télécommande.

### La méthode simple : image de carte SD prête à l'emploi

Aucune ligne de commande, aucune clé SSH, aucun réseau nécessaire.

> **État :** l'image est reconstruite et testée automatiquement à chaque version. Un premier démarrage sur un Pi a été essayé avec la 0.4.0, dont les défauts constatés ont été corrigés ; celui des versions récentes reste à confirmer. Vos retours sont bienvenus.

1. Télécharger `tradeshow-video-player-X.Y.Z.img.xz` sur la [page des versions](https://github.com/jherard-fr/tradeshow-video-player/releases) (environ 1 Go). Un fichier `.sha256` permet de vérifier le téléchargement.
2. Ouvrir [Raspberry Pi Imager](https://www.raspberrypi.com/software/), choisir le modèle de Pi, puis **Utiliser une image personnalisée**, sélectionner le fichier et la carte. Si Imager propose la **personnalisation du système, répondre non**.
3. Mettre la carte dans le Pi, brancher la TV et l'alimentation. Le premier démarrage prend quelques minutes et le Pi peut redémarrer seul.
4. La TV affiche le logo, le **nom du Wi-Fi du lecteur, son mot de passe et un QR code**. Le scanner avec le téléphone pour rejoindre le réseau ; quelques secondes plus tard, la TV affiche un second code qui ouvre l'administration (ou aller à **http://10.42.0.1**).

Chaque lecteur crée son propre mot de passe au premier démarrage. **Il disparaît de l'écran dès que vous choisissez une vidéo stand alone**, et ne revient que si vous retirez cette vidéo pour régler de nouveau le lecteur. Il se change dans *Réglages > Wi-Fi du lecteur*.

Le pays du Wi-Fi est la France. Pour un autre pays, avant le premier démarrage, créer sur la partition `bootfs` de la carte un fichier `wifi-country.txt` contenant les deux lettres du pays (par exemple `BE`).

L'accès SSH est désactivé dans cette image.

### Méthode avancée A : carte SD auto-installée avec accès SSH

Préparée depuis un ordinateur avec Python 3 et Git (commandes utilisées sous Windows).

1. Récupérer le code :
   `git clone https://github.com/jherard-fr/tradeshow-video-player.git`
   puis `cd tradeshow-video-player`.
2. Créer au besoin une clé SSH de maintenance : `ssh-keygen -t ed25519 -f $HOME/.ssh/c3vp_pi`
3. Générer les fichiers : `python tools/prepare_sd.py files carte --pubkey $HOME/.ssh/c3vp_pi.pub --ref v0.10.2`
4. Écrire **Raspberry Pi OS Lite (64-bit)** avec Raspberry Pi Imager en ligne de commande (administrateur sous Windows) :
   `rpi-imager-cli.cmd --cloudinit-userdata carte\user-data --cloudinit-networkconfig carte\network-config image.img.xz \\.\PhysicalDriveN`
   Vérifier soigneusement le numéro du disque : il est entièrement effacé.
5. Copier le dossier `carte\c3vp` à la racine de la partition `bootfs`.
6. Mettre la carte dans le Pi, brancher Ethernet, TV et alimentation. Compter 15 à 30 minutes : le Pi redémarre seul et le Wi-Fi `Crystal-Trois-Player` apparaît.

Le mot de passe du Wi-Fi est noté dans `acces-carte.local.txt` dans le dossier du projet (exclu de Git). En cas de problème, remettre la carte dans l'ordinateur et lire `c3vp/install.log` sur `bootfs`.

### Méthode avancée B : installation manuelle

1. Avec Raspberry Pi Imager, écrire **Raspberry Pi OS Lite (64-bit)**. Dans les réglages avancés : nom d'hôte (par exemple `crystal-player`), SSH activé, un utilisateur, pays Wi-Fi.
2. Démarrer le Pi relié par Ethernet et s'y connecter en SSH.
3. Installer :

```bash
sudo apt update && sudo apt install -y git dnsmasq-base
git clone https://github.com/jherard-fr/tradeshow-video-player.git
cd tradeshow-video-player
sudo bash system/install.sh --ssid "Crystal-Trois-Player" --password "un-mot-de-passe"
sudo reboot
```

Sans `--password`, un mot de passe est généré et affiché à la fin : notez-le. `--band a` choisit le 5 GHz (non essayé). Le pays Wi-Fi déjà réglé sur le Pi est conservé (la France à défaut) ; `--country BE` le change. Avec la carte auto-installée (méthode A), un fichier `wifi-country.txt` sur `bootfs` fait de même.

### Premier réglage

Au premier démarrage, la TV affiche l'écran au logo ; si le lecteur est relié par câble, il indique **l'adresse IP** à saisir dans le navigateur.

1. Connecter le téléphone au Wi-Fi du lecteur, puis ouvrir **http://10.42.0.1**. Si le téléphone signale un réseau sans Internet, rester connecté. Sur Android, couper les données mobiles si la page ne se charge pas.
2. Insérer la clé USB, ou envoyer des fichiers depuis le téléphone, onglet **Fichiers** : les fichiers apparaissent avec vignette et indicateur de compatibilité.
3. Choisir la **vidéo stand alone**.
4. Appairer la télécommande (**Réglages > Télécommande Bluetooth**).
5. Sur chaque vidéo ou image, **Affecter un bouton** et appuyer sur le bouton voulu.
6. Régler fondu, pause de fin et volume dans **Réglages**.
7. Changer au besoin le nom ou le mot de passe du Wi-Fi dans **Réglages**.
8. Créer un **mot de passe d'administration** (**Réglages > Mot de passe de l'administration**) : il n'y en a aucun par défaut.

## Notice d'utilisation

### Sur le téléviseur

| Situation | Comportement |
|---|---|
| Démarrage | Logo, QR code et adresse IP pendant 15 secondes avec compte à rebours, puis fondu vers la vidéo stand alone, en boucle à l'infini. Un bouton affecté à une vidéo, le retour à la boucle ou la touche effacement écourtent l'attente. |
| Fin de la vidéo stand alone | Fondu au noir, retour au début, fondu d'entrée |
| Bouton vidéo | Fondu, vidéo, pause sur la dernière image, fondu, retour à la boucle |
| Autre bouton vidéo pendant une lecture | Fondu puis nouvelle vidéo |
| Même bouton pendant sa vidéo | La relance (désactivable) |
| Bouton pause, ou centre OK | Pause et reprise |
| Bouton retour, ou effacement | Retour au début de la vidéo stand alone |
| Bouton image | Image plein écran tant qu'il est enfoncé ; la vidéo dessous se met en pause (réglable). L'adresse IP du lecteur s'affiche discrètement en bas à droite. |
| Volume plus, moins, muet | Pas de 5 %, appui maintenu pour continuer ; le niveau est mémorisé, muet est temporaire |
| Clé retirée | Écran au logo, puis reprise au retour de la clé. Les fichiers envoyés sur la carte SD continuent d'être lus. |

Une affectation que vous faites reste toujours prioritaire sur l'effet d'origine d'une touche. Un bouton déjà affecté est refusé : retirer d'abord l'affectation existante.

### Ce que la TV indique pendant le réglage

Voir [Détection automatique de la connexion](#détection-automatique-de-la-connexion). Pendant l'appairage d'une télécommande, un bandeau en bas de l'écran montre chaque étape.

### Astuce : un bouton image pour montrer un QR code

La fonction image est idéale pour afficher un **QR code** (site web, plaquette, formulaire de contact, prise de rendez-vous). Placer l'image du QR code sur la clé USB, l'affecter à un bouton, puis **maintenir le bouton** pendant que les visiteurs scannent : la vidéo se met en pause dessous et reprend au relâchement. Pour un affichage plus long, choisir *Réglages > Images > Un appui affiche, un appui masque*. Préférer un code grand, sur fond uni, avec une marge autour, et le tester avec un téléphone depuis la place des visiteurs.

### Trouver l'adresse IP du lecteur

Elle sert à administrer le lecteur par le réseau câblé. Elle est écrite au bas de l'écran au logo, et dans le coin inférieur droit des images :

- sur l'écran au logo, au **premier démarrage** et pendant les 15 secondes qui suivent chaque allumage ;
- à chaque **appui sur un bouton image**.

### Dans l'interface web

| Onglet | Usage |
|---|---|
| **En direct** | Lecture en cours, pause, retour à la boucle, **télécommande virtuelle**, vidéo stand alone (avec un bouton pour la retirer) |
| **Boutons** | Affectations : libellé, son coupé, retrait ; boutons pause et retour ; **fiche A4 à imprimer** (ou à enregistrer en PDF) avec miniature, titre et bouton de chaque affectation, et le dessin de la télécommande Boxput ; **configurations enregistrées** pour garder le réglage en cours sous un nom et le rappeler |
| **Fichiers** | Fichiers de la clé USB et de la carte SD, relecture (les nouveaux fichiers sont signalés), **envoi de fichiers** sur la carte SD, jauges de place et suppression de fichiers, choix de la vidéo stand alone, affectation |
| **Réglages** | Fondu, pause de fin, volume, mode image, Bluetooth, Wi-Fi, mot de passe d'administration, mises à jour, réglages avancés et diagnostic, redémarrage et extinction. En tête de page : charge du processeur, température et occupation de la clé USB et de la carte SD. |
| **À propos** | Présentation du projet |

À la première lecture d'une clé, chaque fichier est analysé et reçoit une vignette : une animation montre l'avancement et les commandes patientent. Cela n'a lieu qu'une fois par fichier.

Les affectations sont enregistrées par chemin de fichier : une nouvelle clé avec la même arborescence les conserve. Un fichier introuvable est signalé en rouge.

### Accéder à l'interface

- Par le Wi-Fi du lecteur : **http://10.42.0.1**
- Par Ethernet : `http://` suivi de l'adresse IP affichée sur la TV (voir ci-dessus).

### Maintenance en SSH

`ssh -i $HOME/.ssh/c3vp_pi crystal@<adresse>` pour une carte auto-installée, ou votre utilisateur pour une installation manuelle. SSH est désactivé dans l'image prête à l'emploi, et il n'existe pas encore de moyen pris en charge pour l'activer (modifier `user-data` n'a pas fonctionné en 0.4.0).

## Formats de vidéos et d'images

### Recommandé (Raspberry Pi 3B+)

| Propriété | Valeur |
|---|---|
| Codec | **H.264 (AVC)** 8 bits, profil High, niveau 4.1 |
| Définition | **1920 x 1080** au maximum, dans les deux dimensions |
| Cadence | **30 images/s** au maximum |
| Format des pixels | yuv420p |
| Son | AAC |
| Conteneur | MP4 |

### Pris en charge

- **Conteneurs** : `.mp4 .m4v .mkv .mov .avi .webm .ts .m2ts .mts .mpg .mpeg .wmv .flv .ogv .3gp`
- **Codecs** : tout ce que décode ffmpeg, mais seul le H.264 est accéléré ici. HEVC (H.265), VP9, AV1 ou H.264 10 bits passent par le processeur et saccadent en haute définition. Pas de 4K.
- **Images** : `.jpg .jpeg .png .webp .bmp .gif .tif .tiff` (affichées fixes)

L'interface classe chaque fichier : **Fluide**, **À tester** ou **Lecture risquée**.

### Convertir

[HandBrake](https://handbrake.fr), préréglage *General > Fast 1080p30*, ou ffmpeg :

```bash
ffmpeg -i source.mov -c:v libx264 -preset slow -crf 20 -profile:v high -level 4.1 \
  -pix_fmt yuv420p -vf "scale=w=1920:h=1080:force_original_aspect_ratio=decrease:force_divisible_by=2" \
  -c:a aac -b:a 160k -movflags +faststart sortie.mp4
```

Ajouter `-r 30` (ou `-r 25`) pour une source en 50 ou 60 images/s.

## Mises à jour

Le lecteur se met à jour avec la dernière version **d'un clic**, dès qu'il est relié à Internet par un câble Ethernet. Brancher le câble : il recherche seul une nouvelle version (peu après le démarrage, puis toutes les quelques heures) et l'interface affiche une bannière. L'ouvrir pour lire **ce que contient la mise à jour**, puis **Installer**. *Réglages > Mises à jour > Rechercher* interroge immédiatement.

La nouvelle version est téléchargée, testée, mise en service et contrôlée. **Au moindre échec, la version en service est conservée ou remise en place.** Les trois dernières versions restent sur la carte, et un bouton permet de revenir en arrière.

Sans Internet : poser l'archive `.tar.gz` d'une version à la racine de la clé USB, un bouton d'installation apparaît.

Pour suivre une copie privée du dépôt, coller un jeton GitHub en lecture seule (*Contents : Read-only*) dans *Réglages > Mises à jour*. Une copie se met à jour depuis son propre dépôt à condition de changer `REPO` dans `c3vp/updater.py`.

### Publier une version (mainteneurs)

1. Augmenter `__version__` dans `c3vp/__init__.py` (`X.Y.Z`).
2. Commit, push, attendre les tests.
3. `gh release create vX.Y.Z --title "vX.Y.Z" --notes "Ce qui change"` : ces notes sont lues par les utilisateurs avant la mise à jour.

## Sécurité

- **Il n'y a aucun mot de passe par défaut.** Toute personne connectée au Wi-Fi du lecteur, ou au réseau câblé sur lequel il est branché, peut alors utiliser l'interface, y compris installer une mise à jour ou éteindre le lecteur. L'adresse IP étant affichée sur la TV, **créer un mot de passe** dans *Réglages > Mot de passe de l'administration* (6 caractères minimum).
- Seule une empreinte salée est enregistrée. L'interface est en HTTP simple : ne pas réutiliser un mot de passe sensible, et garder le mot de passe Wi-Fi privé.
- **Mot de passe oublié** (administration ou Wi-Fi) : éteindre, mettre la carte dans un ordinateur et créer sur la partition `bootfs` un fichier vide nommé `c3vp-reset` (`c3vp-reset.txt` convient aussi). Au démarrage suivant, le mot de passe d'administration est supprimé et la TV montre une fois le nom et le mot de passe du Wi-Fi, pendant l'écran de démarrage. La télécommande fonctionne sans mot de passe.
- Qui peut sortir la carte peut donc remettre l'accès à zéro : garder le lecteur hors de portée.
- Les mises à jour installent du code exécuté avec les droits administrateur : ne suivre qu'un dépôt de confiance. **L'installation depuis la clé USB exécute l'archive avec ces droits sans vérifier sa provenance** : n'installer qu'une archive téléchargée par vous-même, jamais celle trouvée sur la clé d'un tiers.
- Le lecteur tourne sous un utilisateur sans privilèges ; la clé USB est montée en lecture seule, sauf pendant la préparation des vidéos pour un écran en portrait.
- Les fichiers envoyés depuis l'interface vont dans un dossier dédié de la carte SD : seules les vidéos et les images sont acceptées, les noms sont nettoyés, et le mot de passe d'administration, s'il existe, est exigé comme pour toute autre action.

## Dépannage

| Symptôme | À essayer |
|---|---|
| Écran noir ou mpv qui ne démarre pas | *Réglages avancés et diagnostic* affiche la dernière erreur. Après trois échecs, repli sur le décodage automatique. |
| Saccades | Vérifier l'indicateur du fichier et le convertir ; vérifier l'alimentation |
| Pas de son | Volume du téléviseur, son coupé, *Réglages avancés > Sortie audio* |
| Télécommande sans effet | Appuyer une fois pour la réveiller ; l'appairer de nouveau ; avec un récepteur 2,4 GHz, préférer le Bluetooth |
| Rapport matériel | `sudo bash /opt/c3vp/current/system/diag.sh` |

Pas encore validé sur le matériel : coupure franche de l'alimentation, longue veille de la télécommande, hotspot 5 GHz, comportement à la connexion selon les téléphones, clé retirée en pleine lecture puis remise.

## Développement et licence

L'organisation du code, le fonctionnement et le mode de développement avec lecteur simulé sont décrits dans la [version anglaise](README.md#how-it-works).

Code sous [licence Apache 2.0](LICENSE). Le nom et le logo Crystal Trois sont des marques, non couvertes par la licence (voir [NOTICE](NOTICE)). Polices fournies sous [SIL Open Font License 1.1](c3vp/static/fonts/OFL.txt).
