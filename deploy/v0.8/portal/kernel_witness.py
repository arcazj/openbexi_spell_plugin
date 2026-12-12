"""Hold Linux pidfds for one named worker cgroup through freeze and exit."""

import hashlib
import json
import os
from pathlib import Path
import re
import select
import sys


def main():
    container, initial = sys.argv[1:]
    if not re.fullmatch("[0-9a-f]{64}", container) or not initial.isdecimal():
        raise ValueError("Invalid worker identity")
    cgroup = Path("/proc", initial, "cgroup").read_text().strip()
    if not cgroup.startswith("0::/") or Path(cgroup).name not in (
        container,
        "docker-" + container + ".scope",
    ):
        raise ValueError("PID does not belong to the expected worker cgroup")
    root = Path("/sys/fs/cgroup") / cgroup[4:]
    handles = {}

    def take_snapshot():
        pids = {int(x) for x in (root / "cgroup.procs").read_text().split()}
        if int(initial) not in pids or not 1 <= len(pids) <= 512:
            raise ValueError("Incomplete worker process roster")
        for pid in pids:
            if pid not in handles:
                handles[pid] = os.pidfd_open(pid)
        return pids

    take_snapshot()
    print(json.dumps({"result": "ready"}), flush=True)
    for line in sys.stdin:
        try:
            message = json.loads(line)
            action = message["action"]
            if action == "exit":
                count = sum(
                    bool(select.select([fd], [], [], 0)[0]) for fd in handles.values()
                )
                result = dict(original_handles=len(handles), exited_handles=count)
            elif action == "freeze":
                if (
                    dict(
                        row.split()
                        for row in (root / "cgroup.events").read_text().splitlines()
                    ).get("frozen")
                    != "1"
                ):
                    raise ValueError("Kernel freeze unconfirmed")
                pids = take_snapshot()
                if any(select.select([handles[p]], [], [], 0)[0] for p in pids):
                    raise ValueError("Worker changed during kernel inspection")
                namespaces = {}
                for pid in pids:
                    proc = Path("/proc", str(pid))
                    nspid = next(
                        row
                        for row in (proc / "status").read_text().splitlines()
                        if row.startswith("NSpid:")
                    )
                    namespaces[int(nspid.split()[-1])] = proc
                bindings = []
                for member in message["members"]:
                    proc = namespaces[member["pid"]]
                    stats = (proc / "stat").read_text()
                    ticks = int(stats[stats.rfind(")") + 2 :].split()[19])
                    if (
                        ticks != member["start_ticks"]
                        or hashlib.sha256((proc / "exe").read_bytes()).hexdigest()
                        != member["executable_sha256"]
                    ):
                        raise ValueError("Original Executor identity differs")
                    bindings.append(member["binding_hash"])
                result = dict(
                    original_handles=len(pids),
                    alive_handles=len(pids),
                    frozen=True,
                    member_bindings=sorted(bindings),
                )
            else:
                raise ValueError("Unknown kernel request")
            print(json.dumps({"result": result}), flush=True)
        except (OSError, ValueError, KeyError, StopIteration) as error:
            print(json.dumps({"error": str(error)}), flush=True)


if __name__ == "__main__":
    main()
