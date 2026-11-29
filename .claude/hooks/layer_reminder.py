#!/usr/bin/env python3
"""PostToolUse hook: after an edit, remind Claude which layer check the edited file needs.

Prints nothing for unrelated files. Never blocks.
"""
import json
import re
import sys

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
path = (data.get("tool_input") or {}).get("file_path", "")
m = re.search(r"projects/([^/]+)/(.*)$", path)
msg = None
if "shared/specs.yaml" in path:
    msg = ("shared/specs.yaml changed: this affects EVERY project. Run `uv run rb verify <p>` for each project "
           "(`uv run rb list`) and mention the cross-project impact in the PR.")
elif m:
    proj, rest = m.groups()
    if rest.startswith("cad/build123d/") and rest.endswith(".py"):
        msg = (f"CAD changed: run `uv run rb build {proj}` for the affected part(s), then READ the "
               f"exports/renders/<part>_preview.png before going on. Follow with `uv run rb sim {proj}` if mass/geometry moved.")
    elif rest == "specs.yaml":
        msg = (f"specs changed: run `uv run rb verify {proj}`. If joints changed, regenerate firmware "
               f"(`uv run rb firmware {proj}`) and inspect the sim montage.")
    elif rest.startswith("electronics/") and rest.endswith((".kicad_sch", ".kicad_pcb")):
        msg = f"KiCad file changed: run `uv run rb pcb {proj}` (ERC/DRC must be 0 errors)."
if msg:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}}))
