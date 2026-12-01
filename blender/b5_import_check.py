"""b5_import_check.py — named-animation import (Sheng retest #2/#3/#4 +
the timeline-marker labels) headless functional driver.

Runs in `--background` Blender 5.3 on the JustJordyn IK-rig fixture
(scene holds the working skeleton: object 'skeleton_root', 53 bones,
and the IK rig: object 'IK_Rig', 64 bones with the chained finger
hierarchy):

  blender --background IKRIG.blend --factory-startup \\
      --python blender/b5_import_check.py -- \\
      --base /path/to/mod-folder --character rax_joris \\
      [--animkit-dir DIR] [--addon-dir DIR]

(--character: the mod character whose data the import flows through.
Default ``rax_joris`` (owner-set benchmark — a JKA playerModel that
has no own animation data and only uses the stock ``_humanoid`` GLA;
it needs a character folder under models/players with an animation.cfg).
Do NOT use assassin_droid — it has no JKA bearing and a non-canonical
36-bone droid skeleton.)

Checks (each via bpy.ops where the panel would; exit 0 +
'B5 CHECK PASSED' when all hold):
  1. named import into the working skeleton: BOTH_RUN1 -> action with
     the cfg's g2 props, NLA strip on the skeleton, timeline marker at
     the first frame
  1b. scene frame range unchanged by the import (T1.5: no 0.2.6 side
     effect — the import must not overwrite frame_start/end)
  2. strip contract (T1.7 playback): the strip maps height action-local
     0..num-1 to scene first..first+num-1 — the action is keyed
     action-local by the RANGE importer; a wrong mapping freezes the
     mesh (the bug the absolute-frame mapping fixed)
  3. custom range: typed name/first/frames -> action created, cfg file
     byte-identical, marker at the typed first frame, g2 (False, fps)
  4. IK rig target: the import operator REFUSES an IK control rig
     (CANCELLED, no new action, pre-existing action survives)
  5. saber preset + jump honor 'Rig target' (the strip lands on the
     chosen armature, not the active one)
  6. markers from segments: one per segment on the first frame (offset
     0), offset 1 moves them all, clear removes them
  7. re-import replaces: still exactly one action per name (no .001)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def _arg(args, name, default):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return default


def _action_fcurves(action):
    """All of an action's fcurves, version-tolerant: 4.x keeps
    ``action.fcurves``; 5.x moved them into the layered action
    (``action.layers[].strips[].channelbags[].fcurves``)."""
    fcs = getattr(action, "fcurves", None)
    if fcs is not None:
        return fcs
    out = []
    for layer in (getattr(action, "layers", None) or []):
        for strip in (getattr(layer, "strips", None) or []):
            for bag in (getattr(strip, "channelbags", None) or []):
                out.extend(bag.fcurves)
    return out


def _strip_on(arm, action):
    if arm is None or arm.animation_data is None:
        return 0
    n = 0
    for t in arm.animation_data.nla_tracks:
        for s in t.strips:
            if s.action is action:
                n += 1
    return n


def main():
    import bpy
    import jka_anim_tools
    from jka_anim_tools import anims, nla
    import jka_anim_tools.panel as jka_panel

    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    base = _arg(args, "--base", "")
    character = _arg(args, "--character", "rax_joris")
    animkit_dir = _arg(args, "--animkit-dir",
                       os.environ.get("JKA_ANIMKIT_DIR", ""))
    addon_dir = _arg(args, "--addon-dir", "")
    if not base:
        raise SystemExit("b5_import_check: pass --base <mod folder>")

    jka_anim_tools.register()
    p = bpy.context.scene.jka_anim
    p.basepath = base
    p.character = character
    p.animkit_dir = animkit_dir
    p.addon_dir = addon_dir

    scene = bpy.context.scene
    mirror = scene.objects.get("skeleton_root")
    ik = scene.objects.get("IK_Rig")
    if mirror is None or mirror.type != "ARMATURE":
        raise SystemExit("b5_import_check: no 'skeleton_root' armature")
    if ik is None or ik.type != "ARMATURE":
        raise SystemExit("b5_import_check: no 'IK_Rig' armature")

    failures = []
    check_count = 0

    def check(num, what, cond, detail=""):
        nonlocal check_count
        check_count += 1
        status = "ok " if cond else "FAIL"
        print(f"  [{status}] {num}. {what}"
              + (f" — {detail}" if detail and not cond else ""), flush=True)
        if not cond:
            failures.append(what)

    # 1. named import into the working skeleton (default target)
    ret = bpy.ops.jka_anim.segments_load()
    segs = [(s.name, s.first_frame, s.num_frames, s.loop_frames, s.fps)
            for s in p.segments]
    run1 = next((s for s in segs if s[0] == "BOTH_RUN1"), None)
    if run1 is None:
        raise SystemExit(f"BOTH_RUN1 missing from the {character} cfg")
    run1_i = next(i for i, s in enumerate(segs) if s[0] == "BOTH_RUN1")
    p.target_arm = "AUTO"  # resolver default: the working skeleton
    p.imp_segment = str(run1_i)
    fs0, fe0 = scene.frame_start, scene.frame_end
    ret = bpy.ops.jka_anim.anim_import()
    check("1b", "scene frame range unchanged by the import (T1.5)",
          scene.frame_start == fs0 and scene.frame_end == fe0,
          f"start {scene.frame_start}/{fs0} end {scene.frame_end}/{fe0}")
    act = bpy.data.actions.get("BOTH_RUN1")
    props = nla.action_props(act)
    m2 = scene.objects.get("skeleton_root")  # the mirror, unchanged name
    strip_n = _strip_on(m2, act) if act else 0
    marker = next((m for m in scene.timeline_markers
                   if m.name == "BOTH_RUN1"), None)
    check(1, "named import -> working skeleton",
          "FINISHED" in ret and act is not None
          and props == (run1[3] != -1, run1[4])
          and m2 is not None and m2.type == "ARMATURE" and strip_n == 1
          and marker is not None and marker.frame == run1[1]
          and scene.objects.get("_jka_import_tmp") is None,
          f"ret={ret} act={act.name if act else None} props={props} "
          f"strip_n={strip_n} marker={marker.frame if marker else None} "
          f"mirror={m2.name if m2 else None}")
    if act is None:
        raise SystemExit("check 1 failed hard — cannot continue")

    # 2. strip contract (T1.7 playback): the strip maps scene
    #    first..first+num-1 -> action-local 0..num-1 (the RANGE importer
    #    keys action-local); a wrong mapping plays unkeyed zeros and
    #    freezes the mesh
    strip = nla.strip_for_action(m2, act)
    strip_ok = (
        strip is not None
        and strip.frame_start == run1[1]
        and strip.frame_end == run1[1] + run1[2] - 1
        and strip.action_frame_start == 0
        and strip.action_frame_end == run1[2] - 1)
    check(2, "strip contract: action-local 0..num-1 -> scene first..first+num-1",
          strip is not None and strip_ok,
          f"strip={strip} scene={strip.frame_start if strip else None}.."
          f"{strip.frame_end if strip else None} action="
          f"{strip.action_frame_start if strip else None}.."
          f"{strip.action_frame_end if strip else None}")

    # 3. custom range (not in the cfg)
    cfg_anim = anims.cfg_path(base, character, "animation")
    before = open(cfg_anim, "rb").read()
    p.imp_name = "MY_CUSTOM"
    p.imp_first = 3
    p.imp_frames = 8
    p.imp_fps = 20
    ret = bpy.ops.jka_anim.anim_import(custom=True)
    cact = bpy.data.actions.get("MY_CUSTOM")
    cprops = nla.action_props(cact)
    cmarker = next((m for m in scene.timeline_markers
                    if m.name == "MY_CUSTOM"), None)
    nkeys = 0
    if cact is not None:
        for fc in _action_fcurves(cact):
            if fc.data_path == 'pose.bones["pelvis"].location':
                nkeys = len(fc.keyframe_points)
    after = open(cfg_anim, "rb").read()
    check(3, "custom range import (cfg untouched)",
          "FINISHED" in ret and cact is not None and cprops == (False, 20)
          and nkeys == 8 and cmarker is not None and cmarker.frame == 3
          and before == after,
          f"ret={ret} act={cact.name if cact else None} "
          f"props={cprops} nkeys={nkeys} "
          f"marker={cmarker.frame if cmarker else None} "
          f"cfg_changed={before != after}")

    # 4. IK rig target — T1.4: the import operator REFUSES an IK control
    #    rig. Expect CANCELLED, no new action, no strip on the rig, and
    #    the pre-existing BOTH_RUN1 action (check 1) left untouched.
    p.target_arm = ik.name
    p.imp_segment = str(run1_i)
    try:
        ret = bpy.ops.jka_anim.anim_import()
        refusal = None
    except RuntimeError as e:
        # Refusal via the operator's report({'ERROR'}) + {'CANCELLED'}
        # surfaces through bpy.ops as RuntimeError with the report text.
        ret = {"CANCELLED"}
        refusal = str(e)
    iact = bpy.data.actions.get("BOTH_RUN1")
    ik_strip = _strip_on(ik, iact) if iact else 0
    check(4, "IK rig target: refused (CANCELLED), no strip, pre-existing "
             "action survives",
          "CANCELLED" in ret and iact is not None and ik_strip == 0
          and refusal is not None and "IK control rig" in refusal,
          f"ret={ret} refusal={refusal!r} ik_strip={ik_strip}")

    # 5. saber preset + jump honor the Rig target
    p.target_arm = m2.name
    items = jka_panel._saber_preset_items(bpy.context, None)
    guard_i = next(i for i, (_id, label, _d) in enumerate(items)
                   if label.startswith("guard"))
    p.saber_preset = str(guard_i)
    ret = bpy.ops.jka_anim.saber_preset_apply()
    gact = bpy.data.actions.get("BOTH_STAND1")
    g_on_m2 = _strip_on(m2, gact) if gact else 0
    p.target_arm = ik.name
    walk = next((s for s in segs
                 if s[0] not in {a.name for a in bpy.data.actions}), None)
    p.seg_selected = next(i for i, s in enumerate(segs) if s == walk)
    p.seg_jump_create = True
    ret = bpy.ops.jka_anim.segment_jump()
    wact = bpy.data.actions.get(walk[0])
    w_on_ik = _strip_on(ik, wact) if wact else 0
    check(5, "saber + jump honor the Rig target",
          "FINISHED" in ret and g_on_m2 == 1 and wact is not None
          and w_on_ik == 1,
          f"ret={ret} guard_on_skeleton={g_on_m2} "
          f"walk={walk[0] if walk else None} walk_on_ik={w_on_ik}")

    # 6. markers from segments (offsets + clear)
    ret = bpy.ops.jka_anim.markers_clear()
    p.marker_offset = 0
    ret = bpy.ops.jka_anim.markers_from_segments()
    mk = {m.name: m.frame for m in scene.timeline_markers}
    first_ok = all(mk.get(s[0]) == s[1] for s in segs)
    p.marker_offset = 1
    ret = bpy.ops.jka_anim.markers_from_segments()
    mk = {m.name: m.frame for m in scene.timeline_markers}
    off_ok = all(mk.get(s[0]) == s[1] + 1 for s in segs) and len(mk) == len(segs)
    ret = bpy.ops.jka_anim.markers_clear()
    mk = {m.name: m.frame for m in scene.timeline_markers}
    check(6, "markers from segments / offset / clear",
          "FINISHED" in ret and len(mk) == 0 and first_ok and off_ok,
          f"first_ok={first_ok} off_ok={off_ok} after_clear={len(mk)}")

    # 7. re-import replaces (no .001) — T1.4: the re-import targets the
    #    export skeleton (AUTO resolves to the working skeleton; the
    #    IK rig refusal is check 4's job)
    p.target_arm = "AUTO"
    p.imp_segment = str(run1_i)
    ret = bpy.ops.jka_anim.anim_import()
    n_names = len([a for a in bpy.data.actions if a.name.startswith("BOTH_RUN1")])
    ract = bpy.data.actions.get("BOTH_RUN1")
    r_strip = _strip_on(m2, ract) if ract else 0
    n_markers = len([m for m in scene.timeline_markers if m.name == "BOTH_RUN1"])
    check(7, "re-import replaces the action (no .001, one strip, one "
             "marker)",
          "FINISHED" in ret and n_names == 1 and r_strip == 1
          and n_markers == 1,
          f"ret={ret} n_actions={n_names} strip={r_strip} "
          f"markers={n_markers}")

    if failures:
        print(f"B5 CHECK FAILED: {len(failures)} check(s): {failures}")
        raise SystemExit(1)
    print(f"B5 CHECK PASSED ({check_count}/{check_count})")


if __name__ == "__main__":
    main()
