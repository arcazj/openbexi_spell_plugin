"""Private, pinned Context client for a single deployment-host witness."""

import json
import os
import re
import sys
import uuid
from pathlib import Path

from openbexi_spell_server.contracts import Fault
from openbexi_spell_server.transport import Route, tls_context


def main():
    config = json.loads(Path("/credentials/config.json").read_text())
    route = Route(
        config["context_url"],
        config["context_fingerprint"],
        tls_context(
            "/credentials/ca.pem", "/credentials/tls.pem", "/credentials/tls.key"
        ),
    )
    for line in sys.stdin:
        try:
            request = json.loads(line)
            action = request["action"]
            if action == "inventory":
                result = route.call(
                    {},
                    path="/v1/host/portal/inventory",
                    schema="openbexi.host-portal/1",
                )
            elif action in ("epoch", "drain"):
                slot = request["slot"]
                if not re.fullmatch(r"one|two|slot-(?:[3-9]|10)", slot):
                    raise ValueError("Unknown worker slot")
                path = Path(
                    "/control",
                    slot,
                    "handoff-epoch" if action == "epoch" else "handoff-prepare",
                )
                value = str(uuid.UUID(request["value"]))
                if not path.exists() or path.read_text() != value:
                    temporary = path.with_suffix(".next")
                    temporary.write_text(value)
                    os.replace(temporary, path)
                result = {"written": True}
            else:
                kind, method = action.split("/")
                assert (
                    kind == "terminal"
                    and method in ("bind", "begin", "complete", "release")
                ) or (kind == "handoff" and method in ("status", "complete", "resume"))
                schema = "openbexi.host-" + kind + "/1"
                body = dict(
                    request["fields"],
                    schema=schema,
                    context_id=config["context_id"],
                    execution_id=request["id"],
                    authority_incarnation=request["incarnation"],
                )
                result = route.call(body, path="/v1/host/" + action, schema=schema)
            print(json.dumps({"result": result}), flush=True)
        except (OSError, Fault, ValueError, KeyError, AssertionError) as error:
            print(
                json.dumps(
                    {
                        "error": error.code
                        if isinstance(error, Fault)
                        else type(error).__name__
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
