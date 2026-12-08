#!/usr/bin/env bash
# Sets up Quantin's always-on watcher on a fresh Ubuntu 24.04 server. From your Mac:
#   scp ~/quantin/deploy/setup.sh root@SERVER_IP:/root/  &&  ssh root@SERVER_IP 'bash /root/setup.sh'
# Safe to run again: it keeps existing keys unless you choose to re-enter them.
set -euo pipefail

REPO_SSH="git@github.com:livalifesciencesopc-coder/Quantin.git"
HOME_DIR=/opt/quantin
APP=$HOME_DIR/repo
ENV_DIR=/etc/quantin
ENV_FILE=$ENV_DIR/quantin.env

say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

say "1/6 System packages and security updates"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q git python3-venv python3-pip unattended-upgrades ufw >/dev/null
ufw allow OpenSSH >/dev/null && ufw --force enable >/dev/null
timedatectl set-timezone UTC

say "2/6 A separate 'quantin' user that runs the program (not root)"
id quantin >/dev/null 2>&1 || useradd --system --create-home --home-dir $HOME_DIR --shell /bin/bash quantin

say "3/6 GitHub access for the server (a deploy key that only works on the quantin repo)"
sudo -u quantin mkdir -p $HOME_DIR/.ssh
if [ ! -f $HOME_DIR/.ssh/id_ed25519 ]; then
  sudo -u quantin ssh-keygen -q -t ed25519 -N "" -C "quantin-server" -f $HOME_DIR/.ssh/id_ed25519
fi
sudo -u quantin bash -c "ssh-keyscan -t ed25519 github.com >> $HOME_DIR/.ssh/known_hosts 2>/dev/null; sort -u -o $HOME_DIR/.ssh/known_hosts $HOME_DIR/.ssh/known_hosts"
echo "Server's public deploy key (safe to share):"
cat $HOME_DIR/.ssh/id_ed25519.pub
if ! sudo -u quantin git ls-remote "$REPO_SSH" >/dev/null 2>&1; then
  echo
  echo "GitHub doesn't know this key yet. Add it: github.com/livalifesciencesopc-coder/Quantin -> Settings -> Deploy keys"
  echo "-> Add deploy key, title 'quantin-server', paste the line above, tick 'Allow write access', save."
  read -r -p "Press Enter once it's added... " _
  sudo -u quantin git ls-remote "$REPO_SSH" >/dev/null || { echo "Still no access. Check the key and run this script again."; exit 1; }
fi

say "4/6 Code and Python environment"
if [ ! -d $APP/.git ]; then sudo -u quantin git clone -q "$REPO_SSH" $APP; else sudo -u quantin git -C $APP pull -q --rebase; fi
sudo -u quantin git -C $APP config user.name "Quantin server"
sudo -u quantin git -C $APP config user.email "quantin-server@users.noreply.github.com"
sudo -u quantin git -C $APP config pull.rebase true
sudo -u quantin python3 -m venv $HOME_DIR/venv
sudo -u quantin $HOME_DIR/venv/bin/pip install -q --upgrade pip
sudo -u quantin $HOME_DIR/venv/bin/pip install -q -e "$APP[watch]"
sudo -u quantin mkdir -p $APP/data

say "5/6 Keys (typed here, stored only on this server, readable only by the quantin user)"
mkdir -p $ENV_DIR
ask() {  # ask NAME "question" secret(0/1)
  local name=$1 q=$2 secret=$3 cur=""
  [ -f $ENV_FILE ] && cur=$(grep -E "^$name=" $ENV_FILE | cut -d= -f2- || true)
  if [ -n "$cur" ]; then read -r -p "$q [already set, Enter to keep]: " v; else read -r -p "$q: " v; fi
  if [ "$secret" = 1 ] && [ -z "${v:-}" ] && [ -z "$cur" ]; then read -r -s -p "$q (hidden): " v; echo; fi
  echo "$name=${v:-$cur}" >> $ENV_FILE.new
}
rm -f $ENV_FILE.new
ask SEC_UA "SEC contact, e.g. 'Quantin research yourname@example.com' (SEC rules require a contact email)" 0
if [ -f /root/alpaca_keys.env ]; then
  echo "Using Alpaca keys from /root/alpaca_keys.env"
  grep -E '^ALPACA_(KEY_ID|SECRET_KEY)=' /root/alpaca_keys.env >> $ENV_FILE.new
  shred -u /root/alpaca_keys.env 2>/dev/null || rm -f /root/alpaca_keys.env
else
  read -r -s -p "Alpaca API key ID (hidden; Enter to keep current): " v; echo
  cur=$( [ -f $ENV_FILE ] && grep -E '^ALPACA_KEY_ID=' $ENV_FILE | cut -d= -f2- || true ); echo "ALPACA_KEY_ID=${v:-$cur}" >> $ENV_FILE.new
  read -r -s -p "Alpaca API secret key (hidden; Enter to keep current): " v; echo
  cur=$( [ -f $ENV_FILE ] && grep -E '^ALPACA_SECRET_KEY=' $ENV_FILE | cut -d= -f2- || true ); echo "ALPACA_SECRET_KEY=${v:-$cur}" >> $ENV_FILE.new
fi
read -r -s -p "Claude API key from platform.claude.com (hidden; Enter to keep current): " v; echo
cur=$( [ -f $ENV_FILE ] && grep -E '^ANTHROPIC_API_KEY=' $ENV_FILE | cut -d= -f2- || true ); echo "ANTHROPIC_API_KEY=${v:-$cur}" >> $ENV_FILE.new
ask NTFY_TOPIC "ntfy topic name (the long private name you subscribed to in the app)" 0
ask HEALTHCHECK_URL "healthchecks.io ping URL (Enter to skip)" 0
grep -q '^MONTHLY_BUDGET_USD=' $ENV_FILE.new || echo "MONTHLY_BUDGET_USD=100" >> $ENV_FILE.new
echo "QUANTIN_REPO=$APP" >> $ENV_FILE.new
mv $ENV_FILE.new $ENV_FILE
chown root:quantin $ENV_FILE && chmod 640 $ENV_FILE

say "6/6 Always-on service"
cp $APP/deploy/quantin-watch.service /etc/systemd/system/quantin-watch.service
systemctl daemon-reload
systemctl enable --now quantin-watch >/dev/null
systemctl restart quantin-watch
sleep 5
systemctl --no-pager --lines=15 status quantin-watch || true
echo
echo "Done. Quantin is running and will restart by itself after crashes and reboots."
echo "Live log:  journalctl -u quantin-watch -f"
