# H0 probe — ANSWERS.md

**Source:** Sheng's run in Blender 5.1.1 (2026-11-30), rig
`C:\Users\Sheng\OneDrive\Desktop\Jedi Academy IK Animation Rig v1.1.blend` (fresh, unsaved).
**Files:** `probe_S1_fresh.txt` (S1 — snapshot, fresh), `probe_S2_ref.txt` (S2 — Range 0–239 reference, snapshot), `probe_S3_compare.txt` (S3 — import + compare). Full evidence lives in those files; this file is the gate record.
**Gate:** v0.3.0 plan Phase 0 — no merge of IK-import work until these are recorded (issue #3, done-when).

---

## S1 SUMMARY (verbatim)

```
==============================================================================
SUMMARY (paste this block back)
==============================================================================
export skeleton object: skeleton_root
IK rig object:          IK_Rig
reference object:       None
Q4 IK_Rig object world == export skeleton world: YES (pos 0.0000, rot 0.000 deg)
Q5 IK_Rig rest differs from export skeleton rest on 52/52 shared bones (max pos 24.066 @ rtail, max rot 180.0 @ cranium)
Q6 with IK_Rig at rest, export skeleton sits at engine rest: NO (53/53 differ, max pos 24.066 @ rtail, max rot 11.4 @ ltalus)
Q7 IK_Rig rotation modes: ['QUATERNION']
Q8 export skeleton rotation modes: ['QUATERNION']
```

## S2 SUMMARY (verbatim)

```
==============================================================================
SUMMARY (paste this block back)
==============================================================================
export skeleton object: rig_armature
IK rig object:          IK_Rig
reference object:       reference_humanoid
Q1 reference local transform (matrix_basis) is identity: YES
Q2 reference world == export skeleton world: YES (pos 0.0000, rot 0.000 deg)
Q3 export skeleton rest == GLA rest (armature space): YES (0/53 differ, max pos 0.0000 @ face, max rot 0.00 @ Motion)
Q4 IK_Rig object world == export skeleton world: YES (pos 0.0000, rot 0.000 deg)
Q5 IK_Rig rest differs from export skeleton rest on 52/52 shared bones (max pos 24.066 @ rtail, max rot 180.0 @ cranium)
Q6 with IK_Rig at rest, export skeleton sits at engine rest: NO (53/53 differ, max pos 24.066 @ rtail, max rot 11.4 @ ltalus)
Q7 IK_Rig rotation modes: ['QUATERNION']
Q8 export skeleton rotation modes: ['QUATERNION']
Q9 on-screen gap at this frame, export skeleton vs reference (world): max pos 1.671 @ r_d2_j2, max rot 48.7 @ lradius
```

---

## Gates (issue #3, T0.3)

| Gate | Question | Verdict | Evidence |
|------|----------|---------|----------|
| G1 | Export skeleton rest == GLA rest (armature space)? ← S2 Q3 | **PASS** | S2 Q3: 0/53 differ, max pos 0.0000 @ face, max rot 0.00 @ Motion |
| G2 | Reference local transform is identity? ← S2 Q1 | **PASS** | S2 Q1: YES |
| G3 | Reference world == export skeleton world? ← S2 Q2 | **PASS** | S2 Q2: YES (pos 0.0000, rot 0.000 deg) |
| G4 | IK_Rig object world == export skeleton world? ← S1 Q4 | **PASS** | S1 Q4: YES (pos 0.0000, rot 0.000 deg) — same in S2 |
| G5 | IK_Rig at rest → export skeleton at engine rest? Is the difference a constant rigid offset? ← S1 Q6 + table | **FAIL** | S1 Q6: NO — 53/53 differ, max pos 24.066 @ rtail, max rot 11.4 deg @ ltalus. Deltas are **not** a constant rigid offset: table spans 23.9232 @ ltalus / rtalus → 24.0008 @ reye → 24.0029 @ pelvis/Motion/cranium/face → 24.0046 @ rradiusX/lradiusX → 24.0086 @ rtibia → 24.0605 @ model_root → 24.0657 @ rtail, rot up to 11.40 deg @ ltalus and 2.40 @ rtail/ltail. Not a rigid offset — a per-bone family of deltas (min ~23.92, max ~24.07). |
| G6 | IK_Rig rotation modes ← S1 Q7 | **PASS** | ['QUATERNION'] (S1 Q7/Q8; S2 Q7/Q8) — same on both rigs, export skeleton included |
| G7 | Non-default flags (no_inherit_rot / inherit_scale / no_local_location) on IK_Rig or export skeleton? ← S1 bone-flags lines | **CLEAR** | Only `[connected]` structural joints on export skeleton (ltalus, rtalus, upper_lumbar, thoracic, cranium) and IK_Rig (upper_lumbar, cranium); reference has ltalus/rtalus. No no_inherit_rot, no inherit_scale, no no_local_location anywhere. |
| G8 | Mirror constraint spaces ← S1 CONSTRAINTS | **ALL WORLD/WORLD** (record, not a gate) | 82 mirror constraints, every one: owner_space=WORLD, target_space=WORLD, use_offset=False, influence=1.0000, mute=False, enabled=True. Copy Rotation: mix_mode=REPLACE, euler_order=AUTO. Copy Location: head_tail=0.0000, use_bbone_shape=False. Cranium: Damped Track (track_axis=TRACK_X) + Copy Rotation (subtarget=face) — same pattern. All target IK_Rig bone subtarget of the same name. IK_Rig itself has 11 constraints (5 Copy Location — rtalus(subtarget=rtibia), ltalus(ltibia), lhand(lradius), rhand(rradius), thoracic(upper_lumbar); 5 IK — ltibia/rtibia/upper_lumbar/rradius/lradius; 1 Track To — cranium). |
| G9 | S3 baseline: max_pos, max_rot ← last line of S3 | **FAIL by design (this is the current-bug baseline)** | S3 compare (rig_armature vs reference_humanoid, frames 18..23, space=armature, b_offset=0): active action on rig_armature = **None** (range=-); reference active action='skeleton_rootAction'. max_pos=396.4441 (@ lblip2), max_rot=180.000 (@ pelvis), mean 124.65/123.21. JKA PROBE COMPARE: FAIL (tol 0.05/0.5). See findings below. |

---

## Stop gates (issue #3 — real, do not improvise)

- **G1 STOP:** G1 is **YES** — 0/53 bones differ by >0.001/0.05°. **NOT triggered.**
- **G7 STOP:** G7 is **CLEAR** — no non-default flag on any bone. **NOT triggered.**

**Overall: no stop. Phase 1 may proceed** on the basis of these results — with the findings below recorded and carried into the IK retarget work.

---

## Findings outside the gate table (recorded, not gated)

1. **Rest ≠ runtime (the core structural fact).** The export skeleton's *stored* rest pose matches GLA rest exactly (G1 PASS) — but its *evaluated* state (constraints applied, IK_Rig at rest) sits ~24.06 units off that rest: skeleton_root rest-state `bone.matrix_local` ≠ evaluated pose. The mirror-constraint evaluation is not a no-op at rest. Two structural views:
   - Q5: IK_Rig rest differs from export skeleton rest on 52/52 shared bones (max pos 24.066 @ rtail, max rot 180.0 deg @ cranium).
   - Q6: with IK_Rig at rest, export skeleton sits at engine rest: NO (53/53 differ; max pos 24.066 @ rtail; max rot 11.4 deg @ ltalus).
   So the mirror is not a trivial re-pose: the export skeleton was animated/committed to GLA by the engine-export machinery (which reads the *stored rest* — the exact-copy import's dependency, G1 PASS), NOT by the constraint evaluation.

2. **On-screen gap (S2, frame 1, reference active).** With the reference loaded (Range 0–239), the export skeleton vs the reference at the same frame is off by max pos 1.671 @ r_d2_j2 / max rot 48.7 deg @ lradius — the reference's importer sets the reference armature at the imported pose, but the export/mirror does NOT follow it (frame 1: mirror is at its constraint-driven state, not the reference's pose). World head delta mirror-ref: model_root (0.0000, 0.0000, -0.0061), pelvis (0.0016, 0.0033, 0.3091), cranium (0.0066, 0.0045, 0.3091), lhand (-0.6486, -0.0807, -1.1502), rhand (0.6565, -0.0807, -1.1464), ltalus (0.1241, 0.0026, 0.3464), rtalus (-0.1177, 0.0010, 0.3468).

3. **S3 baseline (current bug).** After "Load segments → Rig target IK_Rig → Import segment into rig" (BOTH_A1_BL_TR, frames 18..23): the export skeleton carries **no active action** (active action=None; range=-) — the import did not land the imported segment on the mirror armature. Compare fails catastrophically (max 396.44 pos / 180.00 deg). The 0.2.6 fix ("imported action is now kept ACTIVE on the target") does NOT hold in this run — the action is absent. Treat as the primary bug to be diagnosed by the v0.3.0 Phase 1 work, not a false positive.

4. **Reference armature is not the import target.** `reference_humanoid` carries the reference action ('skeleton_rootAction', 0..239) with `b_offset=0` frames; it is a pass-through, not the export path. G1 confirms the *export skeleton* rest matches GLA — that is the dependency for exact-copy import (T1.2).

---

## Outstanding

- **The parameterized probe (S1/S2/S3 interface) is NOT in this repo** — the S-files were produced by a probe that exists outside the tracked tree (the plan-bundle probe path `plans/jka-animator-v0.3.0/jka_probe.py` was never committed anywhere; T0.1 was closed by PR #26 with the committed stand-in being the old dump probe). This record is built from the three sent reports, which are self-contained; the probe source remains to be supplied or re-committed if reproducibility is needed. Do not treat `blender/jka_probe.py` (or `docs/ik-rig/probe.py`, byte-identical) as the producer of these reports.
- Sheng (the person who ran the probe) has not yet re-confirmed the three reports beyond the delivery.
