#!/usr/bin/env bash
# One-time (but idempotent - safe to re-run) setup INSIDE the Debian 13 LXC, as root.
# Normally invoked by deploy/proxmox/create-lxc.sh.
#
#   REPO_URL=git@github.com:<you>/InventorySite.git  ./bootstrap.sh
#   REPO_URL=https://github.com/<you>/InventorySite.git ./bootstrap.sh   # public repo
#   ./bootstrap.sh    # source already copied to /opt/inventory/src
#
# Exit 2 = deploy key generated; add it to GitHub and re-run.
set -euo pipefail

REPO_URL="${REPO_URL:-}"
BRANCH="${BRANCH:-main}"
TRUSTED_PROXY="${TRUSTED_PROXY:-}"

APP_USER=inventory
APP_DIR=/opt/inventory
SRC="$APP_DIR/src"
ETC=/etc/inventory
DATA=/srv/inventory
NODE_MAJOR=22

log() { echo -e "\n>> $*"; }
die() { echo "ERROR: $*" >&2; exit 1; }
as_app() { runuser -u "$APP_USER" -- "$@"; }
[[ $EUID -eq 0 ]] || die "run as root"
cd /

export DEBIAN_FRONTEND=noninteractive

log "Installing packages"
apt-get update -q
apt-get install -y -q --no-install-recommends \
  ca-certificates curl gnupg git openssh-client rsync \
  nginx postgresql python3 python3-venv \
  unattended-upgrades

if [[ "$(node --version 2>/dev/null)" != v${NODE_MAJOR}.* ]]; then
  log "Installing Node.js ${NODE_MAJOR} (NodeSource)"
  install -d -m 0755 /etc/apt/keyrings
  curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
    | gpg --dearmor --yes -o /etc/apt/keyrings/nodesource.gpg
  echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_${NODE_MAJOR}.x nodistro main" \
    > /etc/apt/sources.list.d/nodesource.list
  apt-get update -q
  apt-get install -y -q nodejs
fi

# Debian security updates applied automatically
systemctl enable --now unattended-upgrades >/dev/null 2>&1 || true

log "App user and directories"
id "$APP_USER" &>/dev/null || useradd --system --create-home --home-dir "$APP_DIR" \
  --shell /usr/sbin/nologin "$APP_USER"
install -d -o "$APP_USER" -g "$APP_USER" -m 0750 "$APP_DIR" "$DATA" "$DATA/media" "$DATA/backups"
install -d -m 0755 /var/www/inventory
install -d -o root -g "$APP_USER" -m 0750 "$ETC"

log "PostgreSQL (peer auth over the local socket - no password)"
systemctl enable --now postgresql
pg() { runuser -u postgres -- "$@"; }
[[ "$(pg psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$APP_USER'")" == 1 ]] || pg createuser "$APP_USER"
[[ "$(pg psql -tAc "SELECT 1 FROM pg_database WHERE datname='$APP_USER'")" == 1 ]] || pg createdb -O "$APP_USER" "$APP_USER"

if [[ ! -f "$ETC/inventory.env" ]]; then
  log "Writing $ETC/inventory.env"
  cat > "$ETC/inventory.env" <<EOF
INV_DATABASE_URL=postgresql+asyncpg://$APP_USER@/$APP_USER?host=/var/run/postgresql
INV_DEBUG=false
INV_COOKIE_SECURE=true
EOF
  chown root:"$APP_USER" "$ETC/inventory.env"
  chmod 0640 "$ETC/inventory.env"
fi

# Real-client-IP config lives outside the repo so updates don't overwrite it.
if [[ ! -f /etc/nginx/inventory-realip.conf ]]; then
  {
    echo "# Proxies allowed to set X-Forwarded-For (NPM, cloudflared). Edit, then: systemctl reload nginx"
    echo "set_real_ip_from 127.0.0.1;"
    [[ -n "$TRUSTED_PROXY" ]] && echo "set_real_ip_from $TRUSTED_PROXY;"
    echo "real_ip_header X-Forwarded-For;"
    echo "real_ip_recursive on;"
  } > /etc/nginx/inventory-realip.conf
fi

log "Source code"
if [[ -f "$SRC/backend/requirements.txt" ]]; then
  echo "Source present at $SRC"
elif [[ -z "$REPO_URL" ]]; then
  die "no source at $SRC and REPO_URL not set"
else
  if [[ "$REPO_URL" =~ ^(git@|ssh://) ]]; then
    KEY="$APP_DIR/.ssh/id_ed25519"
    install -d -o "$APP_USER" -g "$APP_USER" -m 0700 "$APP_DIR/.ssh"
    if [[ ! -f "$KEY" ]]; then
      as_app ssh-keygen -q -t ed25519 -N '' -C "inventory-deploy@$(hostname)" -f "$KEY"
    fi
    # Pin GitHub's published host keys rather than trusting a first-use scan.
    if [[ "$REPO_URL" == *github.com* ]] && ! grep -q github.com "$APP_DIR/.ssh/known_hosts" 2>/dev/null; then
      curl -fsSL https://api.github.com/meta \
        | python3 -c 'import json,sys; [print("github.com", k) for k in json.load(sys.stdin)["ssh_keys"]]' \
        | as_app tee -a "$APP_DIR/.ssh/known_hosts" >/dev/null
    fi
  fi
  if ! as_app git clone --branch "$BRANCH" "$REPO_URL" "$SRC"; then
    if [[ -f "${KEY:-}.pub" ]]; then
      echo
      echo "=================================================================="
      echo " Clone failed. Add this READ-ONLY deploy key to the GitHub repo:"
      echo " (repo > Settings > Deploy keys > Add deploy key)"
      echo
      cat "$KEY.pub"
      echo "=================================================================="
      exit 2
    fi
    die "git clone failed"
  fi
fi
chown -R "$APP_USER:$APP_USER" "$SRC"

log "Admin CLI wrapper: inventory-cli"
cat > /usr/local/bin/inventory-cli <<'EOF'
#!/bin/sh
# inventory-cli create-user|set-password|unlock|revoke-sessions <username>
exec runuser -u inventory -- sh -c 'set -a; . /etc/inventory/inventory.env; set +a;
  cd /opt/inventory/src/backend && exec /opt/inventory/venv/bin/python -m app.cli "$@"' inventory-cli "$@"
EOF
chmod 0755 /usr/local/bin/inventory-cli

install -m 0755 "$SRC/deploy/lxc/update.sh" /usr/local/bin/inventory-update

log "Build and start"
/usr/local/bin/inventory-update --no-pull

log "Bootstrap complete"
