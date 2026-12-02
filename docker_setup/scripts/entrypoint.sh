#!/usr/bin/env bash
set -euo pipefail

mode=${1:-dev}

case "$mode" in
  dev)
    export START_PHYSICS=false START_RENDERER=false START_BRIDGE=false
    ;;
  physics)
    export START_PHYSICS=true START_RENDERER=false START_BRIDGE=false
    ;;
  all)
    export START_PHYSICS=true START_RENDERER=true START_BRIDGE=true
    ;;
  *)
    exec "$@"
    ;;
esac

if [[ $(id -u) != 0 ]]; then
  echo "ERROR: Entrypoint must start as root; services run as clover." >&2
  exit 1
fi

# Mounted storage may reject chown even when it is writable.
prepare_workspace_dir() {
  local directory=$1
  mkdir -p "$directory"

  if ! chown clover:clover "$directory" 2>/dev/null; then
    echo "WARNING: Retaining existing ownership of $directory." >&2
  fi

  if ! runuser -u clover -- bash -c \
    'p=$(mktemp "$1/.clover-write-test.XXXXXX") && rm -- "$p"' \
    bash "$directory"; then
    echo "ERROR: clover cannot write to $directory." >&2
    echo "Check the mounted volume permissions or use ordinary Pod storage." >&2
    exit 1
  fi
}

for directory in data logs cache config renderer state state/home; do
  prepare_workspace_dir "/workspace/$directory"
done

# Runtime and SSH security files stay on the container filesystem.
install -d -m 0755 /run/sshd
install -d -o clover -g clover -m 0700 /workspace/state/xdg
install -d -o clover -g clover -m 0700 /home/clover/.ssh

public_key=${PUBLIC_KEY:-${SSH_PUBLIC_KEY:-}}

if [[ -n "$public_key" ]]; then
  printf '%s\n' "$public_key" |
    tr -d '\r' > /home/clover/.ssh/authorized_keys
  chown clover:clover /home/clover/.ssh/authorized_keys
  chmod 0600 /home/clover/.ssh/authorized_keys
elif [[ ! -s /home/clover/.ssh/authorized_keys ]]; then
  echo "WARNING: Set PUBLIC_KEY to enable direct SSH login as clover." >&2
fi

# Generate missing host keys without replacing existing ones.
ssh-keygen -A

cat > /run/clover-sshd.conf <<'EOF'
Port 22
HostKey /etc/ssh/ssh_host_ed25519_key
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

/usr/sbin/sshd -t -f /run/clover-sshd.conf

settings=/workspace/config/airsim_settings.json

if [[ ! -s "$settings" ]]; then
  for source_settings in \
    /opt/clover/stack/catkin_ws/src/clover_vla_sim/config/airsim_settings.json \
    /opt/clover-kit/clover_vla_sim/config/airsim_settings.json
  do
    if [[ -s "$source_settings" ]]; then
      # Create the file as its intended reader, without requiring chown.
      runuser -u clover -- cp "$source_settings" "$settings"
      break
    fi
  done
fi

if [[ -s "$settings" ]]; then
  runuser -u clover -- python3 -m json.tool "$settings" >/dev/null
elif [[ "$mode" == all ]]; then
  echo "ERROR: Missing $settings; restore the complete clover_vla_sim package." >&2
  exit 1
else
  echo "WARNING: AirSim settings are missing; rendering is unavailable." >&2
fi

if [[ "$mode" == physics || "$mode" == all ]]; then
  launch=/opt/clover/stack/catkin_ws/src/clover_vla_sim/launch/simulator.launch
  if [[ ! -r "$launch" ]]; then
    echo "ERROR: Missing $launch; restore the complete package and rebuild." >&2
    exit 1
  fi
fi

if [[ "$mode" == all ]]; then
  renderer=${CLOVER_RENDER_EXE:-/workspace/renderer/Blocks.sh}
  if ! runuser -u clover -- test -r "$renderer"; then
    echo "ERROR: Missing or unreadable renderer launcher: $renderer" >&2
    exit 1
  fi
fi

exec /usr/bin/supervisord -n -c /etc/supervisor/clover.conf 