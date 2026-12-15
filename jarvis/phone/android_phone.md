# JARVIS on your phone — offline device control (open apps, type, tap, play)

Your phone runs **no LLM**. But it can still *do* things for you: open apps,
type text, tap the screen, play/pause media. The VPS (JARVIS) decides what to
do and **pushes a command** to the phone; a tiny listener on the phone executes
it **locally** (Android `am` / `input` / Termux). The action runs on the phone,
offline, with no inference on the device.

```
   JARVIS (VPS) --ntfy push--> phone listener (Termux) --am/input/termux-*--> apps
```

## 1) Create a secret ntfy topic
ntfy is a free pub/sub push. Pick a long random URL you control:
```
https://ntfy.sh/j4rV1s-9k2mZq-3xP      # share this EXACT string with VPS + phone
```
(For fully offline, self-host ntfy on your VPS and point both ends at its LAN URL.)

## 2) On the phone (Termux)
```bash
pkg update && pkg install python termux-api
git clone <your-repo> n8n-youtube-report && cd n8n-youtube-report/jarvis/phone
export JARVIS_PHONE_TOPIC="https://ntfy.sh/j4rV1s-9k2mZq-3xP"
python3 termux_phone_listener.py
```
Keep Termux running in the background (disable battery optimization for Termux).

### Permissions for input simulation
Most ROMs require one `adb` grant so Termux can send taps/keys:
```bash
adb shell appops set com.termux RUN_COMMANDS
adb shell settings put system ...   # only if your ROM blocks `input`
```
(Plug the phone to a PC with `adb` once; after that it persists.)

## 3) On the VPS (JARVIS side)
```bash
export JARVIS_PHONE_TOPIC="https://ntfy.sh/j4rV1s-9k2mZq-3xP"
python3 ~/jarvis/tools/phone_control.py send "open:com.spotify.music"
python3 ~/jarvis/tools/phone_control.py type "remind me at 7"
python3 ~/jarvis/tools/phone_control.py play
```
JARVIS can call this from SOUL.md-directed tasks — e.g. *"Open YouTube and play
my liked songs"* → it runs `open:com.google.android.youtube` then `play`.

## Command vocabulary (whitelisted — nothing else runs)
| Command | Effect |
|---|---|
| `open:<pkg>` | launch app by package (e.g. `com.spotify.music`) |
| `type:<text>` | type into focused field |
| `tap:<x>,<y>` | tap coordinates |
| `swipe:<x1>,<y1>,<x2>,<y2>` | swipe |
| `play` / `pause` / `next` / `prev` | media keys |
| `volume:<0-15>` | media volume |
| `say:<text>` | Termux TTS speaks |
| `home` / `back` | system keys |

## Approval gate (for risky actions)
For sensitive actions (e.g. typing into a banking app), require a confirm:
```bash
# VPS side:
python3 ~/jarvis/tools/phone_control.py send --confirm "type:transfer 500"
# phone holds it; nothing runs until you (or JARVIS, on your say-so) send:
python3 ~/jarvis/tools/phone_control.py send "YES"     # runs the pending command
python3 ~/jarvis/tools/phone_control.py send "NO"      # cancels it
```
The listener only executes after a `YES`, and still enforces the verb whitelist.
JARVIS is instructed (SOUL.md) to send sensitive on-phone actions this way.

## Tasker alternative (no Termux, more powerful)
Install **Tasker** + **AutoLaunch** (open apps) + **AutoInput** (type/tap).
Profile: **Event → Plugin → ntfy** (or AutoNotification catching the ntfy app's
notification) → parse the message → run a Tasker task that maps the same
vocabulary to AutoLaunch / AutoInput / Media actions. Same commands, GUI-driven.

## Safety
- The listener only runs the whitelisted verbs above — a leaked topic can't exec
  arbitrary shell.
- Use a **long random topic**; optionally protect ntfy with a token
  (`JARVIS_NTFY_TOKEN` on the VPS; matching auth on the listener).
- The phone never sends your screen/content back — only performs the action.
