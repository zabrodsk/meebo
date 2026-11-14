#!/usr/bin/env bash
# Push the brain to the Verda VM and (re)start it as a systemd service.
#   ./deploy.sh          sync code + .env, install deps, restart
#   ./deploy.sh logs     follow the service log
set -euo pipefail
cd "$(dirname "$0")"
source deploy.env  # VM_HOST, VM_USER
TARGET="$VM_USER@$VM_HOST"
REMOTE_DIR="/opt/meebo/brain"

if [[ "${1:-}" == "logs" ]]; then
  exec ssh "$TARGET" "sudo journalctl -u meebo-brain -f -n 100"
fi

# Restarting the brain ends the meeting in progress. Refuse unless FORCE=1.
PHASE=$(curl -s -m 5 "http://$VM_HOST:8765/api/state" | python3 -c "import sys,json;print(json.load(sys.stdin).get('phase',''))" 2>/dev/null || true)
if [[ "$PHASE" == "meeting" && "${FORCE:-0}" != "1" ]]; then
  echo "A meeting is running on the VM; deploying would restart the brain and cut it off. End it first, or FORCE=1 ./deploy.sh" >&2
  exit 1
fi

ssh "$TARGET" "sudo mkdir -p $REMOTE_DIR && sudo chown \$(id -u):\$(id -g) /opt/meebo $REMOTE_DIR"
rsync -az --delete --exclude .venv --exclude data --exclude __pycache__ --exclude deploy.env --exclude dashboard ./ "$TARGET:$REMOTE_DIR/"
ssh "$TARGET" "chmod 600 $REMOTE_DIR/.env"

ssh "$TARGET" bash -s <<EOF
set -euo pipefail
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="\$HOME/.local/bin:\$PATH"
cd $REMOTE_DIR
uv venv --python 3.12 -q --allow-existing
uv pip install -q -e '.[calendar]'
sudo tee /etc/systemd/system/meebo-brain.service >/dev/null <<UNIT
[Unit]
Description=Meebo brain
After=network-online.target
Wants=network-online.target

[Service]
User=\$(id -un)
WorkingDirectory=$REMOTE_DIR
ExecStart=$REMOTE_DIR/.venv/bin/python -m meebo.server
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now meebo-brain
sudo systemctl restart meebo-brain
if command -v ufw >/dev/null && sudo ufw status | grep -q active; then sudo ufw allow 8765/tcp; fi
sleep 2
systemctl is-active meebo-brain
curl -s -o /dev/null -w 'dashboard http %{http_code}\n' http://127.0.0.1:8765/
EOF
echo "Dashboard: http://$VM_HOST:8765/   Box URL: ws://$VM_HOST:8765/ws/device"
