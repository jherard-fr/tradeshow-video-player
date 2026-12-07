# Tradeshow Video Player

*[Version française](README.fr.md)*

A self-contained video player for trade shows, museums, lobbies, exhibitions and shop windows: a Raspberry Pi plugged into a TV over HDMI, driven by a remote, set up from a phone. No cloud, no account, no subscription, and **nothing on screen but your content**.

Designed and built by [Crystal Trois](https://crystal-trois.com) - [video-player.crystal-trois.com](https://video-player.crystal-trois.com)

![The loop on the TV, and the phone interface: live view and USB key](docs/overview-en.jpg)

## Features

- **[Portrait screens](#portrait-screens)**: copy videos and pictures as they are, the player rotates them itself.
- **[Printable button sheet](#printable-button-sheet)**: one A4 page with thumbnails, titles and a drawing of the remote, savable as PDF from a phone.
- **[Automatic connection detection](#automatic-connection-detection)**: the TV tells you what to do depending on whether a phone or a network cable is connected.
- **[Simplified installation](#simplified-installation)**: a ready-to-use SD card image, no command line.
- A **stand-alone video** starts at power-up and loops forever, with a fade to black between repeats.
- Each **remote button** can launch a video. When it ends, the last frame is held briefly, then the player fades back to the stand-alone loop.
- A button can show a **picture from the USB key while it is held**.
- **[Sending files from a phone](#sending-files-from-a-phone)**: no USB key at hand? Send videos and pictures to the player's SD card from the web interface; an interrupted transfer resumes where it stopped.
- **[Saved setups](#saved-setups)**: the stand-alone video, the buttons, the playback settings and the screen orientation, kept under a name of your choice and recalled with one tap (one setup per trade show, for example).
- **Sound from the remote**: volume up, volume down and mute, without opening the interface. Pause and back to loop too.
- Adjustable fade duration and end hold; mute globally or per video.
- Web administration (English and French), from a phone over the player's own **Wi-Fi hotspot** (scan the QR code shown on the TV, or browse to http://10.42.0.1), or from **any device on your local network** when the player is plugged in with an **Ethernet cable**.
- **[One-click updates](#updates)**: when the player is plugged in with an Ethernet cable, the interface announces the latest release published on GitHub, shows what it contains and installs it with a single press, with self-test, health check and **automatic rollback**.
- At power-up, and whenever there is no stand-alone video or USB key, the screen shows the logo, a QR code and the **player's IP address**; at power-up a 15 second countdown precedes the video.
- Optional **administration password**, created in the web interface.

## Contents

1. [Simplified installation](#simplified-installation)
2. [Automatic connection detection](#automatic-connection-detection)
3. [Portrait screens](#portrait-screens)
4. [Printable button sheet](#printable-button-sheet)
5. [Saved setups](#saved-setups)
6. [Sending files from a phone](#sending-files-from-a-phone)
7. [Hardware](#hardware)
8. [Compatible Raspberry Pi models](#compatible-raspberry-pi-models)
9. [Remote control](#remote-control)
10. [Installation](#installation)
11. [User guide](#user-guide)
12. [Video and picture formats](#video-and-picture-formats)
13. [Updates](#updates)
14. [Security](#security)
15. [Troubleshooting](#troubleshooting)
16. [How it works](#how-it-works)
17. [Development](#development)
18. [Licence](#licence)

## Simplified installation

No command line is needed for a new player: a **ready-to-use SD card image** is built and attached to every [release](https://github.com/jherard-fr/tradeshow-video-player/releases).

1. Download the image and write it to the card with Raspberry Pi Imager.
2. Put the card in the Pi, plug in the TV and the power.
3. With a phone, scan the QR code shown on the TV, then the next one that appears.

No network or account is needed. Details and other methods are in [Installation](#installation).

## Automatic connection detection

As long as no stand-alone video is chosen, the player checks its connections every few seconds and **switches the TV screen by itself** to show the right next step, without a restart or any setting:

| What is detected | What the TV shows |
|---|---|
| No cable, no phone | The QR code of the **player Wi-Fi**, the network name and password, and a reminder that an Ethernet cable works too |
| A phone joined the player Wi-Fi | The QR code that opens the **setup page** |
| A network cable is plugged in | "Network cable detected", with the QR code and **IP address** to open from a device on the same network |
| Cable unplugged | Back, within seconds, to the matching screen |

Once the player is set up, the logo screen no longer shows the password, only the address of the administration. Bluetooth remote pairing is narrated on screen too, step by step.

## Portrait screens

The player works with a TV or monitor mounted vertically. Videos and pictures are copied to the USB key **as they are**, with no editing.

### Getting started

1. In *Settings > Screen orientation*, pick the direction the screen is turned.
2. The TV shows a **test screen**: an arrow and the word TOP. The setup page asks you to confirm it is upright; otherwise try the other direction or go back to landscape.
3. Only after you confirm does the video preparation start. Let it finish.

### What the player does

The Pi 3B+ cannot turn its video output by a quarter turn. The logo, QR codes, countdown, pictures and IP address are drawn rotated. For videos, the Pi makes **a rotated copy of each assigned video** (stand-alone loop and buttons), then plays that copy smoothly.

### How long it takes

Measured on a Pi 3B+:

| Source video | Preparation time | For one minute of video |
|---|---|---|
| Portrait 1080p (1080 x 1920) | about 3.5 times its duration | about 3 min 30 |
| Landscape 1080p (shown smaller, with black bars) | about twice its duration | about 2 min |
| Portrait 720p or less | about its duration, often less for small sizes | about 1 min or less |

A one hour portrait 1080p video therefore takes about **3 h 30**: prepare it before the show, not on the morning. This happens **only once per video**: the copy is kept and reused instantly. A video replaced on the key, or a change of direction, starts a new preparation.

### While preparing

- The player is **unavailable**: remote and settings wait until the end. You can cancel by going back to landscape.
- The TV and the setup page show **progress per video and overall**, processor load and temperature. On a Pi 3B+ the gauge turns orange around 60 degrees C: the processor slows down a little, harmlessly. A heatsink or fan helps with long preparations.
- An error or a stall (3 minutes without progress) produces a **report**, shown for 10 seconds on the TV and kept in the setup page until you acknowledge it.

### The USB key

Copies are stored on the key, in the hidden `.c3vp-portrait` folder, and travel with it from one player to another. **Your files are never modified.** The key is writable only while preparing: **do not unplug it then**. Allow about 1.2 MB per second of full screen video. On a FAT32 key a file cannot exceed 4 GB, about 55 minutes of full screen portrait video: use exFAT for longer ones. If the key is full, write protected or the copy too big for it, the SD card takes over.

### If your screen can rotate the picture itself

Some displays, often professional ones, have a built-in rotation. It is the way **with no waiting at all**, on one condition: leave the player in *Landscape* and use a screen rotation **that also enlarges** (zoom or fill). The Pi sends a 16:9 picture in which a portrait video only fills the central band: without enlarging, it looks tiny.

The trade-off: the useful resolution drops to about 608 x 1080, and anything using the full width (logo screens and their QR codes, landscape videos and pictures) gets cropped, so set the player up before turning the zoom on. This has not been tried on hardware; the player's own portrait mode is the one that keeps full resolution.

## Printable button sheet

So that a booth team knows which button plays what, the player builds **an A4 sheet** from the current assignments: **Buttons tab > Printable A4 sheet**.

It shows:

- the looping video;
- for each assigned button: a number, the **thumbnail** of the video or picture, its **title** (the name typed when assigning it, otherwise the file name) and the **button** to press;
- with the **Boxput BPR1S Plus** remote, a **drawing of the remote** with the same numbers on the keys, since some symbols (square, triangle) do not speak for themselves;
- the built-in functions still available (pause, back to loop, volume, mute), dashed on the drawing.

The drawing appears automatically with a Boxput and can be hidden with a checkbox. With another remote, the sheet gives each key name as the player receives it.

### Printing or saving as PDF

No computer or Internet access is needed: the Pi serves the page, and the phone, tablet or computer viewing it makes the PDF.

1. Open the sheet from the setup page.
2. Tap **Print or save as PDF**.
3. Pick a printer, or *Save as PDF* (on iPhone, share from the print preview).

If the button does nothing in the small window that opens when joining the player Wi-Fi, open **http://10.42.0.1** in your usual browser. The single A4 page layout was checked with eight buttons in desktop Chrome; printing from a phone still needs confirming. Print the sheet again after changing assignments.

## Saved setups

The same player often serves several events: one trade show with its loop and six buttons, another with different videos and a screen standing in portrait. Instead of assigning everything again each time, the current setup is saved under a name and recalled with one tap: **Buttons tab > Saved setups**.

### What a setup contains

| Included | Not included |
|---|---|
| The **stand-alone video** and its mute | Hardware settings (video decoding, audio output, TV display mode, fade method) |
| Every **button assignment**: video or picture, label, mute, pause and back | The player's Wi-Fi, the password, paired remotes |
| **Playback settings**: fade, end hold, volume, global mute, restart on the same button, picture mode and pause | The files themselves, which stay on the USB key or the SD card |
| **Screen orientation** (landscape or portrait, and its direction) | |

Setups are kept on the player's SD card, not on the key: they survive a key change and an update. Up to 30 setups, with names of up to 60 characters.

### Saving, recalling, deleting

1. Set the player up as usual (stand-alone video, buttons, settings).
2. Type a name, for example *Lyon trade show*, then **Save the current setup**. A name already in use replaces the old setup, after confirmation.
3. To go back to a setup: **Recall** in the list. The player asks for confirmation, warns if the current setup is not saved anywhere, then restarts on the setup's stand-alone video.

The setup identical to the current one is marked **Current**. As soon as a button or a setting changes, the mark disappears: save again to keep the change.

### Missing files and portrait screens

- A setup refers to files by their path on the key. If some are missing from the key plugged in, the recall still happens: the interface says how many files are missing, and the buttons concerned are flagged as usual. Keeping each event in its own folder on the key lets one key hold every show.
- If the setup changes the screen direction, the TV first shows the **test screen** to confirm, as from the settings. Portrait copies already made are kept on the key (`.c3vp-portrait` folder) and **reused without a new preparation**. Only videos never prepared in that direction, or replaced since, are converted. The player only deletes old copies when it runs out of room for new ones.
- While a portrait preparation runs, or while the test screen awaits confirmation, a setup cannot be recalled, as with the other settings: wait for the end, or go back to landscape.

## Sending files from a phone

The USB key is no longer the only way in: videos and pictures can be **sent to the player's SD card** from the web interface, from a phone or a computer. **Files tab > Send files**, then pick one or more files.

- Files sent this way sit next to those on the key, with an **SD card** badge. They are used exactly the same way: stand-alone video, buttons, saved setups, portrait screens. They play **without any key plugged in**.
- The transfer goes in pieces: if the phone goes to sleep or the Wi-Fi drops, it **resumes where it stopped** as soon as the connection comes back. Keep the page open and the screen on until the end.
- Allow roughly **3 to 5 minutes per GB** over the player's Wi-Fi, about **1 minute per GB** over an Ethernet cable (estimates, to be confirmed on hardware). The time left is shown for each file.
- Before sending, the player checks there is room: it always keeps 1 GB free on the card for the system, updates and portrait copies. A 16 GB card or larger is recommended if you plan to keep videos on it.
- A file with the same name is only replaced after confirmation. Accepted formats are those listed in [Video and picture formats](#video-and-picture-formats).
- **Nothing is ever deleted automatically**: files sent earlier stay available for every saved setup.

Portrait copies of videos sent to the card are kept on the card, even when a key is plugged in.

### Free space and deleting files

At the top of the **Files** tab, one gauge per device (**SD card** and **USB key**) shows space used and space free, including the share taken by portrait copies. When space runs low a warning appears, and a transfer that does not fit opens the list below straight away.

**Free up space** lists files from largest to smallest, with their device and their use:

- **Current setup**: the file is the stand-alone video or is used by a button. Deleting it asks for a stronger confirmation, and the buttons concerned are then flagged in red (nothing is removed from the setup).
- **Used by: …**: the names of the saved setups that use it.
- **Unused**: no setup on this player uses it. On the key the label reads "not used on this player", as the key may serve another player.

Every deletion is confirmed and final. The file's portrait copies are deleted with it. For a file on the key, the player opens the key for writing only while deleting, then switches it back to read-only.

## Hardware

| Item | Recommendation |
|---|---|
| Board | Raspberry Pi 3B+ (see below) |
| Power supply | Official 5.1 V 2.5 A for a Pi 3B+. A weak supply causes stutter. |
| microSD card | 8 GB minimum with the ready-to-use image, 16 GB or more recommended (portrait copies, updates, files sent from a phone), class A1 |
| USB key | FAT32, exFAT or NTFS. Mounted read-only; only portrait mode writes to it, while preparing, in a hidden folder. |
| TV or screen | HDMI input (sound goes through HDMI) |
| Remote | Bluetooth HID (see below) |
| Ethernet cable | For online updates and the advanced installation methods (not needed with the ready-to-use image; the Wi-Fi is used by the hotspot) |

## Compatible Raspberry Pi models

The installation image is Raspberry Pi OS Lite **64-bit**. Only the 3B+ has been tested on real hardware; the other lines are expectations.

| Model | Status | Notes |
|---|---|---|
| **3B+** | **Tested, recommended** | H.264 up to 1080p30, hardware decoded |
| 3B | Expected to work, untested | Same video hardware, slightly slower |
| 3A+ | Expected to work, untested | 512 MB RAM, no Ethernet port (USB adapter needed) |
| Zero 2 W | Likely, untested | 512 MB RAM, mini HDMI, no Ethernet port |
| 4B, 400, CM4 | Good candidate, untested | Sound output is picked automatically for the connected HDMI port. HEVC hardware decoding is not used. |
| 5 | Uncertain | No hardware H.264 decoder; video settings will probably need adjusting |
| 1, 2, Zero, Zero W | Not supported | Too old or too weak |

If you try another model, please open an issue with the result.

## Remote control

### Tested model: BOXPUT BPR1S Plus, over Bluetooth

Tested on a Pi 3B+ with the player's Wi-Fi active: **over Bluetooth every press gets through**. With its 2.4 GHz USB receiver, about half of the signals were lost: do not plug the receiver in.

Pairing: receiver unplugged, hold **OK + Back** until the light blinks, then in the interface open *Settings > Bluetooth remote*, search and pick `BOXPUT | BPR1S`.

After a power cut, **the first press only wakes the remote up**; the next one acts. Press a harmless key before starting a demonstration.

### Choosing another remote

Anything Linux sees as a keyboard can work: each button is learned from the interface, so brand and key codes do not matter. Look for:

| Criterion | Why |
|---|---|
| **Bluetooth HID** (classic or Low Energy) | The protocol resends lost signals. 2.4 GHz USB receivers vary a lot in quality. |
| Sold as compatible with **Linux** or **Android TV** | Same HID protocol |
| Sends **press and release** events | Needed for "show the picture while held". Otherwise use the "press to show, press to hide" setting. |
| Enough **distinct buttons** | One per video or picture, plus pause and back |
| **Arrows with a centre OK button** | The centre button pauses without any setup |
| **Erase / backspace** key | Restarts the loop without any setup |
| **Volume up, down and mute** | Work without any setup |
| **Not infrared only** | An infrared remote needs an extra receiver |

A 2.4 GHz remote with a USB receiver, or the TV's own remote through HDMI-CEC (if the TV forwards the keys), may also work.

To check a model on the Pi: `sudo apt install evtest && sudo evtest`, pick the remote and press the buttons. Each key should print `value 1` when pressed and `value 0` when released.

## Installation

### What you need

A Raspberry Pi, a microSD card (8 GB or more with the ready-to-use image), a computer with an SD reader, a TV with HDMI, a USB key with your videos, a remote.

### The easy way: ready-to-use SD card image

No command line, no SSH key, no network needed.

> **Status:** the image is rebuilt and tested automatically for every release. A first boot on a Pi was tried with 0.4.0, and the defects found were fixed; the first boot of recent versions still needs confirming. Please report how it goes.

1. Download `tradeshow-video-player-X.Y.Z.img.xz` from the [releases page](https://github.com/jherard-fr/tradeshow-video-player/releases) (about 1 GB). A `.sha256` file lets you check the download.
2. Open [Raspberry Pi Imager](https://www.raspberrypi.com/software/), choose your Pi, then **Use custom** and select the downloaded file, choose the card. If Imager offers **OS customisation, answer No**.
3. Put the card in the Pi, plug in the TV and the power. The first start takes a few minutes and the Pi may restart by itself.
4. The TV shows the logo, the **name of the player's Wi-Fi, its password and a QR code**. Scan it with your phone to join the network; a few seconds later the TV shows a second code that opens the administration (or browse to **http://10.42.0.1**).

Each player creates its own password on first start. **It disappears from the screen as soon as you choose a stand-alone video**, and comes back only if you remove that video to set the player up again. Change it in *Settings > Player Wi-Fi*.

The Wi-Fi country is France. For another country, before the first start, create a file named `wifi-country.txt` on the card's `bootfs` partition containing the two letter code (for example `GB`).

SSH is disabled in this image.

### Advanced option A: self-installing SD card with SSH access

Prepared from a computer with Python 3 and Git (the commands below were used on Windows).

1. Get the code:
   `git clone https://github.com/jherard-fr/tradeshow-video-player.git`
   then `cd tradeshow-video-player`.
2. Create an SSH key for maintenance if you do not have one: `ssh-keygen -t ed25519 -f $HOME/.ssh/c3vp_pi`
3. Generate the files: `python tools/prepare_sd.py files card --pubkey $HOME/.ssh/c3vp_pi.pub --ref v0.10.2`
4. Write **Raspberry Pi OS Lite (64-bit)** with the Raspberry Pi Imager command line (as administrator on Windows):
   `rpi-imager-cli.cmd --cloudinit-userdata card\user-data --cloudinit-networkconfig card\network-config image.img.xz \\.\PhysicalDriveN`
   Check the drive number carefully: the whole drive is erased.
5. Copy the `card\c3vp` folder to the root of the `bootfs` partition.
6. Put the card in the Pi, plug in Ethernet, TV and power. Wait 15 to 30 minutes: the Pi reboots by itself and the `Crystal-Trois-Player` Wi-Fi appears.

The Wi-Fi password is written to `acces-carte.local.txt` in the project folder (ignored by Git). If something goes wrong, put the card back in the computer and read `c3vp/install.log` on `bootfs`.

### Advanced option B: manual installation

1. With Raspberry Pi Imager, write **Raspberry Pi OS Lite (64-bit)**. In the advanced settings choose a host name (for example `crystal-player`), enable SSH, create a user, and set the Wi-Fi country.
2. Boot the Pi with an Ethernet cable and connect over SSH.
3. Install:

```bash
sudo apt update && sudo apt install -y git dnsmasq-base
git clone https://github.com/jherard-fr/tradeshow-video-player.git
cd tradeshow-video-player
sudo bash system/install.sh --ssid "Crystal-Trois-Player" --password "choose-a-password"
sudo reboot
```

Without `--password` one is generated and printed at the end: write it down. `--band a` selects 5 GHz (untested). The Wi-Fi country already set on the Pi is kept (France if none); `--country GB` changes it. With the self-installing card (option A), a `wifi-country.txt` file on `bootfs` does the same.

The script installs mpv, ffmpeg and the Python libraries from Debian packages, creates the `c3vp` system user and services, mounts USB keys automatically, sets up the hotspot and silences the boot screen.

### First setup

On first boot the TV shows the logo screen; if the player is plugged in with a cable, it tells you the **IP address** to enter in your browser.

1. Connect your phone to the player's Wi-Fi, then browse to **http://10.42.0.1**. The phone may warn that the network has no Internet: stay connected. On Android, turn mobile data off if the page does not load.
2. Plug in the USB key, or send files from the phone, and open the **Files** tab: files appear with a thumbnail and a compatibility badge.
3. Pick the **stand-alone video**.
4. Pair the remote (**Settings > Bluetooth remote**).
5. On each video or picture, **assign a button** and press the button on the remote.
6. Adjust fade, end hold and volume in **Settings**.
7. Change the Wi-Fi name or password in **Settings** if you wish.
8. Create an **administration password** (**Settings > Administration password**): there is none by default.

## User guide

### On the TV

| Situation | Behaviour |
|---|---|
| Power-up | Logo, QR code and IP address for 15 seconds with a countdown, then fade into the stand-alone video, looping forever. A button assigned to a video, the back-to-loop button or the Delete key cuts the countdown short. |
| End of the stand-alone video | Fade to black, back to the start, fade in |
| Video button | Fade to black, video, hold on the last frame, fade back to the loop |
| Another video button during playback | Fade, new video |
| Same button during its video | Restarts it (can be disabled) |
| Pause button, or centre OK | Pause and resume |
| Back-to-loop button, or erase | Back to the start of the stand-alone video |
| Picture button | Full screen picture while held; the video underneath pauses (adjustable). The player's IP address shows discreetly in the bottom right corner. |
| Volume up, down, mute | Steps of 5 %, hold to repeat; the level is remembered, mute is temporary |
| USB key removed | Logo screen, then playback resumes when the key returns. Files sent to the SD card keep playing. |

An assignment you make always takes priority over the built-in behaviour of a key. A button already assigned cannot be assigned twice: remove the existing assignment first.

### What the TV tells you during setup

See [Automatic connection detection](#automatic-connection-detection). While you pair a remote, a banner at the bottom of the screen shows each step.

### Tip: use a picture button to show a QR code

The picture function is ideal for a **QR code** (website, brochure, contact form, appointment booking). Put the QR code picture on the USB key, assign it to a button, then **hold the button** while visitors scan it: the video pauses underneath and resumes when you let go. For a longer display, choose *Settings > Pictures > Press to show, press to hide*. Prefer a large code on a plain background, with a margin around it, and test it with a phone from where visitors will stand.

### Finding the player's IP address

You need it to administer the player over the wired network. It is written at the bottom of the logo screen, and in the bottom right corner of pictures:

- on the logo screen, at **first boot** and during the 15 seconds after every power-up;
- whenever you **press a picture button**.

### In the web interface

| Tab | Use |
|---|---|
| **Live** | What is playing, pause, back to loop, **virtual remote**, current stand-alone video (with a button to remove it) |
| **Buttons** | Assignments: label, mute, remove; add pause and back buttons; **printable A4 sheet** (or PDF) with the thumbnail, title and button of each assignment, and a drawing of the Boxput remote; **saved setups** to store the current setup under a name and recall it |
| **Files** | Files from the USB key and the SD card, re-read them (new files are highlighted), **send files** to the SD card, space gauges and file deletion, choose the stand-alone video, assign buttons |
| **Settings** | Fade, end hold, volume, picture mode, Bluetooth, Wi-Fi, administration password, updates, advanced settings and diagnostics, restart and shutdown. At the top of the page: processor load, temperature and USB key and SD card usage. |
| **About** | About the project |

The first time a key is read, each file is analysed and gets a thumbnail: an animation shows the progress and the controls wait. This happens once per file.

Assignments are stored by file path: a new key with the same folder layout keeps them. A missing file is shown in red.

### Reaching the interface

- Over the player's Wi-Fi: **http://10.42.0.1**
- Over Ethernet: `http://` followed by the IP address shown on the TV (see above).

### Maintenance over SSH

`ssh -i $HOME/.ssh/c3vp_pi crystal@<address>` for a self-installed card, or your own user for a manual installation. SSH is disabled in the ready-to-use image, and there is not yet a supported way to enable it (editing `user-data` did not work in 0.4.0).

## Video and picture formats

### Recommended (Raspberry Pi 3B+)

| Property | Recommended value |
|---|---|
| Codec | **H.264 (AVC)**, 8 bit, High profile, level 4.1 |
| Resolution | **1920 x 1080** maximum, in both dimensions |
| Frame rate | **30 fps** maximum |
| Pixel format | yuv420p |
| Audio | AAC |
| Container | MP4 |

### Supported

- **Containers**: `.mp4 .m4v .mkv .mov .avi .webm .ts .m2ts .mts .mpg .mpeg .wmv .flv .ogv .3gp`
- **Codecs**: anything ffmpeg decodes, but only H.264 is hardware accelerated here. HEVC (H.265), VP9, AV1 or 10 bit H.264 are decoded by the processor and will stutter in high definition. No 4K.
- **Pictures**: `.jpg .jpeg .png .webp .bmp .gif .tif .tiff` (shown still)

The interface labels each file **Smooth**, **To be tested** or **May not play well**.

### Converting

[HandBrake](https://handbrake.fr): preset *General > Fast 1080p30*. Or with ffmpeg:

```bash
ffmpeg -i source.mov -c:v libx264 -preset slow -crf 20 -profile:v high -level 4.1 \
  -pix_fmt yuv420p -vf "scale=w=1920:h=1080:force_original_aspect_ratio=decrease:force_divisible_by=2" \
  -c:a aac -b:a 160k -movflags +faststart output.mp4
```

Add `-r 30` (or `-r 25`) for a 50 or 60 fps source.

## Updates

The player updates to the latest release **in one click**, as soon as it reaches the Internet through an Ethernet cable. Plug the cable in: it looks for a new release by itself (shortly after start-up, then every few hours); the interface then shows a banner. Open it to read **what the update contains**, and press **Install**. *Settings > Updates > Search* looks immediately.

The new version is downloaded, self-tested, switched in and health checked. **If any step fails, the running version is kept or restored.** The three latest versions stay on the card, and a button rolls back manually.

Without Internet: put the `.tar.gz` archive of a release at the root of the USB key; an install button appears.

If you follow a private fork, paste a read-only GitHub token (*Contents: Read-only* on that repository) in *Settings > Updates*.

### Publishing a release (maintainers)

1. Raise `__version__` in `c3vp/__init__.py` (`X.Y.Z`).
2. Commit, push, wait for the tests.
3. `gh release create vX.Y.Z --title "vX.Y.Z" --notes "What changes"` - these notes are what users read before updating.

A fork updates from its own repository by changing `REPO` in `c3vp/updater.py`.

## Security

- **There is no password by default.** Anyone connected to the player's Wi-Fi, or to the wired network it is plugged into, can then use the interface, including installing updates and shutting the player down. As the IP address is displayed on the TV, **create a password** in *Settings > Administration password* (6 characters minimum).
- Only a salted hash is stored. The interface uses plain HTTP: do not reuse a sensitive password, and keep the Wi-Fi password private.
- **Forgotten password** (administration or Wi-Fi): power off, put the card in a computer and create an empty file named `c3vp-reset` on the `bootfs` partition (`c3vp-reset.txt` works too). At the next start the administration password is removed and the TV shows the Wi-Fi name and password once, during the start-up screen. The remote keeps working without any password.
- Anyone who can take the card out can therefore reset the access: keep the player out of reach.
- Updates install code that runs with administrator rights. Only follow a repository you trust. **Installing from the USB key runs the archive with those rights without checking where it comes from**: only install an archive you downloaded yourself, never one found on someone else's key.
- The player runs as an unprivileged user; the USB key is mounted read-only, except while videos are being prepared for a portrait screen.
- Files sent from the interface go to a dedicated folder on the SD card: only videos and pictures are accepted, names are cleaned up, and the administration password, when set, is required as for any other action.

## Troubleshooting

| Symptom | What to try |
|---|---|
| Black screen or mpv not starting | *Settings > Advanced settings and diagnostics* shows the last error. After three failures the player falls back to automatic decoding. |
| Stutter | Check the file's badge and convert it; check the power supply |
| No sound | TV volume, mute setting, *Advanced settings > Audio output* |
| Remote ignored | Press once to wake it; pair it again; with a 2.4 GHz receiver try Bluetooth instead |
| Hardware report | `sudo bash /opt/c3vp/current/system/diag.sh` |

Not yet validated on hardware: hard power cuts, long remote sleep, 5 GHz hotspot, connection behaviour of every phone, USB key removed during playback and reinserted.

## How it works

```
c3vp/
  __main__.py   start-up: engine, remote, USB watcher, web server
  engine.py     state machine: loop, launched video, end hold, fades, pictures
  player.py     mpv driven over JSON IPC (separate process, restarted if it crashes)
  remote.py     remotes through evdev, hot plug
  media.py      USB key and SD card files, ffprobe, thumbnails, full screen pictures
  web.py        REST API, live events (SSE), phone connectivity checks
  system.py     Bluetooth, hotspot, power
  updater.py    updates, version rotation, rollback
  auth.py       optional administration password
  wificard.py   Wi-Fi details shown on screen by image-installed players
  config.py     settings, atomic storage (safe against power cuts)
  static/       interface (plain HTML, CSS, JS), fonts and logo
system/         installation, systemd services, udev, polkit, diagnostics
tools/          SD card preparation, image build, idle screen generator
tests/
```

Built on [mpv](https://mpv.io) (zero-copy V4L2 decoding, DRM output without a desktop), python-evdev, BlueZ, NetworkManager, FastAPI, ffmpeg, Pillow and systemd. The source code and comments are written in French; internal names use the `c3vp` prefix.

Related projects: [pi_video_looper](https://learn.adafruit.com/raspberry-pi-video-looper-2), Kodi, Anthias. This player focuses on "one remote button, one video, then back to the loop", with fades and phone setup.

## Development

On Windows, macOS or Linux, with a simulated player (no video shown, each one "lasts" 8 seconds):

```bash
pip install -r requirements-dev.txt
mkdir dev-media   # copy a few videos and pictures into it
python -m c3vp    # interface on http://localhost:8080
python -m unittest discover tests
```

Environment variables: `C3VP_MEDIA`, `C3VP_DATA`, `C3VP_PORT`, `C3VP_PLAYER=fake|mpv`. The idle screen is rebuilt with `pip install pillow numpy segno && python tools/make_idle_screen.py`.

## Licence

Code under the [Apache License 2.0](LICENSE). The Crystal Trois name and logo are trademarks and are not covered (see [NOTICE](NOTICE)). Bundled fonts: [SIL Open Font License 1.1](c3vp/static/fonts/OFL.txt).
