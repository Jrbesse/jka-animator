# SPDX-License-Identifier: MIT
"""Weapon hot-swap Operators — one button per verified flow step.

The face only delegates to the core (weaponswap.py — validation) and to
the jediacademy GLM importer via the scene. The headless driver calls
the SAME functions.
"""
import bpy
import os

from . import addon_bridge, common, weaponswap
from .cfgops import _sync_results

# In-hand orientation (decision #32, derived 2026-12-05): the weapon root's
# local rotation that lands an authored *_w.glm on the *r_hand tag frame.
# DERIVED from the tag's own vertices (weaponswap.in_hand_rotation_offset —
# sources + method in weaponswap.TAG_AXES_IN_BONE_FRAME), NOT an empirical
# field measurement: it independently confirms the X-90/Z90 value Sheng
# measured in the field (commit fbeed6f) to 0.002 deg. Applied to the
# weapon root's local rotation — the CHILD_OF constraint composes it (the
# root's world orientation swings to the corrected pose while the hand
# position holds). Rig-scoped: re-derive for a different rig (the recipe
# lives in weaponswap).
WEAPON_ROTATION_OFFSET = weaponswap.in_hand_rotation_offset()


def _active_weapon_names(scene):
    """The stored set of object names for the previously swapped weapon."""
    return weaponswap.split_objects(scene.jka_anim.active_weapon_objs)


def _descendants(root):
    """Root + its full descendant tree (direct and transitive)."""
    seen = []

    def walk(o):
        if o.name in {x.name for x in seen}:
            return
        seen.append(o)
        for child in o.children:
            walk(child)

    walk(root)
    return seen


def _reference_weapon_roots(scene):
    """Scene-root children that carry a CHILD_OF constraint to a bone —
    the fixture's reference weapons (BlasterPistol/SaberDual/…) and the
    (already attached) prior swapped roots all share this shape."""
    scene_root = scene.objects.get("scene_root")
    if scene_root is None:
        return []
    return [c for c in scene_root.children
            if any(c.type == 'CHILD_OF' for c in c.constraints)]


def _hide_objects(roots, scene):
    """Viewport/render-hide the given roots and their descendants
    (restorable by hand — hidden is not deleted)."""
    for root in roots:
        for o in _descendants(root):
            o.hide_viewport = True
            o.hide_render = True


def _old_weapon_roots(scene):
    """Everything the swap replaces: tracked objects from previous swaps
    + the reference weapons in the scene. Hidden, not deleted."""
    roots = []
    seen = set()
    for name in _active_weapon_names(scene):
        o = scene.objects.get(name)
        if o is not None and o.name not in seen:
            seen.add(o.name)
            roots.append(o)
    for root in _reference_weapon_roots(scene):
        if root.name not in seen:
            seen.add(root.name)
            roots.append(root)
    return roots


def _show_root(obj):
    for o in _descendants(obj):
        o.hide_viewport = False
        o.hide_render = False


def _attach_weapon_root(obj, armature_name=""):
    """Attach the weapon root empty to the armed hand bone.

    The export mirror ('skeleton_root') is a passive copy-constraint mirror
    of the working rig — pose the driver (what the reference weapon's
    CHILD_OF constraints use), not the mirror. The root empty sits at the
    parent's origin (identity local); a CHILD_OF constraint drives it to
    the bone's world transform at eval time (same shape as the fixture's
    reference blasters/sabers). Re-applying this on re-swap replaces the
    previous CHILD_OF — the new instance's constraint is the clone of the
    same driver bone.
    """
    scene = bpy.context.scene
    mirror = scene.objects.get(common.MIRROR)
    arm = scene.objects.get(armature_name) if armature_name else None
    if arm is None:
        # the working rig — where the reference weapons attach. Follow the
        # mirror's rhang_tag_bone copy constraint to its target armature.
        if mirror is not None and mirror.type == "ARMATURE":
            pb = mirror.pose.bones.get(weaponswap.HANDOBONE)
            if pb is not None:
                for c in pb.constraints:
                    if c.type in ("COPY_ROTATION", "COPY_LOCATION") and c.target is not None:
                        arm = c.target
                        break
        if arm is None:
            arm = mirror
    if arm is None:
        # last resort: the active armature, then any armature
        if scene.objects.get("IK_Rig") is not None:
            arm = scene.objects.get("IK_Rig")
        else:
            for o in scene.objects:
                if o.type == "ARMATURE":
                    arm = o
                    break
    if arm is None:
        raise common.JkaError("no armature in the scene — cannot attach the weapon")
    bone_name = weaponswap.HANDOBONE
    if bone_name not in arm.data.bones:
        raise common.JkaError(
            f"armature '{arm.name}' has no {bone_name!r} bone — the weapon "
            "cannot sit in the hand. Is this the expected rig?")

    # existing CHILD_OF on this root? replace it (re-swap).
    for c in list(obj.constraints):
        if c.type == 'CHILD_OF':
            obj.constraints.remove(c)

    # Replicate the fixture's attach exactly: the root empty sits at the
    # parent's origin (identity local) and the CHILD_OF constraint drives
    # it to the bone's world transform at eval time.
    bone = arm.data.bones[bone_name]
    arm_matrix = arm.matrix_world
    bone_world = arm_matrix @ bone.matrix_local
    obj.location = (0.0, 0.0, 0.0)
    # in-hand orientation (decision #32): the derived bone->tag frame
    # rotation (weaponops.WEAPON_ROTATION_OFFSET). The CHILD_OF constraint
    # composes this local rotation at eval time.
    obj.rotation_euler = WEAPON_ROTATION_OFFSET
    obj.scale = (1.0, 1.0, 1.0)

    constraint = obj.constraints.new('CHILD_OF')
    constraint.target = arm
    constraint.subtarget = bone_name
    constraint.owner_space = 'WORLD'
    constraint.target_space = 'WORLD'
    # the inverse is the parent (scene_root) world inverse — keeps the
    # weapon's world position while tracking the bone.
    parent = obj.parent
    constraint.inverse_matrix = parent.matrix_world.inverted() if parent else bone_world.inverted()
    return {
        "armature": arm.name,
        "bone": bone_name,
        "position": (bone_world.translation[0], bone_world.translation[1],
                     bone_world.translation[2]),
    }


def swap_weapon(context, path, armature_name=""):
    """Import a .glm weapon file as the scene's one active weapon.

    Returns {"root": name, "objects": [names], "bone": ..., "armature": ...}.
    Raises JkaError on any failure.
    """
    p = context.scene.jka_anim
    path = weaponswap.validate_weapon_path(path)

    # jediacademy addon registration (same as the export/import flow)
    if not hasattr(bpy.types.Action, "g2_sequence_prop"):
        addon_bridge.ensure_addon(p.addon_dir, "g2_sequence_prop")

    scene = context.scene
    scene_root = scene.objects.get("scene_root")
    if scene_root is None:
        raise common.JkaError("no 'scene_root' in the scene — cannot import")

    # 1. snapshot objects so we can tell the imported objects from the rest
    before = set(scene.objects)

    # 2. hide everything the swap replaces: tracked objects from the
    #    previous swap(s) + the scene's reference weapons (old, restorable)
    old_roots = _old_weapon_roots(scene)
    _hide_objects(old_roots, scene)

    # 3. import (baseline: the jediacademy GLM importer, no animations).
    # basepath is the game-data base (the folder containing models/, ...):
    # the user's configured base wins; otherwise derive the nearest ancestor
    # of the .glm that owns a models/ sibling, else its parent dir.
    configured = (p.basepath or "").strip()
    if configured:
        basepath = configured
    else:
        basepath = None
        d = os.path.dirname(path)
        while d:
            if os.path.isdir(os.path.join(d, "models")):
                basepath = d
                break
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
        if basepath is None:
            basepath = os.path.dirname(path)
    bpy.ops.import_scene.glm(
        filepath=path,
        basepath=basepath,
        loadAnimations="NONE",
        skeletonFixes="NONE",
        skin="",
        guessTextures=False,
        # Force the DEFAULT (empty) skeleton instead of the .gla the .glm
        # references. A weapon is a static world model: it must NOT reuse the
        # scene's 'skeleton_root' (the jediacademy importer otherwise tries to
        # fit the weapon's .gla skeleton onto it and fails — e.g. the z6's
        # skeleton carries a bone the character rig lacks, "Bone XSISceneRoot
        # not found in existing skeleton_root armature"). The reference
        # weapons import skeleton-less too, so this matches them.
        glaOverride="*default",
        scale=100.0,
    )

    # 4. identify the objects this import created
    new_objects = [o for o in scene.objects if o not in before]
    if not new_objects:
        raise common.JkaError(
            "the GLM import created no new objects — the weapon file "
            "probably failed to parse (check the import log)")

    # 5. roots = the empty model_root_* objects; LOD 0 = lowest index suffix
    roots = {}
    for o in new_objects:
        if o.type == 'EMPTY':
            lod = weaponswap.weapon_lod(o.name)
            if lod is not None:
                roots[lod] = o
    if 0 not in roots:
        raise common.JkaError(
            "the import did not produce a LOD 0 weapon root (model_root_0)")

    # 6. hide the non-LOD-0 roots (and their full descendant trees —
    #    the importer creates flash/parent meshes nested under the roots)
    for lod, root in roots.items():
        if lod != 0:
            for o in _descendants(root):
                o.hide_viewport = True
                o.hide_render = True

    # 7. show the LOD 0 root (hide children again under it, they should be
    #    visible) — then attach to the hand
    root = roots[0]
    _show_root(root)
    attach = _attach_weapon_root(root, armature_name)

    # 8. record the active weapon (one per scene)
    all_new = [o.name for o in new_objects]
    p.active_weapon_objs = ",".join(sorted(set(all_new)))
    p.active_weapon = path

    return {
        "root": root.name,
        "objects": sorted(set(all_new)),
        "armature": attach["armature"],
        "bone": attach["bone"],
        "lod": 0,
        "hidden_roots": [o.name for o in old_roots],
    }


class JKA_OT_WeaponSwap(bpy.types.Operator):
    """Import a .glm weapon file as the scene's one active weapon."""
    bl_idname = "jka_anim.weapon_swap"
    bl_options = {'REGISTER', 'UNDO'}
    bl_label = "Swap weapon"
    bl_description = ("Import a weapon .glm (e.g. the third-person "
                       "*_w.glm from models/weapons2) — one active weapon "
                      "per scene; the old tracked weapon is hidden, the new "
                      "one is attached to the right hand")

    def execute(self, context):
        p = context.scene.jka_anim
        try:
            result = swap_weapon(context, p.weapon_path)
        except Exception as e:
            self.report({'ERROR'}, str(e))
            _sync_results(p, [(str(e), True)])
            return {'CANCELLED'}
        name = os.path.basename(p.active_weapon)
        hidden = result.get("hidden_roots") or []
        suffix = (f"; hid {len(hidden)} previous weapon root(s) (restorable)"
                   if hidden else "")
        _sync_results(p, [(f"Weapon swapped: {name} — attached to "
                           f"{result['armature']}/{result['bone']} (LOD 0){suffix}",
                           False)])
        self.report({'INFO'}, f"weapon: {name}")
        return {'FINISHED'}


CLASSES = (JKA_OT_WeaponSwap,)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
