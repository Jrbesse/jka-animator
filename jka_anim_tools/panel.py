# SPDX-License-Identifier: MIT
"""N-panel UI + the scene properties the operators read.

Properties live on bpy.types.Scene so they persist while the file is open
and survive operator invocations; the headless scripts use the same
values via the CLI. Top-level fields are also mirrored to a user-config
JSON across Blender restarts (persist.py, review item #10).

ONE base path (review item #4): ``basepath`` (the mod folder containing
``models/players/``) + ``character`` are the only location fields; the
reference GLA, the export output and the in-GLA path are DERIVED from
them (paths.py) and every field that used to ask for a folder again is
gone.

Labels (review item #3): every property row carries an explicit text
label — nothing relies on hover tooltips.

Icons (review item #5): icons validate per-Blender-version enum lists;
``_op`` drops the icon instead of crashing the panel draw when a value
is missing on the user's Blender (the 5.1 crash was icon='BONE').

Sections
--------
Base:  Base Path + Character (the only location fields)
B1:    Rig / Export GLA
B2:    Segments (animation.cfg) / Animation (import into the skeleton_root:
       named segment or custom range — the 'Rig target' dropdown also drives
       Jump and Saber) / Events (animevents.cfg)
B3:    Check (animkit-check) / Fingers (presets) / Labels (timeline
       markers) / Saber (saberanims.cfg — JA-Enhanced event mapping,
       optional, demoted per Sheng retest #9) / Results
Deps:  jediacademy Add-on Dir + animkit override (rarely needed)
"""
import os

import bpy

from . import animkit_bridge, anims, common, persist

# File-browser subtypes: bpy.props.FileType was removed in Blender 5.3 —
# the raw subtype identifiers survive (in 4.x FileType.ANY/.DIRECTORY are
# exactly these strings), so they work on both.
try:
    _FT = bpy.props.FileType
    FILE_ANY = _FT.ANY        # 'FILE_PATH' on 4.x
    FILE_DIR = _FT.DIRECTORY  # 'DIR_PATH' on 4.x
except AttributeError:
    FILE_ANY = "FILE_PATH"    # Blender 5.3+
    FILE_DIR = "DIR_PATH"

# How many segment rows to draw at most (stock _humanoid has 1668 —
# drawing them all is what made the panel sluggish, review item #6).
SEG_ROW_CAP = 50

# The editable event types (NPC_stats.cpp switch cases) and the per-type
# data-field help the panel shows under the Data field.
EVT_TYPES = tuple(
    (t, t.replace("AEV_", ""), anims.data_help(t))
    for t in anims.EDITABLE_ETYPES
)


# The only kwargs UILayout.operator accepts on every supported Blender —
# everything else is an OPERATOR PROPERTY and must be set on the returned
# op object (5.3 rejects property kwargs outright; older versions happened
# to forward them, so this split is the portable form).
_UI_KWARG_NAMES = ("text_ctxt", "translate", "emboss", "depress",
                   "icon_value", "search_weight")


def _addon_version():
    """The installed add-on's version string (panel header).

    "Which build am I actually running" must be visible: a user can
    have several Blenders with different installed versions, and a
    "settings not loading" report is meaningless without it (Sheng
    item 3 — his 5.1 install lagged behind)."""
    import sys
    mod = sys.modules.get("jka_anim_tools")
    v = getattr(mod, "bl_info", {}).get("version", ())
    return ".".join(str(x) for x in v) or "?"


def _op(layout, op_idname, icon=None, text=None, **kw):
    """``layout.operator`` that is safe across Blender 4.x/5.x.

    Two crash classes this kills (review item #5):

    * an icon enum value missing on the RUNNING Blender raises TypeError
      at draw time (the 5.1 ``icon='BONE'`` crash) — a bad icon is
      dropped and the button stays functional;
    * operator PROPERTIES (``preset='GRASP'`` etc.) passed as kwargs:
      5.3 raises ``invalid keyword argument(s)``. Properties are set on
      the returned op object instead, which every version accepts.
    """
    props = {k: v for k, v in kw.items() if k not in _UI_KWARG_NAMES}
    uikw = {k: v for k, v in kw.items() if k in _UI_KWARG_NAMES}

    def _finish(op):
        for k, v in props.items():
            setattr(op, k, v)
        return op

    if icon is not None:
        try:
            return _finish(layout.operator(op_idname, text=text,
                                           icon=icon, **uikw))
        except TypeError:
            pass  # icon missing on this Blender — retry without it
    return _finish(layout.operator(op_idname, text=text, **uikw))


def _evt_segment_items(prop, context):
    """The Events dropdown: the loaded Segments (id = collection index).

    Callback arg order is version-dependent (4.x: (context, prop),
    5.3+: (prop, context)) — resolve whichever arg is the real context.
    The empty-state sentinel carries a REAL id ('-1'): RNA silently drops
    empty enum ids (the dynamic-enum discipline — same reason
    _target_arm_items uses 'AUTO'), so an '' placeholder would never show.
    """
    if hasattr(prop, "scene"):
        context = prop
    p = context.scene.jka_anim
    items = [(str(i), s.name, "") for i, s in enumerate(p.segments)]
    return items or [("-1", "(load segments first)", "")]


def _saber_preset_items(prop, context):
    """The Saber preset dropdown: guard + one attack per saber style
    (re-read from the cfg on each redraw; never raises into the UI)."""
    if hasattr(prop, "scene"):
        context = prop
    p = context.scene.jka_anim
    if not p.basepath:
        return [("", "(set the base path first)", "")]
    try:
        ak = animkit_bridge.get_animkit(p.animkit_dir)
        presets = anims.saber_presets(ak, p.basepath, p.saber_cfg)
        return [(str(i), pr.label, "") for i, pr in enumerate(presets)]
    except Exception:
        return [("", "(animkit unavailable)", "")]


def _target_arm_items(prop, context):
    """The 'Rig target' dropdown: the auto default (id '') + every
    armature in the scene, with a friendly label for the JKA working
    skeleton. The stored id is the object NAME ('' = auto: the working
    skeleton); a stale value (renamed/deleted armature) is healed in draw()."""
    if hasattr(prop, "scene"):
        context = prop
    # NOTE: RNA drops EMPTY enum ids — the sentinels carry real ids.
    items = [("AUTO", "(auto: working skeleton)", "")]
    for o in context.scene.objects:
        if o.type != "ARMATURE":
            continue
        label = "Working skeleton" if o.name == common.MIRROR else o.name
        items.append((o.name, label, ""))
    return items


def _imp_match_count(p):
    """How many loaded segments match the import search box (0 when
    the query is empty) — the Animation box's match label. Display
    only; the pick itself happens in the operator (anims.resolve_import_search)."""
    q = p.imp_search.strip().lower()
    if not q:
        return 0
    return sum(1 for s in p.segments if q in s.name.lower())


# --- stale 'Rig target' heal (draw-safe) -----------------------------------
# Panel.draw() must NEVER write bpy data (a Scene property-group write in
# the draw context raises AttributeError and blanks the whole panel body —
# the persist.py lesson). The old code healed a stale target_arm inline in
# draw(); the heal now defers to a main-loop timer, deduped like
# persist.maybe_schedule_restore.
_TARGET_HEALING = False


def _do_heal_target():
    """Timer body (main loop — ID writes allowed): reset the 'Rig target'
    dropdown to AUTO when the stored name no longer resolves to an
    armature. Idempotent; returns None (one-shot)."""
    global _TARGET_HEALING
    _TARGET_HEALING = False
    try:
        scene = bpy.context.scene
        if scene is None:
            return None
        p = getattr(scene, "jka_anim", None)
        if p is None:
            return None
        name = p.target_arm
        if not name or name == "AUTO":
            return None
        o = scene.objects.get(name)
        if o is None or o.type != "ARMATURE":
            p.target_arm = "AUTO"
    except Exception as e:
        print(f"jka_anim_tools: rig-target heal failed: {e}")
    return None


def _schedule_target_heal():
    """Read-only draw()-safe check: schedule the heal timer ONLY when the
    stored 'Rig target' no longer resolves to an armature."""
    global _TARGET_HEALING
    if _TARGET_HEALING:
        return
    try:
        scene = bpy.context.scene
        if scene is None:
            return
        p = getattr(scene, "jka_anim", None)
        if p is None:
            return
        name = p.target_arm
        if not name or name == "AUTO":
            return
        o = scene.objects.get(name)
        if o is not None and o.type == "ARMATURE":
            return
    except Exception:
        return
    _TARGET_HEALING = True
    try:
        bpy.app.timers.register(_do_heal_target, first_interval=0.0)
    except Exception:
        _TARGET_HEALING = False
        print("jka_anim_tools: could not schedule rig-target heal")


def _matched_segments(p):
    """Indices of the segment rows matching the filter (case-insensitive
    substring; empty filter = all). The list can be 1600+ rows — this is
    the only per-redraw work, and it is a plain string scan."""
    f = p.seg_filter.strip().lower()
    if not f:
        return list(range(len(p.segments)))
    return [i for i, s in enumerate(p.segments) if f in s.name.lower()]


class JkaAnim_Segment(bpy.types.PropertyGroup):
    """One animation.cfg segment. Read-only here — the row is the cfg's
    display (Load refreshes it); Jump/Apply touch the scene, the file is
    edited via the core (anims.py) and written by the add/save ops."""
    name: bpy.props.StringProperty(name="Name")
    first_frame: bpy.props.IntProperty(name="First")
    num_frames: bpy.props.IntProperty(name="Frames")
    loop_frames: bpy.props.IntProperty(name="Loop")
    fps: bpy.props.IntProperty(name="FPS")
    has_action: bpy.props.BoolProperty(name="Has action")
    drift: bpy.props.BoolProperty(name="Drift")

    def expected_props(self):
        """(loop bool, fps int) the segment's action should carry — the
        same mapping as the core SegmentInfo (import: loopFrames != -1
        -> loop)."""
        return bool(self.loop_frames != -1), int(self.fps)


class JkaAnim_Event(bpy.types.PropertyGroup):
    """One animevents.cfg event (one block+segment pair's view)."""
    etype: bpy.props.StringProperty(name="Type")
    key_frame: bpy.props.IntProperty(name="Key frame")
    data: bpy.props.StringProperty(name="Data")
    line: bpy.props.IntProperty(name="Line")
    # position in the BLOCK's event list (what remove_event takes)
    block_index: bpy.props.IntProperty(name="Block index")


class JkaAnim_Result(bpy.types.PropertyGroup):
    """One Results line (operator output: notes, warnings, errors)."""
    text: bpy.props.StringProperty(name="Result")
    is_error: bpy.props.BoolProperty(name="Error")


class JkaAnim_PropGroup(bpy.types.PropertyGroup):
    # --- the ONE location (persisted) ---
    basepath: bpy.props.StringProperty(update=persist.on_change,
        name="Base Path", subtype=FILE_DIR,
        description="The mod folder that CONTAINS models/players — set it "
                    "once; the reference GLA, output and cfgs all derive "
                    "from it")
    character: bpy.props.StringProperty(update=persist.on_change,
        name="Character", default="_humanoid",
        description="The folder under models/players you are working on "
                    "(a real character or _humanoid)")
    # --- import (the .gla the segment import reads) ---
    ref_gla: bpy.props.StringProperty(update=persist.on_change,
        name="Reference GLA", subtype=FILE_ANY,
        description="The .gla to import frame ranges from. Leave "
                    "empty to use <base>/models/players/<character>/ "
                    "<character>.gla (or the stock _humanoid GLA)")
    # --- export ---
    exp_ref: bpy.props.StringProperty(update=persist.on_change,
        name="Reference GLA (in-GLA)",
        default="models/players/_humanoid/_humanoid.gla",
        description="Base-relative reference GLA — copies bone indices. "
                    "The stock _humanoid is right for character work")
    exp_custom_frames: bpy.props.BoolProperty(update=persist.on_change,
        name="Custom frame range", default=False,
        description="Off: use the scene's current frame range")
    exp_frame_start: bpy.props.IntProperty(update=persist.on_change,
        name="Frame Start", default=0, min=0)
    exp_frame_end: bpy.props.IntProperty(update=persist.on_change,
        name="Frame End", default=239, min=0)
    # --- dependencies (rarely needed; persisted) ---
    addon_dir: bpy.props.StringProperty(update=persist.on_change,
        name="Jedi Academy Add-on Dir", subtype=FILE_DIR,
        description="Only when the separately-installed jediacademy "
                    "add-on is NOT enabled in Preferences: the directory "
                    "that CONTAINS the 'jediacademy' package folder")
    animkit_dir: bpy.props.StringProperty(update=persist.on_change,
        name="AnimKit Dir (override)", subtype=FILE_DIR,
        description="Leave empty: the copy bundled with this add-on is "
                    "used. Override only to test a different animkit")
    # --- B2: cfg editor (segments / events / saber) ---
    saber_cfg: bpy.props.StringProperty(update=persist.on_change,
        name="Saber cfg (override)", subtype=FILE_ANY,
        description="Explicit saberanims.cfg path; empty = "
                    "<base>/ext_data/saberanims.cfg")
    segments: bpy.props.CollectionProperty(type=JkaAnim_Segment)
    seg_selected: bpy.props.IntProperty(name="Selected segment")
    seg_filter: bpy.props.StringProperty(
        name="Filter",
        description="Substring filter for the segment list (e.g. "
                    "BOTH_SPRINT)")
    seg_jump_create: bpy.props.BoolProperty(
        name="Create action/strip if missing", default=True,
        description="Jump: also create the segment's action + NLA strip "
                    "when missing")
    seg_new_name: bpy.props.StringProperty(name="Segment name")
    seg_new_first: bpy.props.IntProperty(name="First frame", default=0, min=0)
    seg_new_num: bpy.props.IntProperty(name="Frames", default=20, min=1)
    seg_new_loop: bpy.props.IntProperty(
        name="Loop point", default=-1, min=-1,
        description="-1 no loop, 0 loop at frame 0, N>0 loop point N "
                    "(a GLA export through Blender can only write "
                    "loop yes/no — N>0 is kept in the cfg, read-only here)")
    seg_new_fps: bpy.props.IntProperty(name="FPS", default=20, min=1)
    events: bpy.props.CollectionProperty(type=JkaAnim_Event)
    evt_selected: bpy.props.IntProperty(name="Selected event")
    evt_block: bpy.props.EnumProperty(update=persist.on_change,
        name="Block", default="LOWER",
        items=(("LOWER", "LOWER", "the LOWEREVENTS block"),
               ("UPPER", "UPPER", "the UPPEREVENTS block")))
    evt_segment: bpy.props.EnumProperty(
        name="Segment", items=_evt_segment_items,
        description="The segment whose events are listed")
    evt_new_type: bpy.props.EnumProperty(
        name="Type", default="AEV_SOUND", items=EVT_TYPES,
        description="The event type (the engine's AEV_* switch cases)")
    evt_new_key: bpy.props.IntProperty(name="Key frame", default=0, min=0)
    evt_new_data: bpy.props.StringProperty(
        name="Data",
        description="Space-separated data fields — see the help line")
    saber_preset: bpy.props.EnumProperty(
        name="Preset", items=_saber_preset_items,
        description="Guard + one attack per saber style (openAnim from "
                    "saberanims.cfg, built-in sheet fallback)")
    # --- import an animation onto a rig (scene UI state, not persisted) ---
    # NOTE: with a dynamic items callback the default is the ITEM INDEX
    # (0 = the '' sentinel = auto), not the id string.
    target_arm: bpy.props.EnumProperty(
        name="Rig target", items=_target_arm_items, default=0,
        description="The armature Jump / Saber / Import act on. Default "
                    "(auto): the working skeleton (skeleton_root)")
    imp_search: bpy.props.StringProperty(
        name="Search",
        description="A segment name or substring — e.g. 'BOTH_RUN1' or "
                    "'sprint'. An exact match wins; a unique substring "
                    "is picked; multiple matches are refused (the "
                    "candidates are listed); nothing matches -> error")
    imp_name: bpy.props.StringProperty(name="Name")
    imp_first: bpy.props.IntProperty(name="First", default=0, min=0)
    imp_frames: bpy.props.IntProperty(name="Frames", default=20, min=1)
    imp_fps: bpy.props.IntProperty(name="FPS", default=20, min=1)
    marker_offset: bpy.props.IntProperty(
        name="Marker offset", default=0,
        description="Frames added to each marker's first frame. The GLA "
                    "workflow is 0-based like the engine, so this "
                    "defaults to 0 (use 1 for 1-based manual work)")
    # --- B3: weapon hot-swap (one active weapon per scene) ---
    weapon_path: bpy.props.StringProperty(update=persist.on_change,
        name="Weapon .glm", subtype=FILE_ANY, maxlen=1024,
        description="A weapon .glm file (models/weapons2 — the third-person "
                    "*_w.glm world model) to import as the active weapon")
    active_weapon: bpy.props.StringProperty(
        name="Active weapon", default="",
        description="The .glm path of the currently active weapon (set by "
                    "the swap operator; read-only for display)")
    active_weapon_objs: bpy.props.StringProperty(
        name="Active weapon objects", default="",
        description="Comma-separated object names of the active weapon "
                    "(internal bookkeeping for restore/hide)")
    results: bpy.props.CollectionProperty(type=JkaAnim_Result)


class JKA_PT_Main(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'JKA'
    bl_label = "JKA Anim Tools"

    def draw(self, context):
        p = context.scene.jka_anim
        # first-draw settings restore (persist.py safety net). Must NOT write
        # here: a panel draw runs in a UI context where writing Scene ID data
        # raises AttributeError and would blank the whole panel body.
        # maybe_schedule_restore is read-only; it defers the actual restore
        # to a main-loop timer (where such writes are allowed).
        persist.maybe_schedule_restore(context.scene)
        layout = self.layout

        # version + settings state at the top: "settings not loading"
        # reports need the installed version in ONE Blender and the
        # settings file location in front of us (Sheng item 3, 5.1)
        _restored = "loaded" if context.scene.get(persist._MARKER) else "NOT loaded"
        layout.label(text=f"v{_addon_version()} · settings {_restored}",
                     icon='PREFERENCES')
        layout.label(text=persist.settings_path())

        box = layout.box()
        box.label(text="Base (set once — everything derives from it)",
                  icon='FILE_FOLDER')
        box.prop(p, "basepath", text="Base Path")
        box.prop(p, "character", text="Character")

        box = layout.box()
        box.label(text="Import GLA")
        box.prop(p, "ref_gla", text="Reference GLA")
        box.label(text="the .gla the segment import reads (e.g. the "
                      "character's .gla) — derived from Base Path + "
                      "Character when left empty", icon='INFO')

        box = layout.box()
        box.label(text="Rig")
        _op(box, "jka_anim.prep_rig", icon='MODIFIER',
            text="Prep rig for export")
        box.label(text="strips IK constraints + the saved pose (in "
                    "memory); do this first — a freshly opened rig "
                    "displays collapsed until you do", icon='INFO')

        box = layout.box()
        box.label(text="Export GLA")
        if p.basepath and p.character:
            box.label(text=f"output: {p.basepath}/models/players/"
                          f"{p.character}/{p.character}.gla",
                     icon='FILE_TEXT')
        else:
            box.label(text="output derives from Base Path + Character",
                     icon='FILE_TEXT')
        box.prop(p, "exp_ref", text="Ref GLA (in-GLA path)")
        box.prop(p, "exp_custom_frames", text="Custom frame range")
        if p.exp_custom_frames:
            row = box.row(align=True)
            row.prop(p, "exp_frame_start", text="Start")
            row.prop(p, "exp_frame_end", text="End")
        _op(box, "jka_anim.export_gla", icon='EXPORT', text="Export GLA")

        # --- B3: weapon hot-swap (one active weapon per scene) ---
        box = layout.box()
        box.label(text="Weapon (one active per scene)")
        box.prop(p, "weapon_path", text="Weapon .glm")
        _op(box, "jka_anim.weapon_swap", icon='NONE',
            text="Swap weapon")
        if p.active_weapon:
            box.label(text=f"active: {os.path.basename(p.active_weapon)}",
                      icon='CHECKMARK')
        else:
            box.label(text="no active weapon — the reference models stay "
                          "as-is until you swap in a .glm", icon='INFO')
        box.label(text="hidden old weapon stays restorable; the import "
                    "attaches LOD 0 to rhang_tag_bone on the rig that "
                    "poses the character (the working rig, not the "
                    "export mirror)", icon='INFO')

        # --- B2: the cfg editor ---
        box = layout.box()
        box.label(text="Segments (animation.cfg)")
        _op(box, "jka_anim.segments_load", icon='FILE_REFRESH',
            text="Load segments")
        if p.segments:
            box.prop(p, "seg_filter", text="Filter")
            box.label(text="click a row to select it — the X beside a row "
                           "removes that segment from the cfg (saved "
                           "immediately)", icon='INFO')
        for i in _matched_segments(p)[:SEG_ROW_CAP]:
            s = p.segments[i]
            icon = ("MODIFIER_OFF" if s.drift
                    else "ACTION" if s.has_action else "NONE")
            prefix = "» " if i == p.seg_selected else ""
            row = box.row(align=True)
            _op(row, "jka_anim.segment_select", index=i,
                text=f"{prefix}{s.name}  {s.first_frame}..{s.first_frame + s.num_frames - 1} ({s.num_frames}f)",
                icon=icon)
            _op(row, "jka_anim.segment_remove", index=i, icon='X', text="")
        matched = len(_matched_segments(p))
        if p.segments and matched > SEG_ROW_CAP:
            box.label(text=f"… {matched - SEG_ROW_CAP} more match the "
                          "filter", icon='NONE')
        if p.segments:
            sel = p.segments[min(max(p.seg_selected, 0),
                                 len(p.segments) - 1)]
            row = box.row(align=True)
            row.label(text=f"{sel.name}  {sel.first_frame}..{sel.first_frame + sel.num_frames - 1} "
                           f"({sel.num_frames} frames)   loop {sel.loop_frames}   fps {sel.fps}")
            _op(row, "jka_anim.segment_jump", icon='BACK',
                text="Jump to segment")
            box.prop(p, "seg_jump_create", text="Create action/strip if missing")
            _op(box, "jka_anim.segment_apply", icon='CHECKMARK',
                text="Apply to action")
            if sel.drift:
                box.label(text="* action differs from the cfg", icon='ERROR')
            box.label(text="Add segment:")
            row = box.row(align=True)
            row.prop(p, "seg_new_name", text="Name")
            _op(row, "jka_anim.segment_add", icon='ADD', text="Add")
            row = box.row(align=True)
            row.prop(p, "seg_new_first", text="First frame")
            row.prop(p, "seg_new_num", text="Frames")
            row = box.row(align=True)
            row.prop(p, "seg_new_loop", text="Loop point")
            row.prop(p, "seg_new_fps", text="FPS")

        box = layout.box()
        box.label(text="Animation (import into a rig)")
        # stale 'Rig target' heals in the main loop — draw() may not write
        # ID data (see _schedule_target_heal)
        _schedule_target_heal()
        box.prop(p, "target_arm", text="Rig target")
        _op(box, "jka_anim.mirror_preview", icon='EYE_OVERLAY',
            text="Preview on export skeleton")
        if p.segments:
            row = box.row(align=True)
            row.prop(p, "imp_search", text="Search")
            q = p.imp_search.strip()
            n = _imp_match_count(p)
            if not q:
                box.label(text="type a segment name or substring",
                          icon='INFO')
            elif n == 0:
                box.label(text="no match", icon='ERROR')
            elif n == 1:
                box.label(text="1 match — import", icon='CHECKMARK')
            else:
                box.label(text=f"{n} matches — refine the search",
                          icon='INFO')
        else:
            box.label(text="no segments loaded — press Load (Segments)",
                      icon='INFO')
        _op(box, "jka_anim.anim_import", icon='IMPORT',
            text="Import")
        box.label(text="Or a custom range (not in the cfg):")
        row = box.row(align=True)
        row.prop(p, "imp_name", text="Name")
        row.prop(p, "imp_first", text="First")
        row.prop(p, "imp_frames", text="Frames")
        row.prop(p, "imp_fps", text="FPS")
        _op(box, "jka_anim.anim_import", icon='IMPORT',
            text="Import custom range into rig", custom=True)
        box.label(text="the action is named after the segment (or the "
                       "typed name), keyed frame-for-frame, with a "
                       "timeline marker + NLA strip; a re-import "
                       "replaces it", icon='INFO')

        box = layout.box()
        box.label(text="Labels (timeline markers)")
        box.label(text="markers come from the LOADED SEGMENTS (the "
                       "animation.cfg shown after Load) — if they don't "
                       "match the animation, the cfg and the GLA have "
                       "diverged (edited cfg not re-exported, or the "
                       "frames came from a different GLA)", icon='INFO')
        _op(box, "jka_anim.markers_from_segments", icon='MARKER_ON',
            text="Markers from segments")
        _op(box, "jka_anim.markers_clear", icon='X', text="Clear markers")
        row = box.row(align=True)
        row.prop(p, "marker_offset", text="Offset")
        row.label(text="frames (0-based by default, like the engine)")

        box = layout.box()
        box.label(text="Events (animevents.cfg)")
        box.prop(p, "evt_block", text="Block")
        box.prop(p, "evt_segment", text="Segment")
        _op(box, "jka_anim.events_load", icon='FILE_REFRESH',
            text="Load events")
        if p.events:
            box.label(text="click a row to select it", icon='INFO')
        for i, e in enumerate(p.events):
            prefix = "» " if i == p.evt_selected else ""
            _op(box, "jka_anim.event_select", index=i,
                text=f"{prefix}#{e.key_frame} "
                     f"{e.etype.replace('AEV_', '')} {e.data}")
        if p.events:
            _op(box, "jka_anim.event_remove", icon='X', text="Remove event")
        box.label(text="Add event:")
        row = box.row(align=True)
        row.prop(p, "evt_new_type", text="Type")
        row.prop(p, "evt_new_key", text="Key frame")
        box.prop(p, "evt_new_data", text="Data")
        box.label(text=anims.data_help(p.evt_new_type))
        _op(box, "jka_anim.event_add", icon='ADD', text="Add event")
        _op(box, "jka_anim.events_save", icon='FILE_TICK', text="Save events")

        box = layout.box()
        box.label(text="Check (Base Path + Character)")
        _op(box, "jka_anim.check_run", icon='CHECKMARK', text="Run check")

        box = layout.box()
        box.label(text="Fingers (12 bones: d1/d2/d4 x j1/j2 per hand)")
        row = box.row(align=True)
        _op(row, "jka_anim.finger_preset", icon='BONE_DATA', text="Grasp",
            preset='GRASP')
        _op(row, "jka_anim.finger_preset", icon='BONE_DATA', text="Fist",
            preset='FIST')
        _op(row, "jka_anim.finger_preset", icon='BONE_DATA', text="Open",
            preset='OPEN')

        box = layout.box()
        box.label(text="Saber (saberanims.cfg — JA-Enhanced event "
                       "mapping, optional)")
        box.prop(p, "saber_cfg", text="Saber cfg (override)")
        _op(box, "jka_anim.saber_validate", icon='CHECKMARK',
            text="Validate saber cfg")
        box.prop(p, "saber_preset", text="Preset")
        _op(box, "jka_anim.saber_preset_apply", icon='PLAY',
            text="Apply saber preset")

        box = layout.box()
        box.label(text="Results")
        for r in p.results:
            box.label(text=r.text, icon="ERROR" if r.is_error else "NONE")

        box = layout.box()
        box.label(text="Dependencies (leave empty when installed in "
                      "Preferences)")
        box.prop(p, "addon_dir", text="Jedi Academy Add-on Dir")
        box.prop(p, "animkit_dir", text="AnimKit Dir (override)")


CLASSES = (
    JkaAnim_Segment,
    JkaAnim_Event,
    JkaAnim_Result,
    JkaAnim_PropGroup,
    JKA_PT_Main,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.jka_anim = bpy.props.PointerProperty(
        type=JkaAnim_PropGroup)
    persist.register()


def unregister():
    persist.unregister()
    del bpy.types.Scene.jka_anim
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
