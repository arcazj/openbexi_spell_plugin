"""Shared, transactional calendar for satellite Contexts on one Compose host."""

from contextlib import contextmanager
import json
import sqlite3
import time
import uuid

from openbexi_timeline_resolver.planning import arrange, conflict
from .contracts import Fault, digest, exact, fingerprint, identifier

MINUTE = 60_000
HORIZON = 366 * 24 * 60 * MINUTE
PENDING = ("Booked", "Waiting for controller", "Waiting for resource")
ACTIVE = ("Preparing", "Starting", "Running", "Awaiting settlement", "Uncertain")


def now_ms():
    return time.time_ns() // 1_000_000


def number(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise Fault(400, "invalid_schedule")
    return value


def public(row):
    return {
        k: v
        for k, v in row.items()
        if k not in ("connection", "pickup", "reserve_key", "initial_command")
    }


class Calendar:
    def __init__(self, path, context, profile):
        self.path, self.context, self.profile = path, context, profile
        with self.transaction() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS bookings(seq INTEGER PRIMARY KEY, id TEXT UNIQUE, context TEXT, data TEXT)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS changes(seq INTEGER PRIMARY KEY, booking TEXT, at INTEGER, state TEXT, revision INTEGER, note TEXT)"
            )
            if "times" not in {r[1] for r in db.execute("PRAGMA table_info(changes)")}:
                db.execute("ALTER TABLE changes ADD COLUMN times TEXT")
            db.execute(
                "CREATE TABLE IF NOT EXISTS requests(context TEXT, subject TEXT, key TEXT, hash TEXT, result TEXT, PRIMARY KEY(context,subject,key))"
            )

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=1)
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except sqlite3.Error as error:
            raise Fault(503, "schedule_unavailable") from error
        finally:
            db.close()

    def rows(self, db, *, local=False):
        query = "SELECT data FROM bookings"
        args = ()
        if local:
            query += " WHERE context=?"
            args = (self.context,)
        return [json.loads(v) for (v,) in db.execute(query + " ORDER BY seq", args)]

    def get(self, db, key):
        row = db.execute(
            "SELECT data FROM bookings WHERE id=? AND context=?", (key, self.context)
        ).fetchone()
        if row is None:
            raise Fault(404, "schedule_unavailable")
        return json.loads(row[0])

    @staticmethod
    def save(db, row, note):
        row["revision"] += 1
        db.execute(
            "INSERT INTO bookings(id,context,data) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
            (row["id"], row["context"], json.dumps(row)),
        )
        times = {
            k: row.get(k)
            for k in ("requested", "start", "end", "actual_start", "actual_end", "execution_id")
        }
        db.execute(
            "INSERT INTO changes(booking,at,state,revision,note,times) VALUES(?,?,?,?,?,?)",
            (row["id"], now_ms(), row["state"], row["revision"], note, json.dumps(times)),
        )

    def inputs(self, values, clock):
        if not isinstance(values, dict):
            raise Fault(400, "invalid_schedule")
        optional = {"earliest_start", "latest_start", "auto_adjust", "after"}
        exact(
            values,
            {
                "procedure",
                "source_revision",
                "mode",
                "time",
                "duration",
                "tolerance",
                "latest_end",
                "priority",
                "type",
                "service",
                "resource",
                "exclusive",
            }
            | (optional & values.keys()),
        )
        mode = values["mode"]
        if mode not in ("now", "at", "delay") or values["type"] not in ("CMD", "RNG", "INFO"):
            raise Fault(400, "invalid_schedule")
        for name in ("service", "resource"):
            items = values[name] if type(values[name]) is list else [values[name]]
            if not 1 <= len(items) <= 16 or any(
                not isinstance(v, str) or v not in self.profile[name] for v in items
            ):
                raise Fault(400, "invalid_schedule")
        if (
            type(values["exclusive"]) is not bool
            or type(values.get("auto_adjust", True)) is not bool
        ):
            raise Fault(400, "invalid_schedule")
        number(values["priority"], 1, 99)
        if values.get("after") is not None:
            identifier(values["after"])
        duration = number(values["duration"], 1000, 7 * 24 * 60 * MINUTE)
        tolerance = number(values["tolerance"], 0, HORIZON)
        requested = clock
        if mode == "at":
            requested = number(values["time"], clock, clock + HORIZON)
        elif mode == "delay":
            requested += number(values["time"], 0, HORIZON)
        if mode == "now":
            tolerance = 0
        earliest = values.get("earliest_start")
        earliest = (
            requested if earliest is None else number(earliest, requested, requested + tolerance)
        )
        latest = values.get("latest_start")
        latest = (
            requested + tolerance
            if latest is None
            else number(latest, earliest, requested + tolerance)
        )
        latest_end = values["latest_end"]
        if latest_end is None:
            latest_end = requested + tolerance + duration
        else:
            number(latest_end, requested + duration, requested + HORIZON + duration)
        return dict(
            values,
            requested=requested,
            earliest=earliest,
            start=earliest,
            end=earliest + duration,
            latest=latest,
            latest_end=latest_end,
            duration=duration,
            tolerance=tolerance,
        )

    def propose(self, db, row, clock):
        existing = [r for r in self.rows(db) if r["id"] != row["id"]]
        movable = [row]
        fixed = []
        for other in existing:
            if other["state"] == "FINISHED":
                fixed.append(dict(other, start=0, end=other.get("actual_end") or other["end"]))
            elif other["state"] not in PENDING + ACTIVE:
                continue
            elif other["state"] in ACTIVE and other["end"] <= clock:
                fixed.append(dict(other, end=clock + HORIZON))
            elif (
                other["state"] in PENDING
                and other["start"] > clock
                and other["tolerance"] > 0
                and other.get("auto_adjust", True)
            ):
                movable.append(other)
            else:
                fixed.append(other)
        slots, problems = arrange(fixed, movable)
        if problems:
            # A newly requested booking may never displace an accepted one out of its window.
            issue = problems.get(row["id"]) or next(iter(problems.values()))
            return [], issue
        for anchored in fixed:
            if anchored.get("after") in slots and slots[anchored["after"]][1] > anchored["start"]:
                return [], {"rule": "fixed_dependent", "end": anchored["end"]}
        changes = []
        for item in movable:
            start, end = slots[item["id"]]
            if item is row or start != item["start"]:
                changes.append(dict(item, start=start, end=end))
        return changes, None

    def handle(self, subject, action, key, payload, catalog, check_binding):
        with self.transaction() as db:
            if action == "schedule.list":
                exact(payload, set(payload) & {"cursor"})
                cursor = number(payload.get("cursor", 0), 0, 4096)
                page = list(
                    db.execute(
                        "SELECT seq,data FROM bookings WHERE context=? AND seq>? ORDER BY seq LIMIT 17",
                        (self.context, cursor),
                    )
                )
                return {
                    "bookings": [public(json.loads(v)) for _, v in page[:16]],
                    "next": page[15][0] if len(page) > 16 else None,
                }
            if action == "schedule.history":
                exact(payload, {"id"})
                row = self.get(db, identifier(payload["id"]))
                history = db.execute(
                    "SELECT at,state,revision,note,times FROM changes WHERE booking=? ORDER BY seq DESC LIMIT 64",
                    (row["id"],),
                )
                return {
                    "booking": public(row),
                    "changes": [
                        dict(at=t, state=s, revision=r, note=n, times=json.loads(v) if v else {})
                        for t, s, r, n, v in history
                    ],
                }
            clock = now_ms()
            signature = digest([action, payload])
            old = db.execute(
                "SELECT hash,result FROM requests WHERE context=? AND subject=? AND key=?",
                (self.context, subject, key),
            ).fetchone()
            if old:
                if old[0] != signature:
                    raise Fault(409, "schedule_revision_conflict")
                return json.loads(old[1])
            if action in ("schedule.preview", "schedule.create", "schedule.edit"):
                fields = (
                    {"plan"} if action == "schedule.preview" else {"plan", "connection", "pickup"}
                )
                if action == "schedule.edit" or (action == "schedule.preview" and "id" in payload):
                    fields |= {"id", "revision"}
                exact(payload, fields)
                values = self.inputs(payload["plan"], clock)
                source = (
                    catalog.entries.get(values["procedure"])
                    if isinstance(values["procedure"], str)
                    else None
                )
                if not source or source["source_revision"] != values["source_revision"]:
                    raise Fault(409, "schedule_changed")
                if "id" in fields:
                    row = self.mutable(db, subject, payload)
                else:
                    seq = db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM bookings").fetchone()[0]
                    if seq > 4096:
                        raise Fault(503, "schedule_unavailable")
                    row = dict(
                        id=str(uuid.uuid4()),
                        context=self.context,
                        satellite=self.profile["satellite"],
                        owner=subject,
                        sequence=seq,
                        revision=0,
                        execution_id=None,
                        actual_start=None,
                        reserve_key=str(uuid.uuid4()),
                    )
                row.pop("conflict", None)
                row.update(values, state="Booked", source_sha256=source["source_sha256"])
                if values.get("after"):
                    self.get(db, values["after"])
                changes, issue = self.propose(db, row, clock)
                if action == "schedule.preview":
                    return {
                        "requested": row["requested"],
                        "proposed": next(
                            (r["start"] for r in changes if r["id"] == row["id"]), None
                        ),
                        "conflict": issue,
                        "adjustments": [
                            {"id": r["id"], "start": r["start"], "end": r["end"]}
                            for r in changes
                            if r["context"] == self.context
                        ],
                    }
                if issue:
                    if "id" in fields:
                        return {"conflict": issue, "committed": False}
                    row.update(state="Conflict", conflict=issue)
                    changes = [row]
                check_binding(subject, payload["connection"])
                row.update(connection=payload["connection"], pickup=fingerprint(payload["pickup"]))
                for changed in changes:
                    if changed["id"] == row["id"]:
                        changed.update(connection=row["connection"], pickup=row["pickup"])
                        row = changed
                    self.save(
                        db,
                        changed,
                        action if changed["id"] == row["id"] else "adjusted within accepted window",
                    )
            elif action in ("schedule.cancel", "schedule.bind"):
                fields = {"id", "revision"}
                if action == "schedule.bind":
                    fields |= {"connection", "pickup"}
                exact(payload, fields)
                row = self.mutable(db, subject, payload)
                if action == "schedule.cancel":
                    row["state"] = "Cancelled"
                else:
                    check_binding(subject, payload["connection"])
                    row.update(
                        connection=payload["connection"], pickup=fingerprint(payload["pickup"])
                    )
                self.save(db, row, action)
            else:
                raise Fault(404, "method_not_available")
            result = public(row)
            db.execute(
                "INSERT INTO requests VALUES(?,?,?,?,?)",
                (self.context, subject, key, signature, json.dumps(result)),
            )
            return result

    def mutable(self, db, subject, payload):
        row = self.get(db, identifier(payload["id"]))
        if row["owner"] != subject:
            raise Fault(403, "schedule_owner_required")
        if row["revision"] != payload["revision"] or row["state"] not in PENDING + ("Conflict",):
            raise Fault(409, "schedule_revision_conflict")
        return row

    def due(self, db, row, clock):
        if clock < row["start"]:
            return False
        if row.get("after") and self.get(db, row["after"])["state"] != "FINISHED":
            return False
        # Actual bookings hold a shared resource until a confirmed terminal observation.
        trial = dict(row, start=clock, end=clock + row["duration"])
        for other in self.rows(db):
            if (
                other["id"] != row["id"]
                and other["state"] in ACTIVE
                and conflict(trial, dict(other, start=0, end=clock + HORIZON))
            ):
                return False
        return True
