# H1 — the human checkpoint (test guide)

**Status: not run yet.** Revised 2026-12-09 for the **0.2.7 shipped flow**
(skeleton_root-first import). The previous revision of this guide described the
reference-overlay flow — `reference_humanoid`, the `rig_armature` rename, the
probe-compare script — that machinery was **removed** from the add-on; if any
older document or text mentions it, ignore it and note that in the report.
This is a gate: until it passes, there is no release, no Phase 5, no version
bump. See issue [#11](../../issues/11).

**Who:** Sheng (or the owner — any human in Blender). This is the "owner" step;
it is not pipeline-pickable, and the automated tests cannot do it.

**What it checks:** the whole shipped loop end to end on the target Blender —
install, segments, a named-segment import onto the export skeleton, playback
proof, the preview toggle, replace + undo, the weapon hot-swap with the
engine-derived rotation, the per-row segment remove, and the check.

## Preconditions

- Windows, **Blender 5.1.1** (the target version — the dev container runs
  5.3.0; "it works here" is not evidence).
- **Jedi Academy Import/Export Tools** (`jediacademy` by mrwonko, v2.1.0)
  installed + enabled, as before — it is a user-side install, never bundled
  in the zip (GPL boundary).
- **JKA Anim Tools 0.2.7** installed from the zip
  (Edit → Preferences → Add-ons → Install… → from disk) + enabled. In the
  panel's **Dependencies** box, leave both fields empty when the add-ons are
  installed through Preferences (AnimKit ships bundled inside the zip).
- The rig: `Jedi Academy IK Animation Rig v1.1.blend` (the file the H0 probe
  ran on), opened **fresh — do not save over it**. The rig is GPL/JKA
  content: never commit it anywhere.
- A **Base Path + Character** whose folder under `models/players/` carries an
  `animation.cfg` and a reference `.gla` — the same base setup the H0 probe
  used (the stock `_humanoid` pair is what the automated gates run against).
  If **Load segments** refuses with "no animation.cfg", that is a setup note
  for the report, not something to work around silently.
- Two or three weapon world models (`*_w.glm`) for the weapon section —
  the blaster and `z6_rotary` if the mod has them.

## The steps

### A — install and first look

1. Enable both add-ons, open the rig fresh, 3D viewport → **N** → **JKA** tab.
   **PASS:** the panel body renders, the header line reads
   `v0.2.7 · settings loaded`, and Window → Toggle System Console shows no
   red errors.

### B — base and reference

2. **Base** box: **Base Path** = the mod folder, **Character** = the folder
   name under `models/players`.
3. **Import GLA** box: leave **Reference GLA** empty and it derives from
   Base Path + Character (`<base>/models/players/<char>/<char>.gla`, then
   `model.gla`, then the stock `_humanoid` GLA). Browsing works too —
   picking a **folder** resolves to `<name>.gla` / `model.gla` / the single
   `.gla` inside it.

### C — segments

4. **Segments** box → **Load segments**. Rows read
   `NAME first..last (Nf)`; **Filter** narrows the list; **click a row to
   select it** (the `»` prefix moves); the detail line under the rows shows
   the full contract: name, `first..last`, frame count, loop, fps.
   **PASS:** the selected row's contract matches the cfg — on the stock
   `_humanoid` table, `BOTH_A1_BL_TR` = `18..23 (6 frames) loop -1 fps 30`
   and `BOTH_RUN1` = `12258..12283 (26 frames) loop 0 fps 40`.
   A *modifier-off* icon plus a red `* action differs from the cfg` line is
   **drift** — note it, it is not a fail.

### D — the import (the gate)

5. **Animation (import into a rig)** box → **Rig target**: leave the default
   (the working skeleton — `skeleton_root`). Selecting `IK_Rig` must be
   **refused with a clear error** — try it once; that refusal is the designed
   behavior (T1.4), and the refused import must not create anything.
6. **Search**: type a segment name (e.g. `BOTH_A1_BL_TR`) → the box shows
   `1 match — import` → press **Import**.
   **PASS:** the Results lines report the import; an action named **exactly**
   like the segment exists; an NLA strip sits on `skeleton_root`; a timeline
   marker appears at the range's first frame; and the **scene frame range is
   unchanged** (the import flags the range through the preview range — it
   never overwrites `frame_start`/`frame_end`).
7. **Playback proof — the heart of this checkpoint.** Press **Preview on
   export skeleton** (it mutes the skeleton's IK-mirror constraints — 82 on
   this rig — so the imported action is what you see). Scrub through the
   segment's range: **the skeleton's pose must change frame to frame.**
   Make sure `skeleton_root` is visible in the viewport (the reference meshes
   in the MODELS collection are display reference — the check is the export
   skeleton's pose). **A frozen pose is a FAIL** — that is the exact bug
   class this checkpoint exists to catch (the 0-based strip mapping freeze).
   Press **Preview on export skeleton** again → the constraints come back and
   the IK-followed pose returns. Both directions, cleanly.
8. **Re-import** the same segment → the action is **replaced** — no
   `NAME.001` anywhere (Dope Sheet / NLA).
9. **Undo:** press **Ctrl+Z** step by step until the imported action, its NLA
   strip and the marker are gone and the constraints are back. Note how many
   presses it took — each import and each Preview toggle is one undo step.
   Do not save the file at any point.

### E — weapon hot-swap (the derived-rotation re-test)

10. **Weapon** box: **Weapon .glm** = a blaster world model (`*_w.glm`) →
    **Swap weapon**. **PASS:** the old weapon hides (restorable), LOD 0
    attaches to the hand tag on the posing rig, and the weapon lands
    **in-hand with the correct orientation**. The rotation is now derived
    from the `*r_hand` tag frame instead of the empirical X−90/Z90 — it
    should look identical to the last field test. If a weapon lands
    rotated, that is a FAIL data point: screenshot + weapon name.
11. Repeat with `z6_rotary` (or whichever weapon errored before): it must
    import with **no** `Bone XSISceneRoot not found` error (the `*default`
    skeleton fix).
12. Swap a third weapon: one active per scene — the previous one hides, the
    new one attaches.

### F — segment remove (new in 0.2.7) — on a SCRATCH copy

13. Removal **saves `animation.cfg` immediately** — there is no undo for a
    file write. Do this section on a **duplicated character folder** (copy
    the folder, point Base Path at the copy), or on a segment you can re-add
    exactly.
14. Select a row → press its per-row **X**. **PASS:** the cfg is saved
    immediately and the Results line echoes the removed segment's **full
    contract** (`first..last`, N frames, loop, fps) so an accidental removal
    is re-addable exactly. Re-add it with **Add segment** (Name, First frame,
    Frames, Loop point, FPS) using those echoed values → the row comes back.

### G — events rows and the check

15. **Events** box (skip with a note if the character has no
    `animevents.cfg`): **Load events** → rows read `#key TYPE data` →
    **click a row** and the `»` selection follows the row you clicked
    (per-row select buttons). Add / Remove / **Save events** as desired —
    Save validates before writing (a bad event is refused, file untouched).
16. **Check** box → **Run check**. **PASS:** 0 errors for the gate character.
    Warnings (unknown segment names and the like) are honest findings — note
    them, they do not fail the checkpoint.

### H — screenshot and report

17. Screenshots: (a) the viewport at a frame inside the imported segment with
    **Preview on** — the skeleton visibly posed, not collapsed, not shifted,
    not drifting — with the JKA panel visible; (b) the weapon shots from
    steps 10–11.
18. Report: **PASS/FAIL per step, one line each**, plus the screenshots, the
    Results lines, and any console errors.

## PASS

Every step above passes. **STOP on any FAIL** — attach the report and say
STOP; no Phase 5, no release until it passes. The most likely honest outcomes:

- **Frozen pose on playback** → the strip/slot mapping bug is back — note the
  segment and the frames.
- **A weapon lands rotated** → the derived-rotation change regressed —
  screenshot + weapon name.
- **`XSISceneRoot` error returns** → the `*default` skeleton fix regressed.
- **Rest-divergence-style compare noise** → not applicable anymore; the
  probe-compare step is gone with the old flow. Do not recreate it.

## Known limits — do not confuse these with regressions

- The import is a direct jediacademy **RANGE import onto `skeleton_root`** —
  no reference armature, no throwaway objects, and the scene frame range is
  never overwritten (the preview range flags the segment instead).
- The first import after opening the rig can take a few seconds — the RANGE
  import is synchronous and the window may briefly freeze. Expected.
- Blender can only express loop yes/no; a cfg loop point `N>0` stays in the
  cfg, read-only here.
- The EULER rotation path is implemented but untested (the fixtures are all
  QUATERNION); AXIS_ANGLE is refused by design.
- Custom-range import (**Name / First / Frames / FPS** → **Import custom
  range into rig**) does **not** touch the cfg — that is Add segment's job.
  Testing it is optional; if a custom range is imported, the action is named
  after the typed name and the cfg stays byte-identical.
