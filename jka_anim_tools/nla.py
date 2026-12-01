# SPDX-License-Identifier: MIT
"""Blender-side NLA glue for B2: armature, NLA tracks, actions, strips.

One source of logic — the cfgops operators and the headless blender/
driver both call these (B1 pattern). The strip/track mechanics mirror the
installed jediacademy importer (JAG2GLA.py): action named exactly like
the cfg segment, a g2_sequence_prop (loop bool + fps) on the Action
(registered by the jediacademy addon), strips on "Sequences Layer N"
tracks, multi-user action slots on Blender 4.4+.
"""
import bpy

from .common import JkaError, MIRROR


def find_armature(context):
    """The armature NLA strips attach to:
    1. the object named 'skeleton_root' (the export name — what ships),
    2. else the active armature,
    3. else the first armature object.
    """
    objs = context.scene.objects
    mirror = objs.get(MIRROR)
    if mirror is not None and mirror.type == "ARMATURE":
        return mirror
    active = context.active_object
    if active is not None and active.type == "ARMATURE":
        return active
    for o in objs:
        if o.type == "ARMATURE":
            return o
    raise JkaError("no armature object in the scene — import a GLM first")


def target_armature(p, context):
    """The armature the JKA NLA ops (jump / saber / import) act on.

    The panel's `target_arm` names the object; empty or stale falls back
    to the working skeleton ('skeleton_root' — the export mirror, under
    its one name), then to find_armature. Defaulting to the working
    skeleton (not the active object) is deliberate: keying
    presets/imports onto the active selection is wrong in a rig whose
    active object is not the skeleton.
    """
    name = p.target_arm
    if name not in ("", "AUTO"):
        o = context.scene.objects.get(name)
        if o is not None and o.type == "ARMATURE":
            return o
    o = context.scene.objects.get(MIRROR)
    if o is not None and o.type == "ARMATURE":
        return o
    return find_armature(context)


def _action_slot(action):
    """The 'Armature' object slot for multi-user actions (Blender 4.4+).
    None on older Blenders (no slots concept, none needed)."""
    slot = None
    if hasattr(action, "slots"):
        for s in action.slots:
            if s.name_display == "Armature":
                slot = s
                break
        if slot is None:
            slot = action.slots.new("OBJECT", "Armature")
    return slot


def set_action_props(action, loop, fps):
    """Write the action's g2_sequence_prop (loop bool, fps int).

    Writing a sub-property auto-allocates the pointer, the importer's own
    idiom. Raises JkaError when the property type is not registered (the
    jediacademy addon is not loaded) or carries different fields (a
    conflicting add-on registered its own G2SequenceProps — Sheng 5.1.1
    retest).
    """
    if not hasattr(bpy.types.Action, "g2_sequence_prop"):
        raise JkaError(
            "the jediacademy addon's g2_sequence_prop Action property is "
            "not registered — enable the jediacademy addon (or set the "
            "'Add-on dir' field)")
    if not _g2_shape_ok(_g2_registered_type()):
        raise JkaError(
            "the g2_sequence_prop registered in this Blender has no "
            "loop_frame/fps fields — another add-on registered a "
            "conflicting 'G2SequenceProps' class (a second or modified "
            "Jedi Academy tools install). Disable it or install "
            "jediacademy v2.1.0")
    action.g2_sequence_prop.loop_frame = bool(loop)
    action.g2_sequence_prop.fps = int(fps)


def make_action(name, loop, fps):
    """A new action named ``name`` carrying the jediacademy g2_sequence_prop.

    Raises JkaError when the jediacademy addon (which registers the
    property) is not loaded — never writes a bare action that the
    exporter would treat as loop=False/fps=0.
    """
    action = bpy.data.actions.new(name)
    set_action_props(action, loop, fps)
    return action


def get_sequence_track(armature, index=1):
    """The 'Sequences Layer <index>' NLA track on the armature (created if
    missing)."""
    anim = armature.animation_data_create()
    anim.use_nla = True
    track = anim.nla_tracks.get(f"Sequences Layer {index}")
    if track is None:
        track = anim.nla_tracks.new()
        track.name = f"Sequences Layer {index}"
    return track


def add_strip(armature, action, start_frame, num_frames, action_start=None):
    """An NLA strip of ``action`` on the first non-overlapping
    'Sequences Layer' track (Layers 1..8, the importer's walk).

    ``action_start`` is the action-local frame the strip's first scene
    frame maps to. The imported action is keyed at action-local
    0..num-1 (the jediacademy RANGE importer's convention) — pass 0,
    not ``start_frame``, or the strip maps to unkeyed zeros (the mesh
    freezes on the last keyed frame). Defaults to ``start_frame``
    (the legacy absolute-key convention) for callers keying absolute
    frames.

    Raises JkaError when the action already has a strip anywhere on the
    armature (callers must check strip_for_action first) or when every
    layer is occupied.
    """
    if strip_for_action(armature, action) is not None:
        raise JkaError(f"{action.name!r} already has an NLA strip on "
                       f"{armature.name!r}")
    anim = armature.animation_data
    slot = _action_slot(action)
    if action_start is None:
        action_start = start_frame
    for i in range(1, 9):
        track = get_sequence_track(armature, i)
        try:
            strip = track.strips.new(action.name, start_frame, action)
        except Exception:
            continue  # overlaps an existing strip — try the next layer
        strip.action_frame_start = action_start
        strip.action_frame_end = action_start + num_frames - 1
        if hasattr(strip, "action_slot") and slot is not None:
            strip.action_slot = slot
        return track, strip
    raise JkaError(f"no free 'Sequences Layer' track for {action.name!r} "
                   f"(layers 1-8 all occupied/overlapping)")


def strip_for_action(armature, action):
    """The existing strip of ``action`` on any of the armature's NLA
    tracks, or None.

    Crash-minimized (Sheng 5.1.1 crash, item 5): in a corrupted scene
    an NLA strip's action pointer can be DANGLING — reading it is a
    native access violation in Blender's Python binding that no Python
    try/except can catch (his crash was exactly such a read). Strips
    are named after their action (both the jediacademy importer's CFG
    branch and this suite do that), so the scan looks up a candidate
    BY NAME first — no action-pointer dereference — and dereferences
    only the one candidate to confirm. A fresh import (no strip of that
    name yet) dereferences nothing at all.
    """
    anim = armature.animation_data
    if anim is None:
        return None
    for track in anim.nla_tracks:
        cand = track.strips.get(action.name)
        if cand is not None and cand.action == action:
            return cand
    return None


def scene_action(name):
    """The action named EXACTLY ``name`` (the jediacademy importer names
    actions after cfg segment names), or None."""
    return bpy.data.actions.get(name)


def purge_action(name):
    """Remove the action named ``name`` and every NLA strip that uses it
    (on any armature in the scene). Re-importing a segment replaces its
    action rather than producing ``NAME.001``. Returns the removed action
    (or None when there was none); JkaError when something still uses the
    action and it cannot be removed safely."""
    old = scene_action(name)
    if old is None:
        return None
    for o in bpy.data.objects:
        if o.type != "ARMATURE" or o.animation_data is None:
            continue
        ad = o.animation_data
        for track in list(ad.nla_tracks):
            for s in list(track.strips):
                if s.action is old:
                    track.strips.remove(s)
        if ad.action is old:
            # 5.x rejects action_slot = None once the action is already
            # unassigned — clear the slot first (5.1.x masked this)
            if hasattr(ad, "action_slot"):
                ad.action_slot = None
            ad.action = None
    for slot in list(old.slots):
        try:
            old.slots.remove(slot)
        except (RuntimeError, ValueError):
            pass
    if old.users > 0:
        raise JkaError(
            f"action {name!r} is still in use by something outside the "
            "JKA NLA tracks — delete those references first")
    bpy.data.actions.remove(old)
    return old


def _g2_shape_ok(rna):
    """True when a g2_sequence_prop bl_rna carries the fields this suite
    reads/writes (loop_frame bool, fps int).

    A FALSE answer means ANOTHER add-on in the user's Blender registered
    a property group with the SAME class name (G2SequenceProps) and
    re-pointed Action.g2_sequence_prop — e.g. a second or locally-modified
    Jedi Academy tools install (Sheng 5.1.1 retest, 2026-11-24: the
    stray class lacked loop_frame and every read raised AttributeError).
    Detecting it keeps every read a clean JkaError/None instead of a
    traceback in the middle of a panel op.
    """
    if rna is None:
        return False
    return {"loop_frame", "fps"} <= {p.identifier
                                      for p in rna.properties}


def _g2_registered_type():
    """The bl_rna of the g2_sequence_prop type ACTUALLY registered, or
    None when unregistered.

    5.x property objects are deferred (``.type`` is not introspectable),
    so the type is read OFF AN ALLOCATED INSTANCE when possible; a fresh
    probe action (a write allocates the pointer; a bare read may not) is
    used only when nothing is allocated yet.
    """
    if not hasattr(bpy.types.Action, "g2_sequence_prop"):
        return None
    for a in bpy.data.actions:
        p = a.g2_sequence_prop
        if p is not None:
            return p.bl_rna
    probe = bpy.data.actions.new("__jka_g2_probe__")
    try:
        try:
            probe.g2_sequence_prop.name = ""  # write allocates
        except (AttributeError, TypeError):
            pass
        p = probe.g2_sequence_prop
        return p.bl_rna if p is not None else None
    finally:
        bpy.data.actions.remove(probe)


_G2_SHAPED_WARNED = False


def _warn_shape():
    global _G2_SHAPED_WARNED
    if _G2_SHAPED_WARNED:
        return
    _G2_SHAPED_WARNED = True
    print("jka_anim_tools: WARNING: the registered g2_sequence_prop has "
          "no loop_frame/fps fields — another add-on in this Blender "
          "registered a conflicting 'G2SequenceProps' class (a second "
          "or modified Jedi Academy tools install?). Disable it or "
          "install jediacademy v2.1.0; JKA loop/fps drift checks are "
          "disabled until then.", flush=True)


def action_props(action):
    """(loop, fps) from the action's g2_sequence_prop, or None when the
    addon's property is absent (plain Blender action) or malformed (a
    conflicting add-on registered a different G2SequenceProps).

    The shape is checked on the ALLOCATED INSTANCE (``props.bl_rna``),
    not a cached global: a mid-session (re)registration can re-point
    Action.g2_sequence_prop at any time, and the instance's own type is
    always the truth (a cached answer went stale in exactly Sheng's
    session order: the conflicting class registered before our
    ensure_addon ran).
    """
    if action is None or not hasattr(bpy.types.Action, "g2_sequence_prop"):
        return None
    props = action.g2_sequence_prop
    if props is None:
        return None
    if not _g2_shape_ok(props.bl_rna):
        _warn_shape()
        return None
    return bool(props.loop_frame), int(props.fps)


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
