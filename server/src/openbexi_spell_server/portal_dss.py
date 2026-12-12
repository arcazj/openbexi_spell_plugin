"""Read and control one configured simulator on its private network."""

import http.client
import json
from urllib.parse import urlsplit

from .contracts import Fault, exact


class SimulatorConsole:
    def __init__(self, origin):
        target = urlsplit(origin)
        if (
            target.scheme != "http"
            or not target.hostname
            or target.path not in ("", "/")
            or (target.username or target.password or target.query or target.fragment)
        ):
            raise ValueError("DSS binding requires a configured private HTTP origin")
        self.host, self.port = target.hostname, target.port or 80

    def request(self, path, body=None):
        connection = http.client.HTTPConnection(self.host, self.port, timeout=1.25)
        try:
            connection.request(
                "GET" if body is None else "POST",
                path,
                None if body is None else json.dumps(body),
                {} if body is None else {"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            raw = response.read(262145)
            if response.status == 409:
                raise Fault(409, "dss_stale")
            if response.status == 400:
                raise Fault(400, "dss_action_unavailable")
            if response.status != 200 or len(raw) > 262144:
                raise ValueError("Invalid DSS response")
            return json.loads(raw)
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise Fault(
                503, "dss_unavailable" if body is None else "dss_outcome_uncertain"
            ) from error
        finally:
            connection.close()

    def state(self):
        state = self.request("/api/v1/state")
        telemetry = self.request("/api/v1/telemetry")
        if (
            telemetry.get("epoch") != state["epoch"]
            or telemetry.get("revision") != state["revision"]
        ):
            raise Fault(409, "dss_stale")
        return {
            **{
                k: state.get(k)
                for k in ("satellite_id", "scenario_id", "epoch", "revision", "running")
            },
            "simulation_time_ns": state["core"]["sim_time_ns"],
            "tick": state["core"]["tick"],
            "automatic_clock": state.get("transport", {}).get("automatic_clock", True),
            "transport": state.get("transport", {}).get("status"),
            "telemetry": [
                {k: x.get(k) for k in ("item_id", "engineering", "unit", "quality")}
                for x in telemetry.get("samples", [])[:100]
            ],
        }

    def control(self, payload):
        exact(payload, {"action", "expected_epoch", "expected_revision"})
        if not isinstance(payload["action"], str) or payload["action"] not in (
            "PAUSE",
            "STEP",
            "RESUME",
        ):
            raise Fault(400, "dss_action_unavailable")
        if type(payload["expected_revision"]) is not int or not isinstance(
            payload["expected_epoch"], str
        ):
            raise Fault(400, "invalid_fields")
        result = self.request("/api/v1/control", payload)
        return {k: result.get(k) for k in ("epoch", "revision", "running", "tick")}
