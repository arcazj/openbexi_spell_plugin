"""Permission-bound projections of immutable source, native audit and pending prompts."""

import base64
import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path

from .contracts import Fault, identifier


def audit_page(directory, name, offset):
    result = {"files": [], "file": "", "text": "", "offset": 0, "next_offset": 0}
    if directory is None:
        return result
    fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        result["files"] = sorted(
            n for n in os.listdir(fd) if re.fullmatch(r"[\w. #+-]{1,180}\.ASRUN", n)
        )[:64]
        if not result["files"]:
            return result
        name = name or result["files"][-1]
        if name not in result["files"]:
            raise Fault(404, "execution_not_found")
        source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            info = os.fstat(source)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise Fault(403, "unsafe_source_object")
            start = max(0, info.st_size - 6000) if offset is None else min(offset, info.st_size)
            data = os.pread(source, 6000, start)
            result.update(
                file=name,
                text=data.decode("utf8", "replace"),
                offset=start,
                next_offset=start + len(data),
                size=info.st_size,
            )
            if offset is not None:
                result["bytes"] = base64.b64encode(data).decode("ascii")
        finally:
            os.close(source)
    finally:
        os.close(fd)
    return result


def execution_detail(context, subject, payload):
    if not {"execution_id"} <= payload.keys() <= {"execution_id", "file", "offset", "source"}:
        raise Fault(400, "invalid_fields")
    key = identifier(payload["execution_id"])
    offset = payload.get("offset")
    if offset is not None and (type(offset) is not int or not 0 <= offset < 2**53):
        raise Fault(400, "invalid_fields")
    if "file" in payload and not isinstance(payload["file"], str):
        raise Fault(400, "invalid_fields")
    authority = context.authority
    with context.store.transaction(write=False):
        row = authority._execution(key)
        if row["owner"] != subject and subject not in authority.monitors.members(key):
            raise Fault(403, "monitor_admission_required")
        events = context.store.db.execute(
            "SELECT sequence,type FROM events WHERE json_extract(body,'$.execution_id')=? ORDER BY sequence DESC LIMIT 30",
            (key,),
        ).fetchall()
        members = []
        if authority.native_controls:
            members = [
                dict(x)
                for x in context.store.db.execute(
                    "SELECT instance_id,target_id,state FROM native_members WHERE execution_id=? ORDER BY rowid LIMIT 64",
                    (key,),
                )
            ]
        prompt = authority.native_prompts.pending_display(key) if authority.native_prompts else None
        result = dict(
            id=key,
            role="CTRL" if row["owner"] == subject else "MON",
            procedure=row["procedure_id"],
            members=members,
            events=[dict(e) for e in reversed(events)],
            prompt={k: prompt[k] for k in ("text", "choices")} if prompt else None,
        )
        slot = row["worker_slot"]
        inventory = json.loads(row["inventory"])
    directory = context.portal.audit_slots.get(slot) if context.portal else None
    try:
        result["asrun"] = audit_page(directory, payload.get("file"), offset)
    except OSError as error:
        raise Fault(503, "audit_unavailable") from error
    catalog = context.catalog
    source = ""
    if catalog and result["procedure"] in catalog.entries:
        entry = catalog.entries[result["procedure"]]
        if entry["source_sha256"] == inventory["source_sha256"]:
            manifest = json.loads(entry["manifest"])
            names = {f["path"]: f for f in manifest["files"] if f["path"].endswith(".py")}
            result["sources"] = sorted(names)
            source = payload.get("source", manifest["entrypoint"])
            if not isinstance(source, str) or source not in names:
                raise Fault(400, "invalid_fields")
            completed = subprocess.run(
                [
                    "git",
                    "--no-replace-objects",
                    "-C",
                    catalog.repositories[result["procedure"]],
                    "show",
                    entry["source_revision"] + ":" + source,
                ],
                capture_output=True,
                timeout=1,
                check=False,
            )
            if (
                completed.returncode
                or hashlib.sha256(completed.stdout).hexdigest() != names[source]["sha256"]
            ):
                raise Fault(409, "source_inventory_mismatch")
            result["source_text"] = completed.stdout[:6000].decode("utf8", "replace")
    result["source"] = source
    lines = re.findall(r"\tLINE\t[^\n]*?([\w.-]+):(\d+)/", result["asrun"]["text"])
    result["current_line"] = (
        int(lines[-1][1]) if lines and Path(source).stem == lines[-1][0] else None
    )
    return result
