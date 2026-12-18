#!/usr/bin/env bash
# Create and provision the InventorySite LXC. Run as root ON THE PROXMOX HOST.
#
#   scp -r deploy root@pve:/root/inventory-deploy
#   ssh root@pve
#   REPO_URL=git@github.com:<you>/InventorySite.git VLAN=20 \
#     bash /root/inventory-deploy/proxmox/create-lxc.sh
#
# Every setting below can be overridden with an environment variable.
set -euo pipefail

CTID="${CTID:-$(pvesh get /cluster/nextid)}"
CT_HOSTNAME="${CT_HOSTNAME:-inventory}"
STORAGE="${STORAGE:-local-zfs}"            # rootfs storage
TEMPLATE_STORAGE="${TEMPLATE_STORAGE:-local}"
BRIDGE="${BRIDGE:-vmbr0}"
VLAN="${VLAN:-}"                           # e.g. 20; empty = untagged
IP="${IP:-dhcp}"                           # or 10.0.20.50/24
GW="${GW:-}"                               # required with a static IP
CORES="${CORES:-2}"
MEMORY="${MEMORY:-1024}"                   # MiB; npm build is the peak
SWAP="${SWAP:-512}"
DISK_GB="${DISK_GB:-8}"
SSH_KEY_FILE="${SSH_KEY_FILE:-}"           # optional: authorized_keys for root
REPO_URL="${REPO_URL:-}"                   # git URL the LXC clones (SSH form → deploy key)
BRANCH="${BRANCH:-main}"
TRUSTED_PROXY="${TRUSTED_PROXY:-}"         # IP of Nginx Proxy Manager, for real client IPs

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BOOTSTRAP="$SCRIPT_DIR/../lxc/bootstrap.sh"

die() { echo "ERROR: $*" >&2; exit 1; }
[[ $EUID -eq 0 ]] || die "run as root on the Proxmox host"
command -v pct >/dev/null || die "pct not found - is this a Proxmox host?"
[[ -f "$BOOTSTRAP" ]] || die "missing $BOOTSTRAP (copy the whole deploy/ folder)"
pct status "$CTID" &>/dev/null && die "CT $CTID already exists"
[[ "$IP" == dhcp || -n "$GW" ]] || die "static IP needs GW=..."

# --- template: newest Debian 13 standard ---
ARCH="$(dpkg --print-architecture)"        # amd64 / arm64 - must match the host
echo ">> Finding Debian 13 template ($ARCH)"
pveam update >/dev/null
TEMPLATE="$(pveam available --section system \
  | awk -v arch="$ARCH" '$2 ~ /^debian-13-standard_/ && $2 ~ ("_" arch "\\.tar") {print $2}' \
  | sort -V | tail -1)"
[[ -n "$TEMPLATE" ]] || die "no debian-13-standard $ARCH template available"
if ! grep -qF "$TEMPLATE" <<<"$(pveam list "$TEMPLATE_STORAGE")"; then
  echo ">> Downloading $TEMPLATE"
  pveam download "$TEMPLATE_STORAGE" "$TEMPLATE"
fi

# --- create ---
NET="name=eth0,bridge=$BRIDGE,ip=$IP"
[[ -n "$GW" ]] && NET+=",gw=$GW"
[[ -n "$VLAN" ]] && NET+=",tag=$VLAN"

ARGS=(
  --hostname "$CT_HOSTNAME"
  --cores "$CORES" --memory "$MEMORY" --swap "$SWAP"
  --rootfs "$STORAGE:$DISK_GB"
  --net0 "$NET"
  --unprivileged 1
  --features nesting=1        # needed for systemd sandboxing in Debian 13
  --onboot 1
  --ostype debian
  --timezone host
  --description "InventorySite (FastAPI + Vue + Postgres)"
)
[[ -n "$SSH_KEY_FILE" ]] && ARGS+=(--ssh-public-keys "$SSH_KEY_FILE")

echo ">> Creating CT $CTID ($CT_HOSTNAME)"
pct create "$CTID" "$TEMPLATE_STORAGE:vztmpl/$TEMPLATE" "${ARGS[@]}"
pct start "$CTID"

echo ">> Waiting for network"
for _ in $(seq 1 30); do
  pct exec "$CTID" -- getent hosts deb.debian.org >/dev/null 2>&1 && break
  sleep 2
done
pct exec "$CTID" -- getent hosts deb.debian.org >/dev/null || die "CT has no DNS/network"

# --- provision ---
pct push "$CTID" "$BOOTSTRAP" /root/bootstrap.sh --perms 0755
echo ">> Running bootstrap inside CT $CTID"
set +e
pct exec "$CTID" -- env REPO_URL="$REPO_URL" BRANCH="$BRANCH" TRUSTED_PROXY="$TRUSTED_PROXY" /root/bootstrap.sh
rc=$?
set -e

if [[ $rc -eq 2 ]]; then
  echo
  echo ">> Add the deploy key printed above to GitHub, then finish with:"
  echo "   pct exec $CTID -- env REPO_URL='$REPO_URL' BRANCH='$BRANCH' TRUSTED_PROXY='$TRUSTED_PROXY' /root/bootstrap.sh"
  exit 0
fi
[[ $rc -eq 0 ]] || die "bootstrap failed (exit $rc); it is safe to re-run: pct exec $CTID -- env REPO_URL='$REPO_URL' BRANCH='$BRANCH' TRUSTED_PROXY='$TRUSTED_PROXY' /root/bootstrap.sh"

CT_IP="$(pct exec "$CTID" -- hostname -I | awk '{print $1}')"
cat <<EOF

>> Done. CT $CTID is up at $CT_IP (nginx on :80).
   1. Create your login:  pct enter $CTID   then   inventory-cli create-user <name>
   2. Add an NPM proxy host -> http://$CT_IP:80 with SSL forced (see README).
      Login only works over HTTPS (Secure cookie), i.e. through NPM.
EOF
