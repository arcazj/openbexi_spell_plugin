"""Run inside the delivered image with a read-only root and networking disabled."""

from importlib.metadata import version
from importlib.resources import files
import hashlib
import json

from openbexi_timeline_resolver.scenarios import fixture_rows, scenarios


root = files("openbexi_timeline_resolver")
spec = json.loads(root.joinpath("provenance.json").read_text())
checked = {}
for directory, entries in (
    ("upstream", spec["files"]),
    ("assets", spec["three"]["files"]),
):
    for name, expected in entries.items():
        digest = hashlib.sha256(root.joinpath(directory, name).read_bytes()).hexdigest()
        assert digest == expected, name
        checked[directory + "/" + name] = digest
groups = scenarios()
records = sum(len(fixture_rows(case, 10_000_000)) for case in groups.values())
assert (len(groups), records) == (22, 107)
print(
    json.dumps(
        dict(
            passed=True,
            ide=version("openbexi-ide"),
            spell=version("openbexi-spell-server"),
            scenarios=len(groups),
            records=records,
            files=checked,
        )
    )
)
