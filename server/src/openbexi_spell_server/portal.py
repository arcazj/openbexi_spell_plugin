"""Context-owned schedule dispatch using the real assigned-worker start protocol."""

import hashlib
import hmac
import json
import logging
from concurrent.futures import ThreadPoolExecutor
import threading
import time
from pathlib import Path

from .contracts import Fault, exact, identifier
from .portal_dss import SimulatorConsole
from .portal_schedule import ACTIVE, PENDING, Calendar, now_ms


class OperatorPortal:
    def __init__(self, context, config):
        exact(config, {"satellite", "calendar", "service", "resource", "dss_origin", "audit_slots"})
        self.context = context
        self.metadata = {k: config[k] for k in ("satellite", "service", "resource")}
        identifier(config["satellite"])
        for name in ("service", "resource"):
            if type(config[name]) is not list or not 1 <= len(config[name]) <= 32:
                raise ValueError("Configure the satellite's available resources")
            for entry in config[name]:
                identifier(entry)
        self.audit_slots = {identifier(k): Path(v) for k, v in config["audit_slots"].items()}
        self.dss = SimulatorConsole(config["dss_origin"])
        self.calendar = Calendar(config["calendar"], context.store.context_id, self.metadata)
        self.receipts: dict = {}
        self.receipt_lock = threading.Lock()
        self.stop = threading.Event()
        self.pool = ThreadPoolExecutor(max_workers=10, thread_name_prefix="scheduled-start")
        self.in_flight = {}
        self.thread = threading.Thread(target=self.work, name="procedure-calendar", daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join()
        self.pool.shutdown(wait=True, cancel_futures=True)

    def check_binding(self, subject, connection):
        identifier(connection)
        with self.context.store.transaction(write=False):
            self.context.authority._session(subject, connection)

    def host_inventory(self):
        store = self.context.store
        with store.transaction(write=False):
            query = """SELECT e.id,e.worker_slot AS slot,e.start_binding,e.lifecycle,e.control_state,
                     e.authority_incarnation AS incarnation,s.state AS settlement,
                     h.state AS handoff,h.resume_id,r.native_status
                     FROM executions e LEFT JOIN terminal_settlements s ON s.execution_id=e.id
                     LEFT JOIN live_handoffs h ON h.execution_id=e.id
                     LEFT JOIN assigned_native_results r ON r.execution_id=e.id
                     WHERE e.authority_incarnation=? AND (s.state IS NULL OR s.state IN ('BOUND','FENCED','SETTLED'))
                     ORDER BY e.rowid"""
            rows = []
            for record in store.db.execute(query, (store.incarnation,)):
                item = dict(record)
                binding = json.loads(item.pop("start_binding") or "{}")
                item["runtime_epoch"] = binding.get("request_id")
                rows.append(item)
            unused = [
                r[0]
                for r in store.db.execute(
                    "SELECT slot FROM workers w WHERE spent=0 AND NOT EXISTS "
                    "(SELECT 1 FROM executions e WHERE e.worker_slot=w.slot)"
                )
            ]
            return {"executions": rows, "unused_slots": unused}

    def handle(self, actor, action, key, payload):
        if action == "schedule.simulate":
            from openbexi_timeline_resolver.planning import arrange
            from openbexi_timeline_resolver.scenarios import fixture_rows, scenarios

            exact(payload, {"name"})
            group = scenarios().get(identifier(payload["name"]))
            if group is None:
                raise Fault(400, "invalid_schedule")
            rows = fixture_rows(group, now_ms())
            slots, conflicts = arrange([], rows)
            return {
                "drafts": [
                    dict(
                        id=r["id"],
                        requested=r["start"],
                        proposed=slots.get(r["id"], [None])[0],
                        conflict=conflicts.get(r["id"]),
                    )
                    for r in rows
                ]
            }
        if action == "dss.state":
            exact(payload, set())
            return self.dss.state()
        if action == "dss.control":
            return self.dss.control(payload)
        if action == "schedule.controls":
            exact(payload, {"id", "secret", "connection"})
            self.check_binding(actor.subject, payload["connection"])
            with self.calendar.transaction() as db:
                row = self.calendar.get(db, identifier(payload["id"]))
            supplied = hashlib.sha256(identifier(payload["secret"]).encode()).hexdigest()
            if (
                row["owner"] != actor.subject
                or row["connection"] != payload["connection"]
                or not hmac.compare_digest(row["pickup"], supplied)
            ):
                raise Fault(403, "schedule_owner_required")
            with self.receipt_lock:
                return {"control": self.receipts.pop(row["id"], None)}
        if action not in ("schedule.list", "schedule.history"):
            actor.require("execution:start")
            actor.require("execution:control")
            if self.context.catalog is None or self.context.assigned_launch is None:
                raise Fault(409, "schedule_unavailable")
        return self.calendar.handle(
            actor.subject, action, key, payload, self.context.catalog, self.check_binding
        )

    def work(self):
        while not self.stop.wait(0.2):
            try:
                with self.calendar.transaction() as db:
                    rows = self.calendar.rows(db, local=True)
                for row in rows:
                    if self.stop.is_set():
                        return
                    key = row["id"]
                    future = self.in_flight.get(key)
                    if future:
                        if not future.done():
                            continue
                        del self.in_flight[key]
                        future.result()
                        continue
                    if row["state"] in ACTIVE:
                        self.reconcile(row)
                    elif row["state"] in PENDING and row["start"] <= now_ms():
                        if len(self.in_flight) < 10:
                            self.in_flight[key] = self.pool.submit(self.dispatch, key)
            except Exception:
                logging.exception("Schedule polling failed")
                self.stop.wait(1)

    def record(self, key, state, note, **fields):
        with self.calendar.transaction() as db:
            row = self.calendar.get(db, key)
            if row["state"] != state or any(row.get(k) != v for k, v in fields.items()):
                row.update(fields, state=state)
                self.calendar.save(db, row, note)

    def reconcile(self, row):
        authority = self.context.authority
        execution = row["execution_id"]
        with self.context.store.transaction(write=False):
            db = self.context.store.db
            if not execution:
                trace = db.execute(
                    "SELECT result FROM authority_requests WHERE subject=? AND method='execution.reserve' AND key=?",
                    (row["owner"], row["reserve_key"]),
                ).fetchone()
                execution = json.loads(trace[0])["id"] if trace else None
            current = authority._execution(execution) if execution else None
            result = (
                db.execute(
                    "SELECT native_status FROM assigned_native_results WHERE execution_id=?",
                    (execution,),
                ).fetchone()
                if current is not None and self.context.assigned_launch
                else None
            )
            command = db.execute(
                "SELECT state FROM native_owner_commands WHERE execution_id=? AND command_id=?",
                (execution, row.get("initial_command")),
            ).fetchone()
            settlement = (
                self.context.settlement.public_snapshot(execution)
                if execution and self.context.settlement
                else None
            )
        if result:
            pending = self.context.settlement is not None and (
                not settlement or settlement["state"] != "RELEASED"
            )
            self.record(
                row["id"],
                "Awaiting settlement" if pending else result[0],
                "native root result",
                execution_id=execution,
                actual_start=row["actual_start"] or now_ms(),
                actual_end=row.get("actual_end") or now_ms(),
                native_result=result[0],
            )
            with self.receipt_lock:
                self.receipts.pop(row["id"], None)
        elif current is None or current["control_state"] == "RECOVERY_REQUIRED":
            self.record(
                row["id"], "Uncertain", "authority requires reconciliation", execution_id=execution
            )
        elif command and command[0] == "EXECUTION_UNPROVEN" and not row["actual_start"]:
            self.record(
                row["id"],
                "Running",
                "native Executor consumed initial RUN",
                execution_id=execution,
                actual_start=now_ms(),
            )
        elif row["state"] == "Preparing" or (row["state"] == "Starting" and not command):
            self.record(
                row["id"],
                "Uncertain",
                "interrupted start requires reconciliation",
                execution_id=execution,
            )

    def dispatch(self, key):
        authority = self.context.authority
        with self.calendar.transaction() as db:
            row = self.calendar.get(db, key)
            clock = now_ms()
            if row["state"] not in PENDING or row["start"] > clock:
                return
            # The scheduler samples on a 200 ms cadence. A fixed-time booking
            # may be claimed on the first tick, never before its start.
            poll_allowance = 1000 if row["tolerance"] == 0 and row["state"] == "Booked" else 0
            if clock > min(row["latest"], row["latest_end"] - row["duration"]) + poll_allowance:
                row["state"] = "Missed"
                self.calendar.save(db, row, "start window expired")
                return
            try:
                authority._require(
                    row["owner"], "schedule:write", "execution:start", "execution:control"
                )
                source = self.context.catalog.entries[row["procedure"]]
                if (
                    source["source_revision"] != row["source_revision"]
                    or source["source_sha256"] != row["source_sha256"]
                ):
                    raise Fault(409, "schedule_changed")
                self.check_binding(row["owner"], row["connection"])
            except (KeyError, Fault) as err:
                state = (
                    "Waiting for controller"
                    if isinstance(err, Fault)
                    and err.code
                    in (
                        "connection_denied",
                        "controller_lease_expired",
                        "controller_liveness_unavailable",
                    )
                    else "Revoked"
                )
                if row["state"] != state:
                    row["state"] = state
                    self.calendar.save(db, row, state)
                return
            if not self.calendar.due(db, row, clock):
                if row["state"] != "Waiting for resource":
                    row["state"] = "Waiting for resource"
                    self.calendar.save(db, row, "active resource hold")
                return
            row.update(state="Preparing", claimed_at=clock)
            self.calendar.save(db, row, "single-use start claimed")
        try:
            request = {
                k: source[k]
                for k in ("source_revision", "source_sha256", "runtime_image", "driver_binding")
            }
            request.update(procedure_id=row["procedure"], connection_id=row["connection"])
            receipt = authority.mutate(
                row["owner"], "execution.reserve", row["reserve_key"], request
            )
            proof = dict(
                execution_id=receipt["id"],
                expected_epoch=receipt["epoch"],
                connection_id=receipt["connection_id"],
                connection_generation=receipt["connection_generation"],
                capability=receipt["capability"],
            )
            self.record(key, "Preparing", "worker reserved", execution_id=receipt["id"])
            launch = self.context.assigned_launch.controller
            launch(row["owner"], "execution.prepare", key, proof)
            deadline = time.monotonic() + 25
            while not self.stop.is_set() and time.monotonic() < deadline:
                if launch(row["owner"], "execution.launch_status", key, proof)["ready"]:
                    authority._require(
                        row["owner"], "schedule:write", "execution:control", "execution:start"
                    )
                    launch(row["owner"], "execution.launch", key, proof)
                    self.record(key, "Starting", "native start admitted", admitted_at=now_ms())
                    break
                self.stop.wait(0.15)
            else:
                self.record(key, "Uncertain", "worker preparation interrupted or timed out")
                return
            # The booking authorizes one initial RUN. Recovery must never replay it.
            deadline = time.monotonic() + 25
            while not self.stop.is_set() and time.monotonic() < deadline:
                with self.context.store.transaction(write=False):
                    ready = self.context.store.db.execute(
                        "SELECT 1 FROM native_members WHERE execution_id=? AND target_id='' AND state='REGISTERED_UNPROVEN'",
                        (receipt["id"],),
                    ).fetchone()
                if ready:
                    authority._require(
                        row["owner"], "schedule:write", "execution:control", "execution:start"
                    )
                    run = authority.native_commands.enqueue(
                        row["owner"], key, dict(proof, command="CMD_RUN", target_admission_id=None)
                    )
                    with self.receipt_lock:
                        self.receipts[key] = receipt
                    self.record(
                        key, "Starting", "initial RUN admitted", initial_command=run["command_id"]
                    )
                    return
                self.stop.wait(0.1)
            self.record(key, "Uncertain", "native root registration unconfirmed")
        except (Fault, KeyError) as err:
            code = err.code if isinstance(err, Fault) else "start receipt unavailable"
            if (
                code
                in (
                    "procedure_reserved",
                    "worker_capacity_unavailable",
                    "execution_capacity_reached",
                )
                and not row["execution_id"]
            ):
                self.record(key, "Blocked", code)
            else:
                self.record(key, "Uncertain", code)
