#!/usr/bin/env bash
set -euo pipefail
for d in data models checkpoints logs cache config code assets; do
  install -d -o trainer -g trainer /workspace/"$d"
done
install -d -m 0755 /run/sshd
install -d -m 0700 /workspace/ssh-host-keys
install -d -m 0700 -o trainer -g trainer /home/trainer/.ssh
if [[ -n ${PUBLIC_KEY:-} ]]; then
  printf '%s\n' "$PUBLIC_KEY" > /home/trainer/.ssh/authorized_keys
  chown trainer:trainer /home/trainer/.ssh/authorized_keys
  chmod 0600 /home/trainer/.ssh/authorized_keys
  if [[ ! -f /workspace/ssh-host-keys/host ]]; then
    ssh-keygen -q -t ed25519 -N '' -f /workspace/ssh-host-keys/host
  fi
  /usr/sbin/sshd -o HostKey=/workspace/ssh-host-keys/host     -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no     -o PermitRootLogin=no -o AllowUsers=trainer -o UsePAM=yes
fi
# Runtime commands run as ordinary user; use absolute interpreter paths in SSH sessions.
exec runuser -u trainer -- "$@"
