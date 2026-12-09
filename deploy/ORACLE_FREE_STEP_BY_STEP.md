# Oracle Always Free — make it work with NO laptop (step by step)

This gives you a free always-on server. After this, the phone app works anywhere
and your laptop can be OFF.

## What you (must) do yourself (I can't: needs your email/2FA/card verify)
1. **Create Oracle Cloud account**: https://www.oracle.com/cloud/free/
   - Pick "Always Free". They may ask for card verification (not charged for Always Free).
2. **Create a VM** (Compute → Instances → Create instance):
   - Image: **Ubuntu 22.04** (or 24.04)
   - Shape: **VM.Standard.E2.1.Micro** (Always Free) — if unavailable, try VM.Standard.A1.Flex (Always Free, up to 4 OCPU/24GB, pick 1 OCPU/6GB)
   - Add your **SSH public key** (download the private key). 
   - Networking: assign a **public IPv4**.
3. **Open ports** in Oracle (Networking → VCN → your subnet → Security List → Add Ingress Rules):
   - Source `0.0.0.0/0`, TCP, destination port **80**
   - Source `0.0.0.0/0`, TCP, destination port **443**
   (SSH 22 is usually already open.)
4. **Point a domain to the VM IP** (DNS A record):
   - `bluepro.duckdns.org`  ->  `<VM_PUBLIC_IP>`
   - Free options if you don't own a domain: DuckDNS (https://www.duckdns.org) gives `bluepro.duckdns.org` (use that as the domain). 
   - Wait until `ping bluepro.duckdns.org` shows the VM IP.

> If you don't want a domain: you can skip HTTPS/Caddy and run HTTP on the VM IP,
> but the Android release build blocks cleartext. Easier to use a free DuckDNS domain.

## What I already prepared in this repo
- `deploy/docker-compose.prod.yml` (Postgres + backend + Caddy auto-HTTPS)
- `deploy/Caddyfile`
- `deploy/.env.production.example`
- `deploy/bootstrap_admin.py`
- `deploy/oracle-setup.sh` (installs Docker, config, starts everything)

## Deploy (run on the VM over SSH)
SSH in: `ssh -i <your-key.pem> ubuntu@<VM_PUBLIC_IP>`

Then:
```bash
# copy the project to the VM (pick one)
# A) git clone (if you push this repo):
#   git clone <YOUR_REPO_URL> edubridge && cd edubridge
# B) or from your laptop:
#   scp -i <key.pem> -r /home/yalda/educational_consulting_platform ubuntu@<VM_PUBLIC_IP>:~/edubridge

cd ~/edubridge
bash deploy/oracle-setup.sh bluepro.duckdns.org
```
The script installs Docker, generates secrets, opens firewall, and starts the stack.
Check: `curl -s https://bluepro.duckdns.org/health`  (should return {"status":"ok"...})

## Create the first admin (on the VM)
```bash
cd ~/edubridge/deploy
sudo docker compose -f docker-compose.prod.yml --env-file .env.production exec -T backend python - < bootstrap_admin.py
```
Enter username/full name/password (letters+numbers). Then log in on the phone and create/invite users.

## Build the final phone APK (on your laptop, I can run this)
Once the domain works, build the release app pointed at it:
```bash
cd /home/yalda/educational_consulting_platform/mobile
flutter build apk --release --dart-define=API_BASE_URL=https://bluepro.duckdns.org/api/v1
```
APK: `mobile/build/app/outputs/flutter-apk/app-release.apk` — install it on the phone.
This APK works anywhere, laptop OFF.

## Tell me / give me
- the domain you chose (or the DuckDNS name) and confirm `/health` is ok, and I will build the final APK for you right now.
- OR if you paste the VM SSH command/key access details here, I can run the deploy commands for you.

## Notes
- Demo data is OFF in production. Use the bootstrap admin + invitations.
- Keep `deploy/.env.production` secret (it contains JWT/DB passwords).
- Backups: `sudo docker exec edubridge_db pg_dump -U edubridge edubridge > backup.sql`
