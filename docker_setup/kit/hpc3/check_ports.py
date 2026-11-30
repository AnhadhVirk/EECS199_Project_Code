#!/usr/bin/env python3
"""Fail if default single-Clover ports cannot currently be bound.
This is a best-effort check, not a reservation or multi-instance port allocator.
"""
import socket
checks = [(socket.SOCK_STREAM, p) for p in (11311, 11345, 41451, 4560)]
checks += [(socket.SOCK_DGRAM, p) for p in (14540, 14550, 14557, 14560)]
failed = []
for kind, port in checks:
    with socket.socket(socket.AF_INET, kind) as sock:
        try:
            sock.bind(('0.0.0.0', port))
        except OSError as error:
            failed.append(('TCP' if kind == socket.SOCK_STREAM else 'UDP', port, str(error)))
if failed:
    for protocol, port, reason in failed:
        print('{} {} unavailable: {}'.format(protocol, port, reason))
    raise SystemExit('Do not start this single-instance stack on occupied ports. See the guide.')
print('Default ports appear free now. This does not reserve them.')
