# InventorySite

Tool and electronics-component inventory: FastAPI + PostgreSQL + Vue 3, deployed to a Proxmox LXC.

```
backend/    FastAPI app (SQLAlchemy async + asyncpg, Alembic, session-cookie auth)
frontend/   Vue 3 + Vite + vue-router
deploy/
  proxmox/create-lxc.sh   run on the PVE host: creates + provisions the CT
  lxc/bootstrap.sh        run inside the CT once (idempotent)
  lxc/update.sh           installed as `inventory-update`: pull, migrate, build, restart
  lxc/*.service|*.timer   API service, nightly pg_dump
  lxc/inventory-update.*  web-triggered self-update (path unit + root oneshot)
  lxc/nginx-inventory.conf
```

## Local development (Windows)

Requires Python 3.11+, Node 22, and Docker Desktop (or a local Postgres).

```powershell
docker compose -f docker-compose.dev.yml up -d

cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
alembic upgrade head
python -m app.cli create-user max
uvicorn app.main:app --reload            # http://127.0.0.1:8000, docs at /api/docs

# second terminal
cd frontend
npm install
npm run dev                              # http://localhost:5173 (proxies /api to :8000)
```

Schema change: edit `backend/app/models.py`, then
`alembic revision --autogenerate -m "describe change"` and review the generated file in `backend/alembic/versions/`.

## Deploy

1. Push this repo to GitHub.
2. Copy `deploy/` to the Proxmox host and run:
   ```bash
   scp -r deploy root@pve:/root/inventory-deploy
   ssh root@pve
   REPO_URL=git@github.com:<you>/InventorySite.git \
   VLAN=20 TRUSTED_PROXY=<NPM IP> \
     bash /root/inventory-deploy/proxmox/create-lxc.sh
   ```
   Other knobs: `CTID`, `CT_HOSTNAME`, `STORAGE` (default `local-zfs`), `BRIDGE`, `IP`/`GW` (default DHCP),
   `CORES`, `MEMORY`, `DISK_GB`, `SSH_KEY_FILE`, `BRANCH`.
3. With an SSH `REPO_URL`, the first run prints a deploy key and stops. Add it to
   GitHub (repo → Settings → Deploy keys, read-only), then run the command it prints.
4. Create your login: `pct enter <CTID>`, then `inventory-cli create-user max`.
5. Nginx Proxy Manager: add a proxy host for `inventory.<domain>` pointing to `http://<CT IP>:80`, with an SSL cert and Force SSL turned on.
   Login only works over HTTPS because the session cookie is `Secure`.

### Updating

```bash
pct exec <CTID> -- /usr/local/bin/inventory-update   # pct exec's PATH lacks /usr/local/bin
```
This runs `git pull --ff-only`, pip install, and `npm ci && npm run build`. Then it stops the API, runs `alembic upgrade head`, installs the new frontend and config, starts the API again, and runs a health check. If something fails after the API is stopped, it starts the API again.

Or open **Settings** in the web UI and click **Update now**. The page shows the live log and reloads when it's done. How it works: the API, as the unprivileged `inventory` user, writes a timestamp to `/srv/inventory/run/update-request`. `inventory-update.path` notices the change and starts `inventory-update.service` as root, which runs the same `inventory-update`. The request carries no parameters, so the button can only deploy what's on the configured branch on GitHub. That means anyone who can push to `main` can deploy to the server.
The status and log of the last run are in `/var/lib/inventory-update/` (root-owned, readable by the API).
If you're upgrading a CT that predates this feature, run `inventory-update` once from the shell to install the units.

### Layout inside the CT

| Path | What |
|---|---|
| `/opt/inventory/src` | git checkout (owned by `inventory`) |
| `/opt/inventory/venv` | Python venv |
| `/etc/inventory/inventory.env` | config (`INV_*` env vars; see `backend/app/config.py`) |
| `/etc/nginx/inventory-realip.conf` | trusted proxy IPs (local; not overwritten by updates) |
| `/var/www/inventory` | built frontend |
| `/srv/inventory/backups` | nightly `pg_dump -Fc`, 14 days |
| `/srv/inventory/media` | item pictures (`<key>.webp` + `<key>_thumb.webp`). Bind-mount it from bulk storage, e.g. `pct set <CTID> -mp0 /DATA/inventory-media,mp=/srv/inventory/media`. vzdump skips bind mounts, so back that dataset up separately (ZFS snapshots or another job). |

Pictures are re-encoded to WebP on upload (max 2048 px, plus a 320 px thumbnail). That strips EXIF, GPS included. They're served only to logged-in users through `/api/images/<id>`. Limits: `INV_MAX_UPLOAD_MB` (default 20) and `INV_MAX_IMAGES_PER_ITEM` (default 20).

Postgres uses peer auth over the Unix socket, so there's no DB password anywhere.
Logs: `journalctl -u inventory-api -f`.
Admin: `inventory-cli create-user|set-password|unlock|revoke-sessions <user>`.

## View and edit mode

Every page load starts in **View mode**: quantities, item edits, deletes, pictures, locations and
categories can't be changed. Click **View mode** in the top bar to switch to **Editing** (the bar gets a
red line), and click again to lock it. Adding items on the Intake page and the Settings page work in
either mode.

## Intake with Claude

The **Intake** page drafts an item from photos. Take one or more pictures of a part, Claude
(`claude-opus-5-5` through the Anthropic API) fills in the name, category, quantity, description and
attributes, you fix anything in the text boxes, and **Save item** stores it with the photos.

Style stays consistent because every request includes the 30 most recently edited items as examples,
plus each category's attribute schema. Whatever you correct before saving becomes an example for the
next drafts. The location you pick is remembered between items.

Photos come in two groups. **Item photos** are saved with the item, and the first one is the thumbnail.
**Extra photos** go only to Claude and are never saved. Use them for a shot of the whole pile so Claude can count it, or for a
label or package.

Setup: open **Settings**, paste an API key from console.anthropic.com, pick the model and effort, and
save. The key is stored in the database (so it's in the nightly `pg_dump` too) and the API never sends it
back to the browser, only its last 4 characters. **Test connection** checks it without using tokens.
Alternatively set `INV_ANTHROPIC_API_KEY` (and `INV_INTAKE_MODEL`, `INV_INTAKE_EFFORT`,
`INV_INTAKE_STYLE_EXAMPLES`) in `/etc/inventory/inventory.env`; values saved on the Settings page win.
`INV_INTAKE_MAX_PHOTOS` (default 6) is env-only. Without a key the page still works as a manual form.
Photos are shrunk to 1568 px in the browser before they're sent; the originals are what get saved.
If a draft fails with a 504 after about a minute, raise the read timeout in Nginx Proxy Manager
(proxy host → Advanced: `proxy_read_timeout 180s;`).

Drafts also suggest tags. If the name looks like something you already have, the page offers to add the
quantity to that item instead of saving a new one.

## Category fields and QR labels

In Edit mode, **Tags & categories** → **Edit** on a category sets its fields: text, number (with a unit) or a
pick list. Items in that category get those boxes, and Claude fills them in on the Intake page. Renaming a field renames it
on existing items too.

**Browse** → **QR label** prints labels for folders. A label links to `/browse/<folder id>` on the address you
printed it from, so it keeps working when the folder is renamed or moved.

Choose **3D print** on that page to download STEP files instead (a zip when you pick several). Each file has two parts,
Plate (light filament) and Code (dark filament). Options cover a flat or raised code, portrait or landscape, which text
to show, sizes, plate thickness and a hanging hole; the browser remembers them.

## Security model

- No sign-up page. Users are created with the CLI.
- Passwords are hashed with argon2id. Sessions are stored server-side; the cookie holds a random token, and the DB holds only its SHA-256 hash. The cookie is HttpOnly, Secure and SameSite=Lax, and expires after 14 days.
- CSRF: every POST/PATCH/PUT/DELETE must carry `X-Requested-With: inventory`. The API sends no CORS headers, so other sites can't add that header.
- Brute force: an account locks for 15 minutes after 5 failed logins, and nginx limits each client IP to 10 login attempts per minute.
- uvicorn listens only on localhost, Postgres only on its socket, and nginx on :80 behind NPM. Debian security updates install automatically via unattended-upgrades.
- Recommended extra layer: Cloudflare Access (or Authentik forward auth) in front, so nothing reaches the app until you've authenticated with Cloudflare. Cloudflare Access needs the DNS record to be proxied (orange cloud).

## Troubleshooting

- **`inventory-api` fails with `226/NAMESPACE`**: the CT is missing `nesting=1`. Run `pct set <CTID> --features nesting=1` and reboot the CT.
- **Login succeeds but you're immediately logged out**: you're using plain HTTP, so the browser drops the Secure cookie. Go through NPM over HTTPS. For LAN-only testing, set `INV_COOKIE_SECURE=false` in the env file and run `systemctl restart inventory-api`.
- **All logins show NPM's IP**: put NPM's IP in `/etc/nginx/inventory-realip.conf`, then `systemctl reload nginx`.
