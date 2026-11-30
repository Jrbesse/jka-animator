# H1 — the human checkpoint (test guide)

**Status: not run yet.** This is the first human check of the 0.3.0 exact-copy
import path. It is a gate: until it passes, nothing ships, no release, no version
bump, no Phase 2. See issue [#11](../../issues/11).

**Who:** Sheng (or the owner — any human in Blender). This is the "owner" step;
it is not pipeline-pickable, and it is not something the automated tests can do.

**What it checks:** the whole 0.2.6→0.3.0 path end to end — a segment imported
onto the export skeleton, previewed against the IK rig, compared against the
reference, and undone with Ctrl+Z.

**Reference:** issue [#11](../../issues/11) is the authoritative checklist. This
guide explains how to do each step and what PASS looks like.

## Preconditions

- T1.1–T1.7 are landed on `main` (commit `b4ad029`) and every gate is green
  (50/50 unit tests, 19/19 paths, b5 9/9).
- H0 has been run and the STOP gates cleared by the owner (G1 PASS, G7 CLEAR;
  G5 and G9 FAIL **by design** — rest-vs-engine-rest divergence and the 0.2.6
  side-effect baseline, see `docs/ik-rig/probe/ANSWERS.md`).
- You have the rig file fresh (the gitignored fixture in this repo is
  `fixtures/ik-rig/doc_9f2fca7e0a77_Jedi_Academy_IK_Animation_Rig_v1.1.blend`;
  it is 53-bone export skeleton + 64-bone IK_Rig + 82 unmuted constraints —
  do **not** commit it).
- A reference character (benchmark: `rax_joris` — never `assassin_droid`; the
  fixture is a JKA playerModel with no own animation data, only the stock
  `_humanoid` GLA).

## The six steps

Open the rig **fresh** (do not save anything afterwards).

1. **Load reference.** JKA panel → Reference → Reference Mode = **Range**,
   Start = **0**, Frames = **240** → press **Load reference GLA**.
   The reference appears as a separate armature (`reference_humanoid`); the
   working skeleton is renamed to `rig_armature` (it was `skeleton_root` — the
   same object, renamed so the reference importer can't reuse it). Review the
   scene: `reference_humanoid`, `rig_armature`, `IK_Rig`, and the meshes.
2. **Load segments.** JKA panel → Segments → **Load segments**. Then click the
   `BOTH_A1_BL_TR` row to select it and confirm the segment details read
   `first = 18`, `frames = 6`, `fps = 30`.
3. **Import.** JKA panel → Animation box → **Rig target** = the export skeleton
   (`rig_armature` — the default "(auto: working skeleton)" is correct; never
   the `IK_Rig`, which T1.4 refuses with a clear error) → **Segment** =
   `BOTH_A1_BL_TR` → press **Import segment into rig**.
   Expected: the panel reports the import (action `BOTH_A1_BL_TR` keyed onto
   `rig_armature`, plus an "…the export skeleton follows IK_Rig. Press 'Preview
   on export skeleton'…" note). The scene **frame range is unchanged** — the
   preview range (frames 18–23) flags the segment instead of touching
   `frame_start`/`frame_end`. Your previous active action (if any) is restored.
4. **Preview.** Press **Preview on export skeleton** under the Rig target box.
   Expected: the message reports how many constraints were muted (~82 on this
   fixture). The export skeleton is a passive mirror of the IK rig — its
   constraints are what park the pose on the imported action — so muting them
   lets you SEE the imported pose instead of the IK-followed one. Pressing the
   button again unmutes exactly the same constraints ("preview off"). The button toggles: press it again to
   unmute exactly the same constraints ("preview off").
   *Note: with 0 constraints unmuted there is nothing to mute, so the toggle is
   a no-op on this fixture.*
5. **Compare.** Probe compare, frames **18–23**, pos_tol **0.01**, rot_tol
   **0.1**, out `probe_H1.txt`.
   Honest status: the H0 "probe compare" (the S3-style script that produced
   `docs/ik-rig/probe/probe_S3_compare.txt`) is a Text Editor script, and it is
   **not committed to this repo** — do not fabricate its output. Two honest
   paths:
   - Recreate the S3-style compare in the Text Editor as Sheng did for H0
     (the output format is `probe_S3_compare.txt`'s: `JKA PROBE COMPARE: PASS`
     with max_pos/max_rot + worst bones), then save it as `probe_H1.txt`.
   - Or use the committed automated equivalent as your proxy — b5, below — plus
     the human checks in steps 4–6. **Do not claim PASS from this alone.**
   The b5 fidelity check is the automated side of the same gate:
   `cd ~/work/jka-animator && S=~/.hermes/profiles/dev/cache/scratch/jka_blender && ~/work/blender/blender-5.3.0-linux-x64/blender --background fixtures/ik-rig/doc_9f2fca7e0a77_Jedi_Academy_IK_Animation_Rig_v1.1.blend --factory-startup --python blender/b5_import_check.py -- --base $S/gabase --character rax_joris --addon-dir $S/jediacademy`
   → expect `B5 CHECK PASSED (9/9)` and (via the check-2 line)
   **39/53 exact-copy bones** on the export skeleton and **0/52** on IK_Rig —
   the 39/53 exact-copy verdict *is* the fidelity gate; the ~14 non-exact bones
   are honest rest-divergence (G5, known and accepted).
6. **Screenshot.** Set the timeline to frame **20** (inside the segment), switch
   to a front/side camera, and take a viewport screenshot. The imported rig must
   visibly overlay the reference skeleton pose — not collapsed, not shifted,
   not drifting. Save it next to the report.
7. **Undo.** Press **Ctrl+Z** once (the import operator is undoable — T1.7).
   Expected: the `BOTH_A1_BL_TR` action and its NLA strip are **gone**; the
   previous active action (if any) is back; the preview range is cleared or
   left as-is (either is fine — it is not a scene-range change). Do not undo
   twice — one Ctrl+Z is the import.

## PASS

All of the following, and nothing else:

- `JKA PROBE COMPARE: PASS` (step 5) — or, if the compare script is not
  recreated, the b5 fidelity line above **plus** the human checks below, with
  the report explicitly stating that the S3-style compare is missing.
- The mesh visibly overlays the reference skeleton (steps 4 and 6).
- Ctrl+Z removes the import cleanly (step 7).

## STOP conditions

Any FAIL → attach the report (probe output + screenshot + the b5 line if run),
say STOP, and **do not proceed to Phase 2**. The most likely honest outcomes:
- G5/G9-style FAIL on the compare (rest divergence) — that is the known
  baseline, not necessarily a regression; note it and decide with the owner.
- An export skeleton that imports with a shifted/collapsed pose — a real bug;
  attach the report.
- 0 exact-copy bones or a crash — real bug; attach the report.

## Known limits — do not confuse these with a regression

- Exact-copy covers **39/53** bones on the export skeleton (chain+rest match).
  ~14 bones are honestly excluded (rest divergence, G5) — expected.
- IK_Rig exact-copy is **0/52** (expected) — and T1.4 refuses it as a target.
- The EULER rotation path is implemented but untested (fixture is all-QUATERNION);
  AXIS_ANGLE is refused by design (matrix_basis propagation unverified).
- The fixture is gitignored and GPL/JKA — never commit it.
