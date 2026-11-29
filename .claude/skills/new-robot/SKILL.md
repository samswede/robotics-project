---
name: new-robot
description: Scaffold a new robot project in projects/ (from the template or by forking an existing project) and get it to a green first verify. Use when someone starts a new robot/module.
---

# New robot project

1. Pick a short lowercase name and a source: `template` (one example part) or an existing project
   (`arm`, `leg`) to fork a working robot.
   `uv run rb new <name> --from <source> --owner @github-handle`
2. Edit `projects/<name>/CLAUDE.md`: goal, owners, definition of done for the hackathon.
3. Edit `projects/<name>/specs.yaml`: description, mass budget, parts, and the `robot:` tree once there is more than one link.
   Reuse actuators and fasteners from `shared/specs.yaml`. If the new robot must bolt to another project, put that
   interface in `shared/specs.yaml → interfaces` (see docs/TEAM_WORKFLOW.md).
4. Add a line to `.github/CODEOWNERS`: `/projects/<name>/ @handle`.
5. `uv run rb verify <name>` → everything is PASS or SKIP. Read the renders.
6. Branch `<name>/init`, commit (without exports/), and open a PR.
