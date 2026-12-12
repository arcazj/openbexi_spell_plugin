"""Two opt-in, one-shot perturbations for the dedicated qualification Context."""

import json
from pathlib import Path

from openbexi_spell_server.__main__ import main
from openbexi_spell_server.assigned_launch import AssignedLaunch
from openbexi_spell_server.contracts import Actor, Fault
from openbexi_spell_server.portal import OperatorPortal

dispatch = OperatorPortal.dispatch
controller = AssignedLaunch.controller


def revoke_at_dispatch(self, key):
    marker = Path("/tmp/revoke-bob-scheduling")
    if marker.exists():
        marker.unlink()
        subjects = self.context.authority.subjects
        actor = subjects["bob"]
        subjects["bob"] = Actor(actor.subject, actor.permissions - {"schedule:write"})
    return dispatch(self, key)


def lose_one_acknowledgment(self, subject, method, request_id, proof):
    receipt = controller(self, subject, method, request_id, proof)
    marker = Path("/tmp/drop-launch-ack")
    if method == "execution.launch" and marker.exists():
        marker.unlink()
        Path("/tmp/observed-launch.json").write_text(
            json.dumps({k: receipt[k] for k in ("execution_id", "request_id", "state")})
        )
        raise Fault(503, "launch_acknowledgment_lost")
    return receipt


if __name__ == "__main__":
    OperatorPortal.dispatch = revoke_at_dispatch
    AssignedLaunch.controller = lose_one_acknowledgment
    raise SystemExit(main())
