"""Resolve optional archived fixtures and freshly requalified test evidence."""
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]


def capture(name):
    directory = os.environ.get("SPELL_CAPTURE_MIRROR")
    if not directory:
        return Path(name)
    mirror = Path(directory).resolve(strict=True)
    path = PureWindowsPath(name)
    if (path.anchor.lower() != "c:\\" or len(path.parts) < 5
            or path.parts[2] != ".qualification" or ".." in path.parts
            or any(":" in part for part in path.parts[1:])):
        raise ValueError("Expected an archived qualification input")
    source = mirror.joinpath(*path.parts[1:]).resolve(strict=True)
    if not source.is_relative_to(mirror):
        raise ValueError("Archive path escapes its mirror")
    if source.is_file():
        files = json.loads((mirror / "captures.json").read_bytes())
        assert hashlib.sha256(source.read_bytes()).hexdigest() == files[str(path)]["sha256"]
    return source


def evidence(name):
    """Use the same logical report, checking its upstream binding before replay."""
    directory = os.environ.get("SPELL_LANGUAGE_REPLAY")
    if not directory:
        return json.loads((ROOT / "conformance/evidence" / (name + ".json")).read_bytes())
    folder = Path(directory).resolve(strict=True)
    manifest = json.loads((folder / "renewal.json").read_bytes())
    row = manifest["reports"][name]
    path = folder / (name + ".json")
    assert row["renewed"] is True and path.resolve(strict=True) == (ROOT / row["report"]).resolve()
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == row["sha256"]
    result = json.loads(data)
    assert result["runtime_image"] == manifest["image"]
    return result
