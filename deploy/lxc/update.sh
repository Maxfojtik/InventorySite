#!/usr/bin/env bash
# Pull, install, build, then stop the API, migrate, and start it again.
# Run as root inside the LXC. Installed as /usr/local/bin/inventory-update by
# bootstrap.sh. The "Update" button in the web UI runs it through
# inventory-update.service.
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
LOCK=/run/lock/inventory-update.lock

log() { echo -e "\n>> $*"; }
# HOME points at the app user's own home so git/npm/pip never touch /root.
as_app() { runuser -u "$APP_USER" -- env HOME="$APP_DIR" "$@"; }
[[ $EUID -eq 0 ]] || { echo "run as root" >&2; exit 1; }
cd "$SRC"

# One update at a time (CLI and web button share this lock). The fd survives
# the re-exec below; the new process re-opens and re-locks it.
exec 9>"$LOCK"
flock -n 9 || { echo "another inventory-update is already running" >&2; exit 1; }

if [[ "${1:-}" != "--no-pull" && -d "$SRC/.git" ]]; then
  log "git pull"
  as_app git -C "$SRC" pull --ff-only
  # Re-exec the freshly pulled copy of this script
  if ! cmp -s "$LXC/update.sh" /usr/local/bin/inventory-update; then
    install -m 0755 "$LXC/update.sh" /usr/local/bin/inventory-update
    exec /usr/local/bin/inventory-update --no-pull
  fi
fi

# --- everything that doesn't need downtime ---
log "Backend dependencies"
[[ -x "$VENV/bin/python" ]] || as_app python3 -m venv "$VENV"
as_app "$VENV/bin/pip" install -q --upgrade pip
as_app "$VENV/bin/pip" install -q -r "$SRC/backend/requirements.txt"

log "Frontend build"
as_app sh -c "cd '$SRC/frontend' && npm ci --no-audit --no-fund --loglevel=error && npm run build"

# --- downtime starts ---
# If anything below fails, start the API again. Each Alembic migration runs in
# a Postgres transaction, so a failed migration leaves the old schema in place
# and the old code keeps working.
api_stopped=0
on_exit() {
  local rc=$?
  if [[ $rc -ne 0 && $api_stopped -eq 1 ]]; then
    echo "Update failed (exit $rc); starting the API again" >&2
    systemctl start inventory-api || true
  fi
}
trap on_exit EXIT

if systemctl is-active -q inventory-api; then  # not yet installed on first bootstrap
  log "Stopping API"
  systemctl stop inventory-api
  api_stopped=1
fi

log "Database migrations"
as_app sh -c "set -a; . '$ENV_FILE'; set +a; cd '$SRC/backend' && '$VENV/bin/alembic' upgrade head"

log "Installing frontend"
rsync -a --delete "$SRC/frontend/dist/" "$WEB_ROOT/"

log "System config (systemd + nginx)"
# Root-owned files only; the app user may write just this one directory.
install -d -o "$APP_USER" -g "$APP_USER" -m 0750 /srv/inventory/run
install -d -o root -g root -m 0755 /var/lib/inventory-update  # updater status + log
install -m 0644 "$LXC/inventory-api.service" "$LXC/inventory-backup.service" \
  "$LXC/inventory-backup.timer" "$LXC/inventory-update.service" "$LXC/inventory-update.path" \
  /etc/systemd/system/
install -m 0644 "$LXC/nginx-inventory.conf" /etc/nginx/sites-available/inventory
ln -sf /etc/nginx/sites-available/inventory /etc/nginx/sites-enabled/inventory
rm -f /etc/nginx/sites-enabled/default
systemctl daemon-reload
nginx -t -q

log "Starting"
systemctl enable -q inventory-api inventory-backup.timer inventory-update.path nginx
systemctl start inventory-api
api_stopped=0
systemctl start inventory-backup.timer inventory-update.path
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
