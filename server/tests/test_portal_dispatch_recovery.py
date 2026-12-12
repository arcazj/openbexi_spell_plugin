from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import uuid

import pytest

from openbexi_spell_server.contracts import Actor, Fault
from openbexi_spell_server.portal import OperatorPortal
from openbexi_spell_server.services import Context
from openbexi_spell_server.store import ContextStore
from openbexi_spell_server.worker import wait_for_assignment
from test_services import ALL, serving


@pytest.fixture
def dispatch(tmp_path, source, pki):
    with ExitStack() as stack:
        store = ContextStore(tmp_path / "context", "A")
        stack.callback(store.close)
        context = Context(
            store,
            pki["listener"]["pin"],
            {"alice": [*ALL, "schedule:write"]},
            worker_slots={"one": "incarnation-one"},
            approved_sources=source["config"],
            worker_credentials={
                "profile": "single-host-preflight",
                "identities": {
                    pki["worker"]["pin"]: {"slot": "one", "incarnation": "incarnation-one"}
                },
            },
            worker_launch="assigned-single-use",
            native_children="admission-only",
            native_controls="run-journal",
            native_commands="owner-queue",
        )
        stack.callback(context.close)
        server = stack.enter_context(serving(context, pki["context-a"]["server"]))
        portal = OperatorPortal(
            context,
            dict(
                satellite="A",
                service=["service"],
                resource=["rx"],
                calendar=str(tmp_path / "calendar"),
                dss_origin="http://localhost",
                audit_slots={},
            ),
        )
        # Advance the real scheduler at deterministic points on either side of each injected fault.
        portal.close()
        portal.stop.clear()
        source_entry = context.catalog.entries["procedure"]
        worker = dict(
            ca=str(pki["ca"]),
            certificate=str(pki["worker"]["cert"]),
            key=str(pki["worker"]["key"]),
            context_url=f"https://localhost:{server.server_port}",
            context_fingerprint=pki["context-a"]["pin"],
            context_id="A",
            worker_slot="one",
            worker_incarnation="incarnation-one",
            runtime_image=source_entry["runtime_image"],
            snapshots={source_entry["source_sha256"]: str(source["directory"])},
        )
        connection = context.authority.mutate("alice", "session.open", "session", {})[
            "connection_id"
        ]
        booking = portal.handle(
            context.subjects["alice"],
            "schedule.create",
            str(uuid.uuid4()),
            dict(
                connection=connection,
                pickup="f" * 64,
                plan=dict(
                    procedure="procedure",
                    source_revision=source_entry["source_revision"],
                    mode="delay",
                    time=0,
                    duration=60000,
                    tolerance=60000,
                    latest_end=None,
                    priority=1,
                    type="CMD",
                    service="service",
                    resource="rx",
                    exclusive=True,
                ),
            ),
        )
        yield context, portal, booking["id"], worker


def test_due_time_permission_revocation(dispatch):
    context, portal, key, _ = dispatch
    context.subjects["alice"] = Actor("alice", frozenset(ALL))
    portal.dispatch(key)
    with portal.calendar.transaction() as db:
        row = portal.calendar.get(db, key)
    assert row["state"] == "Revoked" and row["execution_id"] is None
    assert context.store.db.execute("SELECT COUNT(*) FROM executions").fetchone()[0] == 0


def test_lost_native_launch_acknowledgment_preserves_single_assignment(dispatch, monkeypatch):
    context, portal, key, worker = dispatch
    launch = context.assigned_launch.controller
    granted = []

    def lose_ack(owner, method, request_id, proof):
        result = launch(owner, method, request_id, proof)
        if method == "execution.launch":
            granted.append(result)
            raise Fault(503, "launch_acknowledgment_lost")
        return result

    monkeypatch.setattr(context.assigned_launch, "controller", lose_ack)
    with ThreadPoolExecutor(1) as pool:
        received = pool.submit(wait_for_assignment, worker, lambda path: path)
        portal.dispatch(key)
        assignment, _, _ = received.result(timeout=8)
    for _ in range(3):
        with portal.calendar.transaction() as db:
            row = portal.calendar.get(db, key)
        portal.reconcile(row)
        portal.dispatch(key)
    assert row["state"] == "Uncertain" and row["execution_id"] == assignment["execution_id"]
    assert len(granted) == 1 and granted[0]["execution_id"] == row["execution_id"]
    assert context.store.db.execute("SELECT COUNT(*) FROM executions").fetchone()[0] == 1
