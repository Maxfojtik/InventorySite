#!/usr/bin/env bash
# Pull, install, migrate, build, restart. Run as root inside the LXC.
# Installed as /usr/local/bin/inventory-update by bootstrap.sh.
#
#   inventory-update             # git pull --ff-only, then deploy
#   inventory-update --no-pull   # deploy what's already in /opt/inventory/src
set -euo pipefail

APP_USER=inventory
APP_DIR=/opt/inventory
SRC="$APP_DIR/src"
VENV="$APP_DIR/venv"
WEB_ROOT=/var/www/inventory
ENV_FILE=/etc/inventory/inventory.env
LXC="$SRC/deploy/lxc"

log() { echo -e "\n>> $*"; }
as_app() { runuser -u "$APP_USER" -- "$@"; }
[[ $EUID -eq 0 ]] || { echo "run as root" >&2; exit 1; }
cd "$SRC"

if [[ "${1:-}" != "--no-pull" && -d "$SRC/.git" ]]; then
  log "git pull"
  as_app git -C "$SRC" pull --ff-only
  # Re-exec the freshly pulled copy of this script
  if ! cmp -s "$LXC/update.sh" /usr/local/bin/inventory-update; then
    install -m 0755 "$LXC/update.sh" /usr/local/bin/inventory-update
    exec /usr/local/bin/inventory-update --no-pull
  fi
fi

log "Backend dependencies"
[[ -x "$VENV/bin/python" ]] || as_app python3 -m venv "$VENV"
as_app "$VENV/bin/pip" install -q --upgrade pip
as_app "$VENV/bin/pip" install -q -r "$SRC/backend/requirements.txt"

log "Database migrations"
as_app sh -c "set -a; . '$ENV_FILE'; set +a; cd '$SRC/backend' && '$VENV/bin/alembic' upgrade head"

log "Frontend build"
as_app sh -c "cd '$SRC/frontend' && npm ci --no-audit --no-fund --loglevel=error && npm run build"
rsync -a --delete "$SRC/frontend/dist/" "$WEB_ROOT/"

log "System config (systemd + nginx)"
install -m 0644 "$LXC/inventory-api.service" "$LXC/inventory-backup.service" \
  "$LXC/inventory-backup.timer" /etc/systemd/system/
install -m 0644 "$LXC/nginx-inventory.conf" /etc/nginx/sites-available/inventory
ln -sf /etc/nginx/sites-available/inventory /etc/nginx/sites-enabled/inventory
rm -f /etc/nginx/sites-enabled/default
systemctl daemon-reload
nginx -t -q

log "Restart"
systemctl enable -q inventory-api inventory-backup.timer nginx
systemctl restart inventory-api
systemctl start inventory-backup.timer
systemctl reload-or-restart nginx

log "Health check"
for _ in $(seq 1 20); do
  if curl -fsS http://127.0.0.1/api/health >/dev/null 2>&1; then
    echo "OK - $(as_app git -C "$SRC" log -1 --format='%h %s' 2>/dev/null || echo deployed)"
    exit 0
  fi
  sleep 1
done
echo "API did not come up. Check: journalctl -u inventory-api -n 50" >&2
exit 1
