"""b2_cfg_check.py — B2 headless functional driver (the v18 handoff's
gate, step 2).

Exercises the NEW bpy layer — registers the addon and drives the cfgops
operators via bpy.ops exactly like the N-panel would — on a real mod
tree. Runs in `--background` Blender 5.3.

  blender --background RIG.blend --python blender/b2_cfg_check.py -- \
      --base /path/to/mod-folder --character kyle \
      [--animkit-dir DIR] [--addon-dir DIR] [--in-place]

--base must stage models/players/<character>/{animation,animevents}.cfg
and ext_data/saberanims.cfg. The default fixture is the STOCK humanoid
package (owner direction 2026-12-05: test with Kyle / stock humanoids,
never the custom assassin_droid — a 36-bone droid skeleton with
non-canonical bone names is not indicative of normal models):
models/players/kyle/ = the stock Kyle model.glm + model_default.skin +
the stock _humanoid animation.cfg / animevents.cfg copied in (how real
character dirs are built), plus models/players/_humanoid/ (cfgs +
_humanoid.gla) and ext_data/saberanims.cfg. By default the check runs
on a SCRATCH copy
so the given base is never modified (--in-place edits it). RIG.blend
supplies the armature (an armature must exist; 'skeleton_root' is
preferred).

Checks (each via bpy.ops; exit 0 + 'B2 CHECK PASSED' when all hold):
  1. segments_load    1663 segments (the stock _humanoid dev tree);
                      BOTH_RUN1 12258+26 loop 0 fps 40; BOTH_STAND1
                      14578+2 loop 0
  2. events_load      LOWER/BOTH_RUN1 has exactly TWO AEV_FOOTSTEP events
                      (keys 8 and 20 — right foot then left; not a dup)
  3. saber_validate   the built-in 7 styles present, 0 error lines
  4. preset guard     BOTH_STAND1 already in the cfg -> no cfg change,
                      action with cfg loop/fps + NLA strip created
  5. segment_add      a NEW segment name: cfg gains the line (saved),
                      the row lands selected. (Every saber preset's
                      target segment already exists in the stock cfg, so
                      the preset NEW-segment branch shares code with this
                      manual add — add_segment + save_segment_doc.)
  6. round-trip       the untouched animevents.cfg re-emits BYTE-IDENTICAL
                      MODULO COMMENTS — the documented cfgwrite contract
                      (the stock file carries 12 // comment lines; CRLF,
                      tabs and column alignment survive exactly)
  7. seeded error     AEV_FIRE @ 9999 on the 26-frame BOTH_RUN1:
                      events_save CANCELLED, file byte-identical, error
                      line in the Results collection
  8. segment_remove   issue #31's mirror of check 5: a MIDDLE stock row
                      (the index-keyed Events target shifts down but keeps
                      pointing at the same segment), then the segment
                      check 5 added — the LAST data line, the _decor
                      boundary the cfgwrite fix (jka-animkit 4387b3c)
                      covers. After both, the cfg is back to the
                      comment-stripped pristine original minus the removed
                      stock row, BYTE-IDENTICAL.
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def _arg(args, name, default):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return default


def main():
    import bpy
    import jka_anim_tools
    from jka_anim_tools import anims, animkit_bridge, nla
    import jka_anim_tools.panel as jka_panel

    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    base = _arg(args, "--base", "")
    character = _arg(args, "--character", "kyle")
    animkit_dir = _arg(args, "--animkit-dir", os.environ.get("JKA_ANIMKIT_DIR", ""))
    addon_dir = _arg(args, "--addon-dir", "")
    in_place = "--in-place" in args
    if not base:
        raise SystemExit("b2_cfg_check: pass --base <mod folder>")

    # scratch copy unless told to work in place
    work_root = ""
    if not in_place:
        work_root = tempfile.mkdtemp(prefix="jka_b2_check_")
        char_dst = os.path.join(work_root, "models", "players", character)
        shutil.copytree(os.path.join(base, "models", "players", character),
                        char_dst)
        ext_src = os.path.join(base, "ext_data")
        if os.path.isdir(ext_src):
            shutil.copytree(ext_src, os.path.join(work_root, "ext_data"))
        base = work_root

    jka_anim_tools.register()
    p = bpy.context.scene.jka_anim
    p.basepath = base
    p.character = character
    p.animkit_dir = animkit_dir
    p.addon_dir = addon_dir

    cfg_anim = anims.cfg_path(base, character, "animation")
    cfg_evt = anims.cfg_path(base, character, "animevents")
    # pristine animation.cfg text — check 8's byte-identity round-trip
    # reference (captured before any op saves into the cfg)
    raw_anim_pristine = open(cfg_anim, "r", newline="").read()
    failures = []

    def check(num, what, cond, detail=""):
        status = "ok " if cond else "FAIL"
        print(f"  [{status}] {num}. {what}" + (f" — {detail}" if detail and not cond else ""),
              flush=True)
        if not cond:
            failures.append(what)

    # 1. segments
    ret = bpy.ops.jka_anim.segments_load()
    segs = [(s.name, s.first_frame, s.num_frames, s.loop_frames, s.fps)
            for s in p.segments]
    run1 = next((s for s in segs if s[0] == "BOTH_RUN1"), None)
    stand1 = next((s for s in segs if s[0] == "BOTH_STAND1"), None)
    check(1, "segments_load", "FINISHED" in ret and len(segs) == 1663
          and run1 == ("BOTH_RUN1", 12258, 26, 0, 40)
          and stand1 is not None and stand1[3] == 0,
          f"ret={ret} n={len(segs)} run1={run1} stand1={stand1}")
    before_names = [s[0] for s in segs]

    # 2. events (BOTH_RUN1 keeps its two stock footstep events)
    run1_i = next(i for i, s in enumerate(segs) if s[0] == "BOTH_RUN1")
    p.evt_segment = str(run1_i)
    p.evt_block = "LOWER"
    ret = bpy.ops.jka_anim.events_load()
    keys = sorted(e.key_frame for e in p.events)
    check(2, "events_load LOWER/BOTH_RUN1", "FINISHED" in ret and keys == [8, 20],
          f"ret={ret} keys={keys}")

    # 3. saber validate
    ret = bpy.ops.jka_anim.saber_validate()
    err_lines = [r.text for r in p.results if r.is_error]
    style_lines = [r.text for r in p.results if r.text.startswith("style ")]
    names = [l.split()[1].rstrip(":") for l in style_lines]
    built_in = {"fast", "medium", "strong", "desann", "tavion", "dual", "staff"}
    check(3, "saber_validate", "FINISHED" in ret and not err_lines
          and built_in.issubset(set(names)),
          f"ret={ret} errors={err_lines} styles={names}")

    items = jka_panel._saber_preset_items(bpy.context, None)

    # 4. preset guard (BOTH_STAND1 exists in the cfg -> unchanged)
    guard_i = next(i for i, (_id, label, _d) in enumerate(items)
                   if label.startswith("guard"))
    p.saber_preset = str(guard_i)
    ret = bpy.ops.jka_anim.saber_preset_apply()
    now_names = [s.name for s in p.segments]
    act = bpy.data.actions.get("BOTH_STAND1")
    props = nla.action_props(act)
    arm = nla.find_armature(bpy.context)
    check(4, "preset guard (existing segment)",
          "FINISHED" in ret and now_names == before_names
          and act is not None and props == (True, 20)
          and nla.strip_for_action(arm, act) is not None,
          f"ret={ret} names_changed={now_names != before_names} "
          f"act={act.name if act else None} props={props}")

    # 5. segment_add: a NEW segment name, saved to the cfg. Every saber
    #    preset's target segment already exists in the stock cfg (all 8
    #    in_cfg), so the preset NEW-segment branch is unreachable on this
    #    fixture — the manual add exercises the same add_segment +
    #    save_segment_doc code, and check 4 covers the preset path.
    new_name = "BOTH_KYLE_GATETEST"
    rows_before = len(p.segments)
    p.seg_new_name = new_name
    p.seg_new_first = 20000
    p.seg_new_num = 20
    p.seg_new_loop = -1
    p.seg_new_fps = 20
    ret = bpy.ops.jka_anim.segment_add()
    text = open(cfg_anim, "r", newline="").read()
    row = (p.segments[p.seg_selected]
           if 0 <= p.seg_selected < len(p.segments) else None)
    check(5, "segment_add (new segment, saved)",
          "FINISHED" in ret and len(p.segments) == rows_before + 1
          and row is not None and row.name == new_name
          and new_name in text,
          f"ret={ret} rows={len(p.segments)} row={row.name if row else None} "
          f"in_cfg={new_name in text}")

    # 6. round-trip of the untouched animevents.cfg — BYTE-IDENTICAL MODULO
    #    COMMENTS (the documented cfgwrite contract): comment-only lines are
    #    dropped, every other line (CRLF, tabs, alignment) survives exactly.
    #    The stock file carries 12 // comment lines; the old droid fixture
    #    had none, so this clause was never exercised before.
    ak = animkit_bridge.get_animkit(animkit_dir)
    raw = open(cfg_evt, "r", newline="").read()
    out = ak.cfgwrite.AnimEventsDoc(raw).text()
    eol = "\r\n" if "\r\n" in raw else "\n"
    expect = eol.join(l for l in raw.split(eol)
                      if not l.lstrip().startswith("//"))
    check(6, "animevents round-trip (modulo comments)", out == expect,
          f"len raw/out/expect={len(raw)}/{len(out)}/{len(expect)}")

    # 7. seeded error: keyFrame 9999 on the 26-frame BOTH_RUN1
    seg_i = next(i for i, s in enumerate(p.segments) if s.name == "BOTH_RUN1")
    p.evt_segment = str(seg_i)
    p.evt_block = "LOWER"
    ret = bpy.ops.jka_anim.events_load()
    p.evt_new_type = "AEV_FIRE"
    p.evt_new_key = 9999
    p.evt_new_data = "0 100"
    ret_add = bpy.ops.jka_anim.event_add()
    before = open(cfg_evt, "rb").read()
    # a CANCELLED op with an error report makes bpy.ops raise RuntimeError
    try:
        ret_save = bpy.ops.jka_anim.events_save()
    except RuntimeError as e:
        ret_save = {"CANCELLED"}
        save_msg = str(e)
    else:
        save_msg = ""
    after = open(cfg_evt, "rb").read()
    errs = [r.text for r in p.results if r.is_error]
    check(7, "seeded error blocks the write",
          "FINISHED" in ret_add and "CANCELLED" in ret_save
          and before == after and any("9999" in e for e in errs),
          f"add={ret_add} save={ret_save} save_msg={save_msg} "
          f"file_changed={before != after} errs={errs}")

    # 8. segment_remove (issue #31): the mirror of check 5. Two removals:
    #    a MIDDLE stock row with the Events target AFTER it (the
    #    index-keyed target must keep pointing at the same segment as the
    #    rows shift down), then the segment check 5 added — the LAST data
    #    line, the _decor boundary the cfgwrite fix (jka-animkit 4387b3c)
    #    covers. After both, the cfg must equal the comment-stripped
    #    pristine original minus the removed stock row, byte-identical,
    #    and the target (on the removed row) must have clamped to the row
    #    that slid into its slot.
    eol_a = "\r\n" if "\r\n" in raw_anim_pristine else "\n"
    stripped_a = [l for l in raw_anim_pristine.split(eol_a)
                  if not l.lstrip().startswith("//")]

    def evt_name():
        """The segment the Events target currently points at (None when
        the stored id is empty or stale — a lost target is a FAIL detail,
        never a driver crash)."""
        try:
            i = int(p.evt_segment)
        except ValueError:
            return None
        return p.segments[i].name if 0 <= i < len(p.segments) else None

    a10_i = next(i for i, s in enumerate(p.segments)
                 if s.name == "BOTH_ATTACK10")
    stand1_i = next(i for i, s in enumerate(p.segments)
                    if s.name == "BOTH_STAND1")
    p.evt_segment = str(stand1_i)
    ret = bpy.ops.jka_anim.segment_remove(index=a10_i)
    shift_ok = evt_name() == "BOTH_STAND1"
    gate_i = next(i for i, s in enumerate(p.segments)
                  if s.name == "BOTH_KYLE_GATETEST")
    p.evt_segment = str(gate_i)
    ret2 = bpy.ops.jka_anim.segment_remove(index=gate_i)
    text = open(cfg_anim, "r", newline="").read()
    names = [s.name for s in p.segments]
    expect = eol_a.join(l for l in stripped_a
                        if l.split("\t")[0].strip() != "BOTH_ATTACK10")
    # the gate test was the LAST row, so a target on it must clamp to the
    # row that slid into its slot — the new last row (the stock tail)
    clamp_ok = evt_name() == p.segments[-1].name
    check(8, "segment_remove (row + cfg + Events-target bookkeeping)",
          "FINISHED" in ret and "FINISHED" in ret2
          and len(p.segments) == 1662
          and "BOTH_ATTACK10" not in names
          and "BOTH_KYLE_GATETEST" not in names
          and shift_ok and clamp_ok and text == expect,
          f"ret={ret}/{ret2} rows={len(p.segments)} shift={shift_ok} "
          f"clamp={clamp_ok}(expect {p.segments[-1].name!r}) "
          f"evt={evt_name()!r} byte_identical={text == expect}")

    if work_root:
        shutil.rmtree(work_root, ignore_errors=True)

    if failures:
        print(f"B2 CHECK FAILED: {len(failures)} check(s): {failures}")
        raise SystemExit(1)
    print("B2 CHECK PASSED (8/8)")


if __name__ == "__main__":
    main()
