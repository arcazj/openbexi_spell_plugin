#!/usr/local/bin/python
"""Select a nonoverlapping IPv4 subnet for qualification-owned Docker networks."""
import hashlib
import os
import subprocess
import sys

binary = "/usr/local/bin/docker"
args = sys.argv[1:]
if args[:2] != ["network", "create"] or not args[-1].startswith("spell-v08-"):
    os.execv(binary, [binary, *args])
name = args[-1]
seed = int.from_bytes(hashlib.sha256(name.encode()).digest()[:2], "big")
for offset in range(192):
    subnet = "10.233.%d.0/24" % (1 + ((seed + offset) % 239))
    run = subprocess.run([binary, *args[:-1], "--subnet", subnet, name], capture_output=True)
    if run.returncode == 0:
        sys.stdout.buffer.write(run.stdout)
        with open("/tmp/portal-lab-network-log", "a") as log:
            print(name, subnet, file=log)
        sys.exit(0)
    if b"overlap" not in run.stderr.lower():
        sys.stderr.buffer.write(run.stderr)
        sys.exit(run.returncode)
sys.exit(1)
