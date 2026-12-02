#!/usr/bin/env bash
set -euo pipefail
mode=${1:-dev}
case "$mode" in
  dev) export START_PHYSICS=false START_RENDERER=false START_BRIDGE=false ;;
  physics) export START_PHYSICS=true START_RENDERER=false START_BRIDGE=false ;;
  all) export START_PHYSICS=true START_RENDERER=true START_BRIDGE=true ;;
  *) exec "$@" ;;
esac
[[ $(id -u) == 0 ]] || { echo 'Entrypoint needs root to initialize SSH and drop service privileges.' >&2; exit 1; }
for d in data logs cache config renderer state; do
  install -d -o clover -g clover -m 0755 "/workspace/$d"
done
install -d -o clover -g clover -m 0700 /workspace/state/home /workspace/state/xdg
install -d -m 0700 /workspace/state/ssh
install -d -m 0755 /run/sshd
install -d -o clover -g clover -m 0700 /home/clover/.ssh
if [[ -n ${PUBLIC_KEY:-} ]]; then
  printf '%s\n' "$PUBLIC_KEY" > /home/clover/.ssh/authorized_keys
  chown clover:clover /home/clover/.ssh/authorized_keys
  chmod 0600 /home/clover/.ssh/authorized_keys
else
  echo 'PUBLIC_KEY is empty: SSH key login is unavailable. Use docker exec or the provider terminal.' >&2
fi
if [[ ! -f /workspace/state/ssh/ssh_host_ed25519_key ]]; then
  ssh-keygen -q -t ed25519 -N '' -f /workspace/state/ssh/ssh_host_ed25519_key
fi
cat > /run/clover-sshd.conf <<'EOF'
Port 22
HostKey /workspace/state/ssh/ssh_host_ed25519_key
PidFile /run/sshd.pid
AuthorizedKeysFile /home/clover/.ssh/authorized_keys
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
PubkeyAuthentication yes
UsePAM yes
AllowUsers clover
Subsystem sftp internal-sftp
EOF
settings=/workspace/config/airsim_settings.json
if [[ ! -f "$settings" ]]; then
  source_settings=/opt/clover/stack/catkin_ws/src/clover_vla_sim/config/airsim_settings.json
  if [ -f "$source_settings" ]; then
      cp "$source_settings" "$settings"
  else
      echo "WARNING: AirSim settings are missing. Configure the renderer before launching it." >&2
  fi
  if [ -f "$settings" ]; then
    if ! chown clover:clover "$settings"; then
        echo "WARNING: Could not change AirSim settings ownership; retaining existing permissions." >&2
    fi
  fi
fi
if [[ $mode == all && ! -f ${CLOVER_RENDER_EXE:-/workspace/renderer/Blocks.sh} ]]; then
  echo 'Missing Unreal launcher. Upload a matching packaged Linux Colosseum scene and set CLOVER_RENDER_EXE.' >&2
  exit 2
fi
exec /usr/bin/supervisord -n -c /etc/supervisor/clover.conf
