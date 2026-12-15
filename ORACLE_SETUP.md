# Oracle Free VPS — Account + JARVIS Setup (Step by Step)

## Account create link
- **Start here:** https://www.oracle.com/cloud/free/
- Click **"Start for free"** → goes to signup: https://signup.cloud.oracle.com/
- This is Oracle's official Always-Free page. No payment — card is only for identity verification.

> You need: an email you can receive OTP on, an Indian mobile number (for OTP), and a credit/debit card (Visa/Mastercard, not charged).

---

## Part 1 — Create Oracle account (10 min)

1. Open https://www.oracle.com/cloud/free/ → **Start for free**.
2. Fill **First name / Last name / Email** → **Verify email** (enter the OTP sent to your email).
3. **Password** → create a strong one.
4. **Country:** India. **Address:** your Jammu address.
5. **Cloud account name:** e.g. `zaminaab143` (lowercase, no spaces). This becomes your login.
6. **Card verification:** enter card details. Oracle places a tiny temporary hold (₹2–₹100, auto-reversed) — not a charge.
7. **Phone verification:** enter your mobile (`+91 9469900145`) → enter SMS OTP.
8. **Home region:** choose **Mumbai (ap-mumbai-1)** or **Hyderabad (ap-hyderabad-1)**. You cannot change this later. (If one says "out of capacity" later, try the other.)
9. Review → **Agree & Sign Up**. Wait 2–5 min for the account to activate. You'll get an email with your **Cloud Console** login link.

## Part 2 — Create the free server (5 min)

1. Open **Cloud Console** (link from email) → sign in with your account name.
2. Top menu → **Compute → Instances → Create instance**.
3. Fill:
   - **Name:** `jarvis`
   - **Image:** **Canonical Ubuntu 22.04** (scroll to "Oracle Linux" — pick Ubuntu 22.04 ARM).
   - **Shape:** click **Change shape** → **Ampere A1** → **4 OCPU, 24 GB memory** (Always Free).
   - **SSH key:** **Generate a key pair for me** → **Save private key** (download the `.key` file and keep it safe — you need it to log in).
   - **Network:** keep defaults (creates a VCN).
4. **Create** → wait ~2 min. Note the **Public IP address** (e.g. `129.151.x.x`).

## Part 3 — Open ports (2 min)

1. **Networking → Virtual Cloud Networks** → click your VCN → **Security Lists** → **Default Security List** → **Add Ingress Rule** (do 3 times):
   - Source `0.0.0.0/0`, IP Protocol `TCP`, Destination Port `22` (SSH)
   - Source `0.0.0.0/0`, TCP, Destination Port `7000` (dashboard)
   - Source `0.0.0.0/0`, TCP, Destination Port `8000` (voice)
2. **Save.**

## Part 4 — Connect from your phone (Termux)

You have no PC, so use Termux (free on F-Droid):

1. Install **Termux** (F-Droid) → open it → run:
   ```bash
   pkg install openssh -y
   ```
2. Copy the downloaded `.key` file into Termux storage (Files app → move to `~/storage/shared/Download/`), then:
   ```bash
   cp ~/storage/shared/Download/<your-key>.key ~/jarvis.key
   chmod 600 ~/jarvis.key
   ```
3. SSH in:
   ```bash
   ssh -i ~/jarvis.key ubuntu@<PUBLIC_IP>
   ```
   (Type `yes` when asked about fingerprint.)

## Part 5 — Run JARVIS (copy-paste on the server)

```bash
git clone https://github.com/zaminaab143-cloud/n8n-youtube-report.git
cd n8n-youtube-report/jarvis
bash deploy.sh --model llama3.1:8b --voice --phone --dashboard
```

When asked about Gmail/Drive/Calendar, say `y` (it will guide you to `bash ~/jarvis/setup_google.sh`).

## Part 6 — Pair WhatsApp (one-time QR)

- `deploy.sh` ends with `hermes whatsapp` → a QR appears in Termux.
- On your phone: **WhatsApp → Settings → Linked devices → Link a device** → scan that QR.
- Done — it stays paired after reboots. Message JARVIS anytime.

## Part 7 — Use it

- **WhatsApp:** text JARVIS (`919469900145`). Morning brief auto-pushes daily 08:00.
- **Voice (no WhatsApp):** open `http://<PUBLIC_IP>:8000/` on your phone → tap 🎙 or say **"Hey JARVIS"**.
- **Dashboard:** `http://<PUBLIC_IP>:7000` → approve/deny phone actions.
- **Phone actions:** on phone run `bash ~/jarvis/phone/run_phone.sh` with the same ntfy topic (see `jarvis/phone/android_phone.md`).

Phone does zero compute; everything runs on the Oracle server.

## If stuck
- "Out of capacity" on ARM → try the other region (Hyderabad if Mumbai fails).
- Card declined → use a different Visa/Mastercard (Oracle doesn't accept RuPay-only cards).
- SSH fails → check the security list port 22 + that you used the correct `.key` file.
