# Team workflow (hackathon edition)

The aim is to let several people and several Claude sessions work at the same time without
stepping on each other. For example, one sub-team on the **arm** and one on the **leg**.

## Ownership

| Path | Owned by | Changing it means |
|---|---|---|
| `projects/arm/**` | arm team | normal PR, arm owner reviews |
| `projects/leg/**` | leg team | normal PR, leg owner reviews |
| `shared/specs.yaml` | **everyone** | PR reviewed by every project owner: it changes their robots too |
| `tools/rb/**`, `CLAUDE.md`, `.claude/**` | tooling owner | PR + all projects' `rb verify` stays green in CI |

Edit `.github/CODEOWNERS` on day one and put in real GitHub handles.

## Branches and PRs
- `main` is always green: CI runs `rb verify` on every project.
- Branch per change: `<project>/<layer>-<topic>`, for example `leg/sim-rail-height` or `arm/pcb-mainboard-v1`.
- Small PRs in a single layer merge fast. Big mixed PRs block everyone.
- Fill in the PR template's layer checklist and paste the before/after numbers (mass, peak torque, tracking error).
- CI uploads `exports/` (renders, sim montage, URDF) as a build artifact, so reviewers can look without running anything.

## Running several Claude sessions in parallel
Each person or session should work in its **own git worktree**, so builds and branches don't collide:

```bash
git worktree add ../robotics-project-leg-knee -b leg/cad-knee-bracket
cd ../robotics-project-leg-knee && uv sync && claude
```

Inside Claude Code you can also ask for a worktree directly ("work on this in a new worktree").
Every project writes only to its own `projects/<p>/exports/`, so two sessions on *different*
projects can share a checkout. Two sessions on the *same* project need separate worktrees.

## Shared interfaces between projects
When two robots must physically fit together (a leg module bolting onto a body, the arm mounting
on the same base), the interface goes in **`shared/specs.yaml`**: bolt pattern, connector, shared
actuator. Both projects then read it, so neither team can drift. Add a new section, for example:

```yaml
interfaces:
  leg_to_body: {bolt_circle_dia: 40.0, n_bolts: 4, fastener: M3, pilot_dia: 22.0}
```

## Starting a new robot
```bash
uv run rb new gripper --from template --owner @alice     # or --from arm to fork a working robot
```
Then edit `projects/gripper/CLAUDE.md` (goal, owners, current state), add a CODEOWNERS line, and
open a PR. Each project's `LOG.md` gives the next person (or the next Claude session) the history:
read its top entries before you start.

## Daily rhythm that works at hackathons
1. **Stand-up (5 min):** each project reads out its `rb verify` summary and the top of `LOG.md`.
2. **Interface freeze:** agree on `shared/specs.yaml` changes once a day, not continuously.
3. **Print queue:** only parts whose L1 + L2 pass go on the printer. Note the print in `LOG.md`.
4. **End of day:** every project's `main` is green, and someone weighs the printed parts and updates the specs.

## Tasks for Claude that work well
- "Make the forearm 20 % lighter without raising peak elbow torque above 0.6 N·m. Iterate L1→L3."
- "The leg's knee saturates during the sweep. Find the smallest change that fixes it and log the trade-off."
- "Add a mainboard to the leg: register it in specs, add standoffs to the hip mount, run `rb pcb`."
- "Review this PR's renders and sim montage for anything that would fail on the printer."

Give Claude the **goal plus the gate** (a number, or a layer passing), not step-by-step instructions.
