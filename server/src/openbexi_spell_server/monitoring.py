"""Per-execution monitor admission, serialized by the owning Context transaction."""

from .contracts import Fault, exact, identifier


class MonitorSeats:
    lease_seconds = 30

    def __init__(self, authority):
        self.authority = authority
        self.db = authority.store.db
        with authority.store.transaction():
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS execution_monitors("
                "execution_id TEXT NOT NULL, subject TEXT NOT NULL, expires REAL, "
                "PRIMARY KEY(execution_id,subject))"
            )
            self.db.execute("DELETE FROM execution_monitors WHERE expires IS NOT NULL")

    def members(self, execution_id):
        return {
            row[0]
            for row in self.db.execute(
                "SELECT subject FROM execution_monitors WHERE execution_id=? "
                "AND (expires IS NULL OR expires>?)",
                (execution_id, self.authority.clock()),
            )
        }

    def finish(self, execution_id):
        self.db.execute(
            "DELETE FROM execution_monitors WHERE execution_id=? AND expires<=?",
            (execution_id, self.authority.clock()),
        )
        self.db.execute(
            "UPDATE execution_monitors SET expires=NULL WHERE execution_id=?", (execution_id,)
        )

    def transfer(self, execution_id, previous, successor):
        self.db.execute(
            "DELETE FROM execution_monitors WHERE execution_id=? AND subject=?",
            (execution_id, successor),
        )
        if len(self.members(execution_id)) < 2:
            self._renew(execution_id, previous)

    def _renew(self, execution_id, subject):
        self.db.execute(
            "INSERT INTO execution_monitors VALUES(?,?,?) ON CONFLICT(execution_id,subject) "
            "DO UPDATE SET expires=excluded.expires",
            (execution_id, subject, self.authority.clock() + self.lease_seconds),
        )

    def handle(self, subject, method, payload):
        exact(payload, {"execution_id"})
        execution = identifier(payload["execution_id"])
        with self.authority.store.transaction():
            row = self.authority._execution(execution)
            members = self.members(execution)
            if method == "monitor.leave":
                self.db.execute(
                    "DELETE FROM execution_monitors WHERE execution_id=? AND subject=? AND expires IS NOT NULL",
                    (execution, subject),
                )
            elif row["owner"] == subject:
                raise Fault(409, "controller_already_assigned")
            elif row["lifecycle"].startswith("TERMINAL") or (
                self.authority.assigned_launch is not None
                and self.db.execute(
                    "SELECT 1 FROM assigned_native_results WHERE execution_id=?", (execution,)
                ).fetchone()
            ):
                raise Fault(409, "execution_finished")
            elif method == "monitor.renew" and subject not in members:
                raise Fault(409, "monitor_lease_expired")
            elif subject not in members and len(members) >= 2:
                raise Fault(409, "monitoring_full")
            else:
                self._renew(execution, subject)
            return {
                "execution_id": execution,
                "monitors": len(self.members(execution)),
                "lease_seconds": self.lease_seconds,
            }
