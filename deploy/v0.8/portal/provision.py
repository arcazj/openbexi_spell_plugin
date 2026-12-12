"""Provision the named, private Compose volume once. Reuse it across restarts."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess

from openbexi_spell_server.contracts import digest
from openbexi_spell_server.snapshots import git_manifest

ROOT = Path("/deployment")
SATELLITES = {"a": "SAT-A", "b": "SAT-B"}
COUNT = int(os.getenv("WORKER_COUNT", "2"))
if not 2 <= COUNT <= 10:
    raise ValueError("Supply between two and ten single-use worker slots")
SLOTS = ("one", "two", *(f"slot-{n}" for n in range(3, COUNT + 1)))
QUALIFICATION_CATALOG = os.getenv("QUALIFICATION_CATALOG", "0") == "1"
USERS = ("alice", "bob", "carol", "dana")
IMAGE = os.environ["WORKER_DIGEST"]
PORT = int(os.environ["PORTAL_PORT"])
HOST_WITNESS = os.getenv("HOST_WITNESS", "0") == "1"


def run(*args, **kwargs):
    return subprocess.run(
        args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs
    ).stdout


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def main():
    os.umask(0o077)
    marker = ROOT / "provisioned.json"
    if marker.exists():
        existing = json.loads(marker.read_text())
        if (
            existing["port"],
            existing["worker"],
            existing.get("host_witness", False),
            existing.get("slots", 2),
            existing.get("qualification_catalog", False),
        ) != (PORT, IMAGE, HOST_WITNESS, COUNT, QUALIFICATION_CATALOG):
            raise RuntimeError("Deployment identity differs from this volume")
        return
    if any(ROOT.iterdir()):
        raise RuntimeError(
            "Incomplete provisioning volume. Inspect it before recovery."
        )
    root = ROOT
    ca = root / "issuer"
    ca.mkdir()
    names = ["gateway", "listener", *USERS]
    for name in SATELLITES:
        names += ["context-" + name, *["worker-" + name + "-" + slot for slot in SLOTS]]
        if HOST_WITNESS:
            names.append("witness-" + name)

    def openssl(*args):
        return run("openssl", *args, cwd=ca)

    openssl(
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-days",
        "30",
        "-subj",
        "/CN=OpenBEXI portal qualification CA",
        "-addext",
        "basicConstraints=critical,CA:TRUE",
        "-addext",
        "keyUsage=critical,keyCertSign,cRLSign",
        "-keyout",
        "ca.key",
        "-out",
        "ca.pem",
    )
    pins = {}
    for role in names:
        dest = root / role
        dest.mkdir()
        (ca / "extensions").write_text(
            f"subjectAltName=DNS:{role},DNS:localhost,IP:127.0.0.1\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth,clientAuth\n"
        )
        openssl(
            "req",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-subj",
            "/CN=" + role,
            "-keyout",
            dest / "tls.key",
            "-out",
            "leaf.csr",
        )
        openssl(
            "x509",
            "-req",
            "-in",
            "leaf.csr",
            "-CA",
            "ca.pem",
            "-CAkey",
            "ca.key",
            "-CAcreateserial",
            "-days",
            "30",
            "-extfile",
            "extensions",
            "-out",
            dest / "tls.pem",
        )
        shutil.copyfile(ca / "ca.pem", dest / "ca.pem")
        pins[role] = hashlib.sha256(
            ssl.PEM_cert_to_DER_cert((dest / "tls.pem").read_text())
        ).hexdigest()
        if role in USERS:
            openssl(
                "pkcs12",
                "-export",
                "-out",
                dest / (role + ".p12"),
                "-inkey",
                dest / "tls.key",
                "-in",
                dest / "tls.pem",
                "-certfile",
                "ca.pem",
                "-passout",
                "pass:",
            )
    git = root / "git"
    snapshot = root / "source"
    shutil.copytree("/opt/portal/procedures", git)
    if QUALIFICATION_CATALOG:
        for n in range(1, 11):
            (git / f"qualification_{n:02d}.py").write_text(
                f'"""Qualification procedure {n} holds its distinct native execution for 15 seconds."""\nimport time\ntime.sleep(15)\n'
            )
    shutil.copytree(git, snapshot)
    run("git", "init", "-q", git)
    run("git", "-C", git, "add", ".")
    run(
        "git",
        "-C",
        git,
        "-c",
        "user.name=Simulator",
        "-c",
        "user.email=simulator@localhost",
        "commit",
        "-qm",
        "Approved simulator procedures",
        env=dict(
            os.environ,
            GIT_AUTHOR_DATE="2026-12-11T00:00:00Z",
            GIT_COMMITTER_DATE="2026-12-11T00:00:00Z",
        ),
    )
    rev = run("git", "-C", git, "rev-parse", "HEAD").decode().strip()
    tls = dict(
        ca="/credentials/ca.pem",
        certificate="/credentials/tls.pem",
        key="/credentials/tls.key",
    )
    common = dict(tls, bind="0.0.0.0", port=9443, max_handlers=32)
    readers = ["context:read", "execution:read", "dss:read"]
    planners = readers + [
        "execution:start",
        "execution:control",
        "execution:request_control",
        "schedule:write",
    ]
    subjects = {
        "alice": planners + ["dss:control"],
        "bob": planners,
        "carol": readers,
        "dana": readers,
    }
    (root / "calendar").mkdir()
    for letter, sat in SATELLITES.items():
        name = "context-" + letter
        (root / ("state-" + letter)).mkdir()
        (root / ("dss-" + letter)).mkdir()
        approved = {}
        images = {}
        for file in sorted(snapshot.glob("*.py")):
            manifest = git_manifest(git, rev, file.name)
            approved[file.stem] = dict(
                repository="/git",
                revision=rev,
                entrypoint=file.name,
                runtime_image=IMAGE,
                driver_binding="context-audit",
                aliases=[],
            )
            images[digest(manifest)] = "/source"
        workers = {}
        peers = {}
        audits = {}
        host = {}
        if HOST_WITNESS:
            host = dict(
                native_pause="host-freeze-candidate",
                host_settlement=dict(
                    profile="single-host-terminal-candidate",
                    fingerprint=pins["witness-" + letter],
                ),
            )
            write(
                root / ("witness-" + letter) / "config.json",
                dict(
                    context_fingerprint=pins[name],
                    context_url="https://" + name + ":9443",
                    context_id=sat,
                ),
            )
        for slot in SLOTS:
            role = f"worker-{letter}-{slot}"
            workers[slot] = role + "-1"
            peers[pins[role]] = dict(slot=slot, incarnation=workers[slot])
            audits[slot] = "/audits/" + slot
            (root / ("audit-" + letter + "-" + slot)).mkdir()
            control = root / ("control-" + letter + "-" + slot)
            control.mkdir()
            write(
                root / role / "config.json",
                dict(
                    assigned=dict(
                        tls,
                        context_url="https://" + name + ":9443",
                        context_fingerprint=pins[name],
                        context_id=sat,
                        worker_slot=slot,
                        worker_incarnation=workers[slot],
                        runtime_image=IMAGE,
                        snapshots=images,
                    ),
                    native_prompts=True,
                    **({"native_handoff": "host-freeze-epoch"} if HOST_WITNESS else {}),
                ),
            )
        write(
            root / name / "config.json",
            dict(
                common,
                allowed_hosts=[name + ":9443"],
                context_id=sat,
                state_directory="/state",
                listener_fingerprint=pins["listener"],
                subjects=subjects,
                worker_slots=workers,
                worker_credentials=dict(
                    profile="single-host-preflight", identities=peers
                ),
                approved_sources=approved,
                worker_launch="assigned-single-use",
                native_children="admission-only",
                native_controls="run-journal",
                native_commands="owner-terminal-candidate",
                native_prompts="owner-reply-candidate",
                **host,
                portal=dict(
                    satellite=sat,
                    calendar="/calendar/bookings.sqlite",
                    service=["Antenna-1", "Antenna-2"],
                    resource=["Receiver-A", "Receiver-B"],
                    dss_origin="http://dss-" + letter + ":8085",
                    audit_slots=audits,
                ),
            ),
        )
    contexts = {
        sat: dict(url=f"https://context-{k}:9443", fingerprint=pins["context-" + k])
        for k, sat in SATELLITES.items()
    }
    write(
        root / "listener/config.json",
        dict(
            common,
            allowed_hosts=["listener:9443"],
            edge_fingerprint=pins["gateway"],
            identities={pins[n]: n for n in USERS},
            scopes={n: list(contexts) if n != "dana" else ["SAT-A"] for n in USERS},
            contexts=contexts,
            native_command_contexts=list(contexts),
            native_launch_contexts=list(contexts),
        ),
    )
    origin = f"127.0.0.1:{PORT}"
    write(
        root / "gateway/config.json",
        dict(
            common,
            allowed_hosts=[origin],
            browser_origin="https://" + origin,
            listener_url="https://listener:9443",
            listener_fingerprint=pins["listener"],
            clients=[pins[n] for n in USERS],
        ),
    )
    for path in root.iterdir():
        if path == ca:
            continue
        for current, dirs, files in os.walk(path):
            os.chown(current, 10003, 10003)
            for f in files:
                os.chown(Path(current) / f, 10003, 10003)
    write(
        marker,
        {
            "port": PORT,
            "worker": IMAGE,
            "host_witness": HOST_WITNESS,
            "slots": COUNT,
            "qualification_catalog": QUALIFICATION_CATALOG,
        },
    )


if __name__ == "__main__":
    main()
