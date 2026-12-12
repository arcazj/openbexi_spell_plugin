from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
import uuid

import pytest
import test_authority as authority_tests
from openbexi_spell_server.contracts import Fault
from openbexi_spell_server.portal_schedule import Calendar, MINUTE, now_ms


admission_authority = authority_tests.authority


def test_monitor_race_lease_replay_and_terminal(admission_authority):
    authority = admission_authority
    clock = [999.0]
    authority.clock = lambda: clock[0]
    execution = authority_tests.Client(authority, "alice").reserve()["id"]
    seats = authority.monitors
    payload = {"execution_id": execution}
    assert seats.handle("bob", "monitor.join", payload)["monitors"] == 1
    assert seats.handle("bob", "monitor.join", payload)["monitors"] == 1
    barrier = Barrier(2)

    def race(subject):
        barrier.wait()
        try:
            seats.handle(subject, "monitor.join", payload)
            return subject
        except Fault as err:
            assert err.code == "monitoring_full"

    with ThreadPoolExecutor(2) as pool:
        winners = list(filter(None, pool.map(race, ["carol", "dana"])))
    assert len(winners) == 1
    loser = ({"dana", "carol"} - set(winners)).pop()

    def events(subject):
        return authority.store.execution_events(0, 32, subject=subject)["events"]

    assert events(winners[0]) and not events(loser)
    seats.handle("bob", "monitor.leave", payload)
    seats.handle(loser, "monitor.join", payload)
    clock[0] += 31
    assert not events(loser)
    with pytest.raises(Fault, match="monitor_lease_expired"):
        seats.handle(loser, "monitor.renew", payload)
    seats.handle("bob", "monitor.join", payload)
    with authority.store.transaction():
        seats.transfer(execution, "alice", "bob")
        assert seats.members(execution) == {"alice"}
        seats.finish(execution)
    clock[0] += 60
    assert seats.members(execution) == {"alice"}


def calendars(tmp_path):
    path = tmp_path / "calendar.sqlite"
    return [
        Calendar(path, k, dict(satellite=k, service=["shared", "other"], resource=["rx"]))
        for k in ("A", "B")
    ]


def booking(calendar, at, priority=50, tolerance=0, procedure="p", **overrides):
    catalog = SimpleNamespace(
        entries={p: {"source_revision": "a" * 40, "source_sha256": "b" * 64} for p in ("p", "q")}
    )
    plan = dict(
        procedure=procedure,
        source_revision="a" * 40,
        mode="at",
        time=at,
        duration=10 * MINUTE,
        tolerance=tolerance,
        priority=priority,
        latest_end=None,
        type="CMD",
        service="shared",
        resource="rx",
        exclusive=True,
    )
    plan.update(overrides)

    def handle(action, payload, key=None):
        return calendar.handle(
            "alice", action, key or str(uuid.uuid4()), payload, catalog, lambda *_: None
        )

    return handle, dict(plan=plan, connection="session", pickup="a" * 64)


def test_concurrent_contexts_and_edit_history(tmp_path):
    a, b = calendars(tmp_path)
    when = now_ms() + 3600000
    low, low_input = booking(a, when, tolerance=10 * MINUTE)
    high, high_input = booking(b, when, priority=1)
    first = low("schedule.create", low_input)
    assert high("schedule.create", high_input)["start"] == when
    moved = low("schedule.list", {})["bookings"][0]
    assert moved["start"] == when + 10 * MINUTE and moved["requested"] == when
    assert len(low("schedule.history", {"id": first["id"]})["changes"]) == 2
    with pytest.raises(Fault, match="schedule_revision_conflict"):
        low("schedule.cancel", dict(id=first["id"], revision=first["revision"]))
    low("schedule.cancel", dict(id=first["id"], revision=moved["revision"]))
    report = low("schedule.preview", {"plan": dict(low_input["plan"], tolerance=0)})
    assert report["conflict"] == dict(
        rule="shared_service", resource="shared", start=when, end=when + 10 * MINUTE
    )
    fixed = low("schedule.create", dict(low_input, plan=dict(low_input["plan"], tolerance=0)))
    assert fixed["state"] == "Conflict"
    with pytest.raises(Fault):
        low("schedule.preview", {"plan": dict(low_input["plan"], priority=False)})
    restored = Calendar(a.path, "A", a.profile)
    with restored.transaction() as db:
        assert restored.get(db, fixed["id"])["state"] == "Conflict"
    assert not {"connection", "pickup", "reserve_key"} & fixed.keys()


def test_simultaneous_requests_and_overrun(tmp_path):
    a, b = calendars(tmp_path)
    at = now_ms() + 60000
    calls = [booking(c, at) for c in (a, b)]
    barrier = Barrier(2)

    def create(pair):
        f, payload = pair
        barrier.wait()
        return f("schedule.create", payload, "original")

    with ThreadPoolExecutor(2) as pool:
        rows = list(pool.map(create, calls))
    assert sorted(r["state"] for r in rows) == ["Booked", "Conflict"]
    for (handle, payload), row in zip(calls, rows):
        assert handle("schedule.create", payload, "original") == row
    winner = next(r for r in rows if r["state"] == "Booked")
    with a.transaction() as db:
        winner["state"] = "Running"
        a.save(db, winner, "test observed overrun")
    later = at + 12 * MINUTE
    trial = dict(winner, id="different", satellite="outside", procedure="q", start=later)
    with b.transaction() as db:
        assert not b.due(db, trial, later)
        assert b.due(db, dict(trial, service="other"), later)
