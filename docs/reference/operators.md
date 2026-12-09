# Operator & panel reference

Complete reference for the add-on's registered classes, verified against
the live registry: `packaging/b4_register_smoke.py` run on a freshly
built release zip (Blender 5.3.0, `--factory-startup`) reports
**22/22 operators + panel `JKA_PT_Main` registered**, unregister clean.

All 22 operators live in the `jka_anim` sub-block. Operators are thin
delegates: they read the scene properties below, call the bpy-free core,
and report via `self.report()` and the Results collection.

## The 22 operators

### B1 — rig, export

**`jka_anim.prep_rig`** — *Prep rig for export*
- **Inputs:** none (the scene's `skeleton_root` mirror armature).
- **Effect:** strips IK constraints and zeroes stored pose offsets on the
  mirror, **in memory only** (the .blend is never saved); restores the
  legacy g2 scale for export. Reports the count of stripped constraints.

**`jka_anim.export_gla`** — *Export GLA*
- **Inputs:** the shared `basepath` + `character` (the output, in-GLA
  path and reference are **derived**:
  `<base>/models/players/<char>/<char>.gla`), `exp_ref` (base-relative
  reference GLA, default `models/players/_humanoid/_humanoid.gla` —
  copies bone indices), `exp_custom_frames` + `exp_frame_start`/
  `exp_frame_end` (off = the scene's current frame range), `addon_dir`.
- **Effect:** exports `skeleton_root` to .gla via the jediacademy add-on,
  restores the legacy g2 scale. Validate afterwards with `check_run`.
- **Errors:** `no Base Path set — set it at the top of the panel (the
  mod folder that contains models/players)`; `set the Character (the
  folder under models/players, e.g. assassin_droid) so the output path
  can be derived`; any export failure (e.g. `Could not find reference
  GLA` on an absolute `exp_ref`).

### B2 — segments (`animation.cfg`)

**`jka_anim.segments_load`** — *Load segments*
- **Inputs:** the shared `basepath` + `character`, `animkit_dir`
  (override; empty = the bundled copy).
- **Effect:** parses the character's `animation.cfg` into the Segments
  list and drift-checks the scene's actions against the cfg (per row:
  has-action + drift flags). Results: `<n> segments loaded` + warnings.

**`jka_anim.segment_jump`** — *Jump to segment*
- **Inputs:** selected segment row (`seg_selected`), `seg_jump_create`
  (default on), the **Rig target** (`target_arm` — where the action's
  NLA strip lands; default the working skeleton).
- **Effect:** sets the playhead to the segment's first frame; when
  `seg_jump_create`, creates the action (named exactly like the segment,
  with the cfg's loop/fps in its `g2_sequence_prop`) and NLA strip when
  missing. Reports each created artifact.

**`jka_anim.segment_apply`** — *Apply to action*
- **Inputs:** selected segment row.
- **Effect:** writes the cfg's loop/fps into the action's
  `g2_sequence_prop`; clears the row's drift flag. Blender can only
  express loop yes/no — a cfg loop point `N>0` stays read-only.
- **Errors:** `no action named 'X' — press Jump (create) first`;
  `action 'X' has no g2_sequence_prop (created outside the jediacademy
  importer)`.

**`jka_anim.segment_add`** — *Add segment*
- **Inputs:** `seg_new_name`, `seg_new_first`, `seg_new_num`,
  `seg_new_loop` (-1 none / 0 loop / N loop point), `seg_new_fps`.
- **Effect:** appends the segment to `animation.cfg` and **saves
  immediately** (line-preserving write — untouched lines byte-identical);
  mirrors the row into the panel.
- **Errors:** `give the new segment a name`; `segment 'X' already exists`.

**`jka_anim.segment_remove`** — *Remove segment*
- **Inputs:** the row index (each Segments row carries an **X** button;
  without one, the selected row).
- **Effect:** removes the segment's line from `animation.cfg` and
  **saves immediately** (line-preserving write — untouched lines
  byte-identical); drops the panel row, clamps `seg_selected`, and keeps
  the index-keyed Events target (`evt_segment`) on the same segment. The
  Results line carries the full contract (range, frames, loop, fps) so
  the segment can be re-added exactly; a scene action named after the
  segment stays. No UNDO on purpose — a file write is not
  Blender-undoable (the issue's Note).
- **Errors:** `no segments loaded — press Load in the Segments box`;
  `no segment row selected`; `segment 'X' is not in the loaded
  animation.cfg`; `segment 'X' appears N times in the loaded
  animation.cfg — fix the duplicate by hand before removing it`.

**`jka_anim.segment_select`** — *Select segment*
- **Inputs:** the row index (the segment rows are drawn as buttons, not a
  numeric field).
- **Effect:** sets `seg_selected` to the clicked row — Jump / Apply / Import
  act on the selected row.

### B2 — events (`animevents.cfg`)

**`jka_anim.events_load`** — *Load events*
- **Inputs:** `evt_block` (`LOWER`/`UPPER` — the engine's block names; the
  file headers are `LOWEREVENTS`/`UPPEREVENTS`), `evt_segment` (the loaded
  Segments).
- **Effect:** lists the events of the chosen block + segment.

**`jka_anim.event_select`** — *Select event*
- **Inputs:** the row index (the event rows are drawn as buttons, not
  per-row fields on the shared scalar — the segment-rows pattern).
- **Effect:** sets `evt_selected` to the clicked row — Remove event acts
  on the selected row.

**`jka_anim.event_add`** — *Add event*
- **Inputs:** `evt_new_type` (the 6 editable `AEV_*` types — see
  [formats](formats.md#animeventscfg)), `evt_new_key`, `evt_new_data`
  (space-separated fields per type; the panel prints the expected
  layout under the field).
- **Effect:** appends the event **in memory** — press Save to write.

**`jka_anim.event_remove`** — *Remove event*
- **Inputs:** selected event row (`evt_selected`).
- **Effect:** removes it **in memory** — press Save to write.

**`jka_anim.events_save`** — *Save events*
- **Effect:** **validate-on-write** — reparses + validates the edited
  events against the segment table, then writes `animevents.cfg`. On
  validation failure the file is **not touched**; every error line lands
  in the Results box (red) with `write blocked — see the Results box`.

### B2 — saber (`saberanims.cfg`)

**`jka_anim.saber_validate`** — *Validate saber cfg*
- **Inputs:** the shared `basepath`, `saber_cfg` (override; empty =
  `<base>/ext_data/saberanims.cfg`).
- **Effect:** parses + validates the sheet; lists each style's `openAnim`.
  A **missing file is not an error** — the engine falls back to its
  built-in style sheet (Results says so).

**`jka_anim.saber_preset_apply`** — *Apply saber preset*
- **Inputs:** `saber_preset` (dropdown: guard + one attack per saber
  style, from the cfg or the built-in fallback sheet), the **Rig
  target** (`target_arm` — the armature the NLA strip lands on; default
  the working skeleton).
- **Effect:** three coordinated artifacts, named exactly like the cfg
  segment: (1) the `animation.cfg` segment — added + **saved** when new
  (next free frame, num=20, loop=-1, fps=20; an existing segment's cfg
  values are the truth), (2) the action (loop/fps per the segment),
  (3) the NLA strip. Moves the playhead to the segment start.

### B2 — import (GLA → rig)

**`jka_anim.anim_import`** — *Import animation* (two panel buttons:
*Import*, *Import custom range into rig*)
- **Inputs:** the **Rig target** (`target_arm` — must be the skeleton
  object itself (`skeleton_root`); an IK control rig is refused), the
  operator property `custom` (false = the **Search** box pick, true =
  the typed custom range), `imp_search` (a loaded segment name or
  substring; an exact match wins, a unique substring is picked,
  multiple matches are refused with the candidates listed), and for
  custom: `imp_name`, `imp_first`, `imp_frames`,
  `imp_fps`. The source GLA is the derived reference GLA (`ref_gla`
  override or `<base>/models/players/<char>/<char>.gla` / `model.gla` /
  stock `_humanoid`).
- **Effect:** RANGE-imports the frame range **directly onto the target
  skeleton** (no overlay, no throwaway armature, no rename dance, no
  probe/copy — the target is the export skeleton itself), then:
  - renames the imported action to the segment's name (or the typed
    name) with the cfg's loop/fps in `g2_sequence_prop` (custom ranges:
    loop=False, typed fps); the importer keys the action action-local
    (0..frames-1);
  - the target's previous active action is kept (the scene's previous
    `ad.action` is restored after the strip lands — the strip plays the
    import while the active action is the user's); the import flags the
    range through the **preview range** (`use_preview_range = True`,
    `frame_preview_start = first`, `frame_preview_end = first + frames - 1`)
    instead of overwriting `frame_start`/`frame_end` — the exporter
    reads the scene range and has its own `exp_frame_start`/`exp_frame_end`
    override fields;
  - a timeline marker at the range's first frame (deduped by name);
  - the playhead lands on the segment's first frame.
  - **Re-import replaces** the existing action of the same name (its
    strips on every armature are removed first — no `NAME.001`; the
    purge happens before the import so a range error leaves the
    existing import untouched).
- **Errors:** `no segments loaded — press Load in the Segments box`;
  `type a segment name or a substring (Animation box)`;
  `no loaded segment matches '<q>'`; the multiple-match refusal
  (`N segments match '<q>' — refine the search: <names>`);
  `give the custom import a name`;
  `the custom range needs at least 1 frame`; `frames A..B are outside
  the GLA (it holds N)`; the target-not-a-skeleton refusal.

**`jka_anim.mirror_preview`** — *Preview on export skeleton*
- **Inputs:** none (in-memory state on the export skeleton).
- **Effect:** toggles the export skeleton's 82 copy constraints (they
  follow the IK rig). Muting them lets the imported action be seen on the
  skeleton; toggling off restores exactly the muted constraints. The
  toggle is harmless on rigs without constraints (a no-op) and is
  cleared by Prep rig (the stored ids are stale once the constraints are
  removed — T1.6).

**`jka_anim.markers_from_segments`** — *Markers from segments*
- **Inputs:** the loaded Segments, `marker_offset` (default 0 — the
  GLA workflow is 0-based like the engine).
- **Effect:** one timeline marker per segment on
  `first_frame + marker_offset`; existing markers of the same name are
  **moved**, not duplicated.

**`jka_anim.markers_clear`** — *Clear markers*
- **Effect:** removes every timeline marker in the scene.

### B3 — check + fingers

**`jka_anim.check_run`** — *Run check*
- **Inputs:** the shared `basepath` + `character` (the Check box reuses
  the **Base** box — there is no separate check path) → resolves
  `<base>/models/players/<character>`.
- **Effect:** runs animkit's `check` over the directory (GLM + GLA +
  cfgs + skin; see [validation](validation.md)) and fills Results:
  summary line (error icon when failed), then errors, then warnings.
  A crash inside animkit's check is reported as a tool-bug error, never
  as a finding.
- **Errors:** `check: no such directory: ... — expected a character or
  skeleton dir under models/players/ in the basepath`.

**`jka_anim.finger_preset`** — *Finger preset* (×3 panel buttons:
Grasp / Fist / Open)
- **Inputs:** the operator property `preset` ∈ `GRASP`/`FIST`/`OPEN`.
- **Effect:** poses the 12 engine finger bones
  (`l/r_d1_j1, l/r_d1_j2, l/r_d2_j1, l/r_d2_j2, l/r_d4_j1, l/r_d4_j2`)
  to the preset, **relative to each hand's current pose** (hands never
  touched); keys them at the current frame when the armature has an
  active action (Results says which happened). On rigs whose
  `skeleton_root` is a passive mirror, the operator follows the copy
  constraint to the driver armature and poses that.
  - **FIST** = `BOTH_P6_S6_TR` pool frame 10370 — the right-hand blaster
    grip + its rig mirror (no stock segment clenches both hands).
  - **OPEN** = `BOTH_STAND1` pool frame 14578 — the stock relaxed
    weapon-stand hand.
  - **GRASP** = per-bone quaternion slerp midpoint of FIST↔OPEN +
    translation midpoint.
- **Errors:** `no armature in the scene (load the IK rig first)`;
  `bone 'X' missing from <arm> — the rig must be the _humanoid skeleton`.

### B3a — weapon (`*_w.glm`) — item 4

**`jka_anim.weapon_swap`** — *Swap weapon*
- **Inputs:** the shared `basepath` (walks up to the folder that owns
  `models/` when unset), `weapon_path` (an absolute `*_w.glm` path —
  validated, `.glm`, existing), `active_weapon_objs` (the tracked set from
  previous swaps), the scene's reference weapons (in-scene `CHILD_OF`-
  constrained roots — the fixture's blaster/saber set).
- **Effect:** imports the weapon via the jediacademy GLM importer
  (`import_scene.glm`, `loadAnimations='NONE'`, scale 100) with the
  skeleton **forced to the default** (`glaOverride='*default'`) — a weapon
  is a static world model, so it must not reuse the scene's
  `skeleton_root`; without this, a weapon whose `.glm` references a
  `.gla` carrying its own skeleton (e.g. the z6, whose skeleton has a
  bone the character rig lacks) fails with *"Bone … not found in
  existing skeleton_root armature"*. Hides the previously swapped weapon
  + the reference weapons (kept in the scene, viewport/render-hidden —
  restorable); keeps only LOD 0 (LOD 1/2 hidden with their full
  descendant trees, `*flash_`/`*parent_` included); attaches the LOD 0
  root to the right-hand tag bone (`rhang_tag_bone`) on the **working
  rig** — the mirror's copy constraint is followed to its driver
  armature (the same rig the fixture's reference weapons attach to), not
  the export mirror — and applies the in-hand orientation offset (root
  local rotation **X −90° / Z 90°**, `WEAPON_ROTATION_OFFSET`; the
  CHILD_OF composes it at eval time) so the model sits correctly in the
  hand. The offset is **derived**, not measured: it is the bone→tag
  frame rotation computed from the `*r_hand` Ghoul2 tag's own vertices
  (decision #32 — `weaponswap.in_hand_rotation_offset`, the derivation
  and its sources in `weaponswap.TAG_AXES_IN_BONE_FRAME`, re-checked by
  `tests/test_weapon.py`); it independently confirms the empirical
  X−90/Z90 field value. Rig-scoped: re-derive the relation for a
  different rig's hand bone. Records `active_weapon` + the new object
  set; reports the swap path + bone in the Results collection.
- **Errors:** no Weapon .glm path; file missing; not a `.glm`; no
  `scene_root`; no new objects created (import failure); no LOD 0 root;
  no armature in the scene; the armature lacks the hand bone.

## The panel (`JKA_PT_Main`)

3D view → sidebar (**N**) → category **JKA**. Boxes, top to bottom:
**Base (set once — everything derives from it)**, **Rig**, **Export GLA**,
**Weapon (one active per scene)**, **Segments (animation.cfg)**,
**Animation (import into a rig)**, **Labels (timeline markers)**,
**Events (animevents.cfg)**, **Check (Base Path + Character)**,
**Fingers (12 bones: d1/d2/d4 x j1/j2 per hand)**, **Saber
(saberanims.cfg — JA-Enhanced event mapping, optional)**, **Results**,
**Dependencies (leave empty when installed in Preferences)** — every
field carries a visible label. Settings
(basepath, character, ranges, overrides) are persisted to a JSON in the
user config dir and restored on the next session (auto-disabled in
headless).

Segment row icons: `NONE` = no action, `ACTION` = action present,
`MODIFIER_OFF` (+ red `* action differs from the cfg` line) = drift.
Event rows display `#<keyframe> <TYPE minus AEV_> <data>` and are
selection buttons (`» ` prefixes the selected row, as with the segment
rows — clicking a row selects it; Remove event acts on the selection).

### Scene properties (`bpy.types.Scene.jka_anim`)

All properties live on the Scene (persist while the file is open; the
headless scripts use the same values via the CLI).

| Property | Type / default | Meaning |
|----------|----------------|---------|
| `basepath` | dir, `""` | The ONE mod folder — the directory that contains `models/players`. Set once; the reference GLA, export output, in-GLA name, cfgs and check all derive from it. |
| `character` | string, `_humanoid` | The folder under `models/players` (a real character or `_humanoid`). |
| `ref_gla` | file, `""` | Import source GLA (base-relative or absolute). Empty = derive: `<base>/models/players/<character>/<character>.gla` when present, else the NPC convention `model.gla`, else the stock `_humanoid` GLA. |
| `exp_ref` | string, `models/players/_humanoid/_humanoid.gla` | Base-relative reference GLA (bone indices). |
| `exp_custom_frames` | bool, off | Off = scene frame range; on = the two fields below. |
| `exp_frame_start` / `exp_frame_end` | int, `0` / `239` | Custom export range. |
| `weapon_path` | file, `""` | The `*_w.glm` weapon to swap in (required by the swap). |
| `active_weapon` | string, `""` | The path of the currently active weapon. |
| `active_weapon_objs` | string, `""` | Comma-separated names of the active weapon's imported objects (the restore/hide set). |
| `addon_dir` | dir, `""` | Only if the separately-installed `jediacademy` is not enabled in Preferences: the dir containing the `jediacademy` package. |
| `animkit_dir` | dir, `""` | Override; empty = the copy **bundled** in the add-on (`lib/animkit`). |
| `saber_cfg` | file, `""` | Explicit `saberanims.cfg` path; empty = `<base>/ext_data/saberanims.cfg`. |
| `segments` | collection of `JkaAnim_Segment` | One row per cfg segment: `name`, `first_frame`, `num_frames`, `loop_frames`, `fps`, `has_action`, `drift`. Read-only display — Load refreshes it; files are edited via the core + the add/save ops. |
| `seg_selected` | int | Selected segment row. |
| `seg_filter` | string, `""` | Substring filter for the segment list (the list draws at most 50 rows). |
| `seg_jump_create` | bool, on | Jump: also create the action + NLA strip when missing. |
| `seg_new_name` / `seg_new_first` / `seg_new_num` / `seg_new_loop` / `seg_new_fps` | string / `0` / `20` / `-1` / `20` | The Add-segment fields (`seg_new_loop`: -1 none, 0 loop, N loop point). |
| `events` | collection of `JkaAnim_Event` | One row per event of the selected block+segment: `etype`, `key_frame`, `data`, `line`, `block_index`. |
| `evt_selected` | int | Selected event row (index; set by clicking an Events row button). |
| `evt_block` | enum, `LOWER` | `LOWER` / `UPPER` (engine names; file headers `LOWEREVENTS` / `UPPEREVENTS`). |
| `evt_segment` | enum (loaded segments) | The segment whose events are listed. |
| `evt_new_type` | enum, `AEV_SOUND` | The 6 editable event types (formats §animevents.cfg). |
| `evt_new_key` | int, `0` | Key frame, relative to the segment start. |
| `evt_new_data` | string | Space-separated data fields (the panel prints the layout). |
| `saber_preset` | enum (re-read from cfg each redraw) | Guard + one attack per style. |
| `target_arm` | enum (armature objects; scene UI state) | The **Rig target** for Jump / Saber / Import. Stored id = the armature object name; a stale id (renamed/deleted) is healed to the default at draw. Default resolution: `skeleton_root` (the working skeleton), else the first armature. The import refuses any target that is not the skeleton object itself (IK control rig — see the import section). |
| `imp_search` | string | The Import box's search query — exact name wins, a unique substring is picked, multiple matches are refused with the candidates listed. |
| `imp_name` / `imp_first` / `imp_frames` / `imp_fps` | string / `0` / `20` / `20` | The custom-range import fields (name, first frame, frame count, fps). |
| `marker_offset` | int, `0` | Frames added to each timeline marker's first frame (0-based by default; 1 for 1-based work). |
| `results` | collection of `JkaAnim_Result` | `text` + `is_error` — every operator's output. |
