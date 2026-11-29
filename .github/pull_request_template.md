## What & why
<!-- one paragraph; link the issue -->

**Project(s):** <!-- arm / leg / shared -->  **Layer(s):** <!-- L0 spec · L1 CAD · L2 print · L3 sim · L4 PCB · L5 firmware -->

## Iteration-loop checklist
- [ ] `uv run rb verify <project>` passes locally (paste the status table below)
- [ ] I **looked at** the part renders / sim montage / PCB render for what I changed
- [ ] No hardcoded interfaces: new dimensions are in `specs.yaml`
- [ ] Units: mm/g/deg in CAD & specs; nothing converted by hand
- [ ] `shared/specs.yaml` changed? → every project re-verified, owners tagged
- [ ] Joints changed? → `rb firmware` regenerated
- [ ] PCB: ERC = 0, DRC = 0; high-current / gate-drive / reverse-polarity paths listed below for human review
- [ ] `LOG.md` entry added

## Numbers (before → after)
| metric | before | after |
|---|---|---|
| total mass (g) | | |
| worst peak torque / stall | | |
| worst RMS tracking error (°) | | |

## Verify status
```
<!-- paste projects/<p>/exports/verify_report.md table -->
```

## Needs a human
<!-- prints to run, measurements to take, electrical review items -->
