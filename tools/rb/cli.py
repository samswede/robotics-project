"""rb — the robotics workspace CLI. Run `uv run rb --help`.

    rb list                         projects in this workspace
    rb new NAME [--from arm]        scaffold a project (from templates/project or an existing one)
    rb spec PROJECT                 L0  validate specs.yaml
    rb build PROJECT [PART ...]     L1  build CAD → STEP/STL/3MF, mass props, PNG renders
    rb print PROJECT [PART ...]     L2  overhang/DFM check (+ OrcaSlicer if installed)
    rb sim PROJECT                  L3  URDF + MJCF + MuJoCo settle & sweep test
    rb pcb PROJECT                  L4  envelope check + KiCad ERC/DRC/STEP
    rb firmware PROJECT             L5  generate firmware joint config from specs
    rb verify PROJECT [-l cad,sim]  run layers in order, write exports/verify_report.md
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys

from . import layers as L
from . import specs as S

ICON = {L.PASS: "✅", L.WARN: "⚠️ ", L.FAIL: "❌", L.SKIP: "⏭️ "}


def _print(r: L.LayerResult) -> None:
    print(f"\n{ICON[r.status]} {r.layer}: {r.status}")
    for line in r.lines:
        print(f"   {line}")


def cmd_new(a) -> int:
    dest = S.PROJECTS / a.name
    if not re.fullmatch(r"[a-z][a-z0-9_-]*", a.name):
        print("project names: lowercase letters, digits, - and _")
        return 2
    if dest.exists():
        print(f"{dest} already exists")
        return 2
    src = S.ROOT / "templates" / "project" if a.source == "template" else S.project_dir(a.source)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("exports", "generated", "__pycache__", "*.kicad_prl",
                                                             "*-backups", "fp-info-cache"))
    sp = dest / "specs.yaml"
    txt = sp.read_text(encoding="utf-8")
    txt = re.sub(r"(?m)^(\s*name:\s*)\S+", lambda m: m.group(1) + a.name, txt, count=2)
    cm = dest / "CLAUDE.md"
    if cm.exists():
        cm.write_text(re.sub(r"(?m)^# Project: .*$", f"# Project: {a.name}", cm.read_text(encoding="utf-8"), count=1),
                      encoding="utf-8")
    if a.owner:
        txt = re.sub(r'owners: \[.*?\]', f'owners: ["{a.owner}"]', txt)
    sp.write_text(txt, encoding="utf-8")
    log = dest / "LOG.md"
    log.write_text(f"# {a.name} — iteration log\n\nCreated from `{a.source}`. Newest entries on top.\n", encoding="utf-8")
    print(f"created projects/{a.name} from {a.source}.\n"
          f"next: edit projects/{a.name}/specs.yaml and projects/{a.name}/CLAUDE.md, add the owner to "
          f".github/CODEOWNERS, then `uv run rb verify {a.name}`")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="rb", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    n = sub.add_parser("new")
    n.add_argument("name")
    n.add_argument("--from", dest="source", default="template", help="'template' or an existing project name")
    n.add_argument("--owner", help="GitHub handle, e.g. @alice")
    for name in ("spec", "build", "print", "sim", "pcb", "firmware", "verify"):
        p = sub.add_parser(name)
        p.add_argument("project")
        if name in ("build", "print"):
            p.add_argument("parts", nargs="*")
        if name in ("build", "sim", "verify"):
            p.add_argument("--no-render", action="store_true", help="skip PNG renders (CI / speed)")
        if name == "verify":
            p.add_argument("-l", "--layers", default="spec,cad,print,sim,pcb,firmware")
    a = ap.parse_args(argv)

    if a.cmd == "list":
        for p in S.list_projects():
            sp = S.load(p)
            print(f"{p:16} {sp['project'].get('description', '')}  owners={sp['project'].get('owners', [])}")
        return 0
    if a.cmd == "new":
        return cmd_new(a)

    try:
        S.project_dir(a.project)
    except S.SpecError as e:
        print(e)
        return 2

    render = not getattr(a, "no_render", False)
    if a.cmd == "verify":
        results = []
        for layer in a.layers.split(","):
            fn = L.LAYERS[layer.strip()]
            kw = {"render": render} if layer in ("cad", "sim") else {}
            try:
                r = fn(a.project, **kw)
            except Exception as e:
                r = L.LayerResult(layer, L.FAIL, [f"crashed: {type(e).__name__}: {e}"])
            results.append(r)
            _print(r)
            if r.status == L.FAIL and layer in ("spec", "cad"):
                print("\n(stopping: later layers depend on this one)")
                break
        path = L.report(a.project, results)
        print(f"\nreport: {path.relative_to(S.ROOT)}")
        return 1 if any(r.status == L.FAIL for r in results) else 0

    fn = {"spec": L.spec, "build": L.cad, "print": L.print_check, "sim": L.sim, "pcb": L.pcb, "firmware": L.firmware}[a.cmd]
    kw = {}
    if a.cmd in ("build", "print"):
        kw["parts"] = a.parts or None
    if a.cmd in ("build", "sim"):
        kw["render"] = render
    r = fn(a.project, **kw)
    _print(r)
    return 1 if r.status == L.FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
