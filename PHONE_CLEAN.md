# Clean your Redmi Note 8 so Termux runs smooth (no hang/lag)

> I can't clean your phone from here — do these 15 min steps on the phone itself.
> Do NOT delete system files. Only clear cache + disable junk apps (reversible).

## 1) Free storage (keep 20% free — phones hang when full)
1. **Settings → Storage** → see what's full (usually Videos / WhatsApp / Downloads).
2. Move old videos/photos to Google Drive (you have Drive) or delete duplicates.
3. **Settings → Storage → Cached data → Clear** (tap to clear all app cache — safe, apps re-download as needed).

## 2) Remove junk / company apps (disable, don't delete system)
1. **Settings → Apps → Manage apps** → tap each junk app (shopping, games, company bloat you never open) → **Disable** (or **Uninstall updates** if Disable is greyed).
2. Skip: Phone, Messages, Camera, Files, Settings, Security, Play Store, WhatsApp, Termux.
3. **MIUI Cleaner:** open **Security app → Cleaner → Clean up** → also **Boost** (frees RAM).

## 3) Stop background lag
1. **Settings → Battery → Battery saver** → ON (helps old phones).
2. **Settings → Apps → Manage apps → Termux** → **Battery → No restrictions** (so Termux doesn't get killed).
3. Close all background apps (Recents → swipe away), then **restart phone once**.

## 4) Clean Termux itself (one command)
In Termux, run:
```bash
curl -O https://raw.githubusercontent.com/zaminaab143-cloud/n8n-youtube-report/main/jarvis/phone/termux-clean.sh
bash termux-clean.sh
```
This clears Termux cache/temp only — your files stay safe.

## 5) After cleanup
- Reopen Termux → `pkg update -y` (once).
- Keep at least 3–4 GB free storage; if it fills again, repeat step 1.

## Warning
- Don't use "Clean Master" type apps — they make lag worse.
- Don't delete anything in `/system` or use root cleaners.
- Disabling an app is safe — you can re-enable anytime.

After this, Termux will run JARVIS without hanging. Then continue with `termux-hermes.sh` or the Oracle VPS route.
