"""animimport — bring a NAMED animation (or a custom frame range) from the
character's .gla onto the rig's skeleton_root.

The engine GLA import is the proven jediacademy `import_scene.gla` RANGE
import (loadAnimations='RANGE', startFrame/numFrames): it keys the
EXISTING skeleton_root object in place, one location + rotation_quaternion
key per bone per frame, pose-local — at action-local frames 0..num-1.

Flow:
  1. validate the range against the GLA (the engine holds numFrames)
  2. purge the previous same-name action (the re-import replaces it)
  3. RANGE-import the frame range — the importer reuses the existing
     skeleton_root (it does not create a fresh armature)
  4. rename the imported action to the segment name, write the g2 loop/fps
  5. NLA strip (action-local 0..num-1 -> scene first..first+num-1), preview
     range, timeline marker at the range's first frame, restore the scene
     range/current + the previous active action (T1.5)

bpy-only: the operator (cfgops.JKA_OT_AnimImport) and the headless
drivers (blender/b5_import_check.py, blender/b3_finger_derive.py) are
thin wrappers.
"""

import bpy
from pathlib import Path

from . import addon_bridge, animkit_bridge, nla
from .common import JkaError, MIRROR


# ---------------------------------------------------------------------------
# The import
# ---------------------------------------------------------------------------

def _ensure_importer(addon_dir):
    """The RANGE import lives in the jediacademy addon (the GLA/GLM
    importer) — same ensure-addon pattern as the reference load.
    Registering the addon also registers its g2_sequence_prop Action
    property, which the importer writes. (Do NOT probe
    ``bpy.ops.import_scene.gla`` for availability — 5.x ops access is
    lazy and unvalidated; the bridge's g2-property probe is the truth.)"""
    addon_bridge.ensure_addon(addon_dir, "import_scene.gla")


def _gl_frame_count(gla, animkit_dir):
    """Total frames in the GLA (validation for custom ranges)."""
    import importlib
    animkit_bridge.get_animkit(animkit_dir)
    gla_mod = importlib.import_module("animkit.gla")
    hdr = gla_mod.parse_gla(Path(gla).read_bytes())
    return int(hdr.num_frames)


def import_range(gla, target, name, first, num, loop, fps,
                 addon_dir="", animkit_dir="", context=None):
    """Import GLA frames ``first .. first+num-1`` as a new action on
    ``target`` (the scene's skeleton_root). Returns (action, notes).

    ``name`` is the action/marker name — the segment name for a named
    import, the user's choice for a custom range. ``loop``/``fps`` come
    from the segment for named imports (the exporter reads them off the
    action, exactly like the reference import does).

    The import goes onto the EXISTING skeleton_root — the panel's 'Rig
    target' is informational (AUTO picks it); a different resolved
    target is refused up front, since the jediacademy RANGE importer
    keys onto the object named skeleton_root and cannot key another
    armature. The GLA importer keys action-local frames 0..num-1 and
    never touches the scene range on the RANGE path; the T1.5 contract
    is enforced regardless (scene range + previous active action are
    restored in finally / after the strip).
    """
    context = context or bpy.context
    if num <= 0:
        raise JkaError(f"frame count must be positive (got {num})")
    scene = context.scene
    mirror = scene.objects.get(MIRROR)
    if mirror is None or mirror.type != "ARMATURE":
        raise JkaError("no 'skeleton_root' object in the scene — open the rig first")
    if target is not mirror:
        raise JkaError(
            f"the import keys the existing '{MIRROR}' (the rig's export "
            f"skeleton) — the picked target is '{target.name}'. Pick auto "
            "(the skeleton) to import")

    total = _gl_frame_count(gla, animkit_dir)
    if first < 0 or first + num > total:
        raise JkaError(
            f"frames {first}..{first + num - 1} are outside the GLA "
            f"(it holds {total})")

    # Replace the previous same-name action — only AFTER validation, so a
    # range error never destroys the existing import.
    if nla.scene_action(name) is not None:
        nla.purge_action(name)

    _ensure_importer(addon_dir)

    # Save/restore the scene's frame range and current frame (T1.5:
    # 0.2.6 left the scene range in the importer's hands — the RANGE
    # path shouldn't move it, but nothing here takes that on faith).
    saved_range = (scene.frame_start, scene.frame_end, scene.frame_current)
    ad = mirror.animation_data
    # The NLA strip plays the import (T1.5) — the previous active action
    # is not replaced. Save it before the import (it may be rewound to
    # the imported action by the importer's keyframe_insert).
    prev_action = ad.action if ad is not None else None
    prev_slot = (ad.action_slot if ad is not None and hasattr(ad, "action_slot")
                 else None)
    try:
        bpy.ops.import_scene.gla(
            filepath=gla, basepath="", loadAnimations="RANGE",
            startFrame=int(first), numFrames=int(num))
    finally:
        scene.frame_start, scene.frame_end, scene.frame_current = saved_range

    ad = mirror.animation_data
    if ad is None:
        raise JkaError(
            "the import created no animation data on 'skeleton_root' — "
            "check the frame range against the GLA")
    action = ad.action
    if action is None:
        raise JkaError(
            "the import created no action on 'skeleton_root' — check the "
            "frame range against the GLA")
    # Rename to the segment/name (the purge above removed the previous
    # same-name action, so this cannot collide).
    try:
        action.name = name
    except Exception:
        raise JkaError(
            "the imported action could not be renamed to the segment name")

    nla.set_action_props(action, loop, fps)

    # Save/restore the active action AFTER the strip exists: the NLA
    # strip plays the import, so the active action returns to its
    # previous value (None when there was none).
    track, strip = nla.add_strip(mirror, action, int(first), int(num),
                                 action_start=0)
    if prev_action is None:
        # slot cleared while the action is still assigned (5.3.0 rejects
        # slot=None once the action is unassigned — purge_action's order)
        if hasattr(ad, "action_slot"):
            ad.action_slot = None
        ad.action = None
    else:
        ad.action = prev_action
        if hasattr(ad, "action_slot"):
            if prev_slot is not None and hasattr(prev_action, "slots"):
                ad.action_slot = prev_slot
            else:
                ad.action_slot = None

    # Preview range (not the scene range — that's the export's own)
    scene.use_preview_range = True
    scene.frame_preview_start = int(first)
    scene.frame_preview_end = int(first) + int(num) - 1
    scene.frame_current = int(first)

    _add_marker(name, int(first))

    notes = [f"action {name!r}: {num} frames on {mirror.name!r} "
             f"(track {track.name!r})"]
    return action, notes


# ---------------------------------------------------------------------------
# Timeline markers — the in-plugin analogue of the user's
# 'timeline markers from animation.cfg' script.
# ---------------------------------------------------------------------------

def add_markers_from_segments(p, names=None):
    """One timeline marker per segment (all loaded, or ``names`` filtered).
    The GLA workflow is 0-based like the engine, so markers land EXACTLY
    on the segment's first frame by default — the script's +1 (1-based
    manual work) is available as the offset field in the panel.
    Markers whose name matches an existing one are moved, not duplicated.
    Returns (created, moved)."""
    markers = bpy.context.scene.timeline_markers
    by_name = {m.name: m for m in markers}
    created = moved = 0
    for seg in p.segments:
        if names is not None and seg.name not in names:
            continue
        if seg.name in by_name:
            m = by_name[seg.name]
            m.frame = seg.first_frame + p.marker_offset
            moved += 1
        else:
            m = markers.new(name=seg.name, frame=seg.first_frame)
            m.frame = seg.first_frame + p.marker_offset
            by_name[seg.name] = m
            created += 1
    return created, moved


def clear_markers():
    """Remove every timeline marker. Returns the count removed."""
    markers = bpy.context.scene.timeline_markers
    n = len(markers)
    markers.clear()
    return n


def _add_marker(name, frame):
    """A marker for one imported range (deduped by name)."""
    markers = bpy.context.scene.timeline_markers
    for m in markers:
        if m.name == name:
            m.frame = frame
            return
    m = markers.new(name=name, frame=frame)
    m.frame = frame
