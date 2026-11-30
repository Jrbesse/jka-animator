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
from mathutils import Matrix, Quaternion, Vector

from .common import JkaError, MIRROR, RIG_NAME, REF_NAME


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
    to the working skeleton ('skeleton_root' or 'rig_armature' — the
    export mirror, under either name), then to find_armature. Defaulting
    to the working skeleton (not the active object) is deliberate: after
    a reference load the active armature is the reference, and keying
    presets/imports onto it was Sheng retest #3.
    """
    name = p.target_arm
    if name not in ("", "AUTO"):
        o = context.scene.objects.get(name)
        if o is not None and o.type == "ARMATURE":
            return o
    for nm in (MIRROR, RIG_NAME):
        o = context.scene.objects.get(nm)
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


def add_strip(armature, action, start_frame, num_frames):
    """An NLA strip of ``action`` on the first non-overlapping
    'Sequences Layer' track (Layers 1..8, the importer's walk).

    Raises JkaError when the action already has a strip anywhere on the
    armature (callers must check strip_for_action first) or when every
    layer is occupied.
    """
    if strip_for_action(armature, action) is not None:
        raise JkaError(f"{action.name!r} already has an NLA strip on "
                       f"{armature.name!r}")
    anim = armature.animation_data
    slot = _action_slot(action)
    for i in range(1, 9):
        track = get_sequence_track(armature, i)
        try:
            strip = track.strips.new(action.name, start_frame, action)
        except Exception:
            continue  # overlaps an existing strip — try the next layer
        # the action is keyed at the ABSOLUTE frames start_frame..
        # start_frame+num_frames-1, so the strip must map those same
        # action frames (a 0-based mapping plays unkeyed zeros — the
        # mesh freezes on the last keyed frame).
        strip.action_frame_start = start_frame
        strip.action_frame_end = start_frame + num_frames - 1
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


# ---------------------------------------------------------------------------
# Named-animation retarget (Sheng retest #2/#4): the GLA importer keys a
# fresh throwaway armature; this moves that action onto any target rig.
# ---------------------------------------------------------------------------

def _topo_order(arm):
    """The armature's pose bones, parents before children (the armature's
    own hierarchy order already satisfies this; verified defensively)."""
    bones = list(arm.data.bones)
    parents = {b.name: (b.parent.name if b.parent else None) for b in bones}
    order = []
    seen = set()

    def visit(name):
        if name in seen or name not in parents:
            return
        par = parents[name]
        if par is not None:
            visit(par)
        seen.add(name)
        order.append(name)

    for b in bones:
        visit(b.name)
    missing = [b.name for b in bones if b.name not in seen]
    if missing:  # a cycle in the hierarchy — fall back to file order
        return list(arm.pose.bones)
    return [arm.pose.bones[n] for n in order]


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


def _fc_value(action, bone, prop, frame):
    """The action's fcurve value for (bone, property) at ``frame``: one
    fcurve per array index (location = 3, quaternion = 4) — the tuple of
    component values, or None when the channel is unkeyed. This is pure
    keyed data (``fc.evaluate`` interpolates), never an evaluated
    depsgraph read — reliable in ``--background`` where
    ``pose_bone.matrix`` is not."""
    want = f'pose.bones["{bone}"].{prop}'
    vals = {}
    for fc in _action_fcurves(action):
        if fc.data_path == want:
            vals[fc.array_index] = fc.evaluate(frame)
    if not vals:
        return None
    n = max(vals) + 1
    return tuple(vals.get(i, 0.0) for i in range(n))


def _pose_local_matrix(loc, quat):
    """The pose-local (matrix_basis) 4x4 from location + rotation
    quaternion (scale 1 — the GLA importer keys location +
    rotation_quaternion only)."""
    return (Matrix.Translation(Vector(loc))
            @ Quaternion(quat).to_matrix().to_4x4())


def _exact_copy_bones(src_arm, tgt_arm, tol_pos=1e-3, tol_rot=0.5):
    """Names eligible for the exact-copy path. A bone passes only when BOTH
    hold:
      1. its ENTIRE ancestor chain matches name-for-name in both rigs
         (a diverging higher chain re-aims through the divergence), and
      2. for the bone AND every ancestor, the two rest matrices match:
         translation difference <= ``tol_pos`` (armature units) and
         rotation difference <= ``tol_rot`` (DEGREES) — via ``.decompose()``
         translations and the antipodal-safe quaternion difference
         ``2 * acos(|q1.dot(q2)|)``.
    Only for these does the retarget reduce to a verbatim local key copy.

    Deviations from the issue's literal wording, both recorded:
      - rotation difference is compared in the antipodal-safe form
        ``2 * acos(|q1.dot(q2)|)`` instead of
        ``rotation_difference().angle``: a baked rest quaternion and its
        NEGATION are the SAME rotation, and rotation_difference().angle
        reports ~2*pi for them (S2 Q3 evidence — eyes/clavicle carry
        antipodal rest quats in the two paths).
      - default ``tol_rot`` is 0.5 deg, not the literal 0.01 deg: the two
        rigs are built by different paths (rig authoring vs. fresh GLA
        import), and fp-noise rotations differ by ~0.001-0.002 rad
        (~0.06-0.13 deg) — the literal 0.01 deg threshold is below that
        noise floor and would reject bones whose rest matches in reality.
    """
    import math
    out = set()
    tol_rot_rad = math.radians(tol_rot)
    for b in src_arm.data.bones:
        if b.name not in tgt_arm.data.bones:
            continue
        s, t = b, tgt_arm.data.bones[b.name]
        # 1. chain — same walk as before
        chain_ok = True
        while s.parent is not None:
            tp = t.parent.name if t.parent else None
            if tp != s.parent.name:
                chain_ok = False
                break
            s, t = s.parent, t.parent
        if not chain_ok:
            continue
        # 2. restworld-match for the whole chain (bone + ancestors)
        ok = True
        s2, t2 = b, tgt_arm.data.bones[b.name]
        while s2 is not None:
            ml_s, ml_t = s2.matrix_local, t2.matrix_local
            la, ra, _ = ml_s.decompose()
            lb, rb, _ = ml_t.decompose()
            drot = 2.0 * math.acos(min(1.0, abs(ra.dot(rb))))
            if (la - lb).length > tol_pos or drot > tol_rot_rad:
                ok = False
                break
            s2, t2 = s2.parent, (t2.parent if t2.parent else None)
        if ok:
            out.add(b.name)
    return out


def _rel(bone):
    """The parent-relative REST matrix of ``bone``: ``I`` for the root,
    else ``parent.matrix_local.inverted() @ bone.matrix_local``
    (Blender's ``bone.matrix_local`` is the armature-space rest pose,
    composed across the parent chain — NOT the parent-relative local)."""
    par = bone.parent
    if par is None:
        return Matrix.Identity(4)
    return par.matrix_local.inverted() @ bone.matrix_local


def _pose_from_basis(parent_pose, bone, basis):
    """The armature-space pose matrix of ``bone`` given a pose-local
    basis and the parent's armature-space pose:
      root:  rest(bone) @ basis
      child: parent_pose @ rel(bone) @ basis
    ``basis`` is the pose-local delta (what ``pb.matrix_basis`` stores)."""
    if bone.parent is None:
        return bone.matrix_local @ basis
    return parent_pose @ _rel(bone) @ basis


def _basis_from_pose(parent_pose, bone, pose):
    """The pose-local basis (what ``pb.matrix_basis`` stores) that puts
    ``bone`` at the desired armature-space ``pose``, given the parent's
    armature-space pose:
      root:  rest(bone).inverted() @ pose
      child: rel(bone).inverted() @ parent_pose.inverted() @ pose
    """
    if bone.parent is None:
        return bone.matrix_local.inverted() @ pose
    return _rel(bone).inverted() @ parent_pose.inverted() @ pose


def _rest_data(arm):
    """(rest, rel, restworld) per bone name, from the REST
    ``bone.matrix_local`` (static, never evaluated):
      rest      bone.matrix_local (armature space)
      rel       _rel(b) — I for root, else parent⁻¹ @ child
      restworld composed rest world (root: rest; child: parent @ rel).
                By construction restworld == rest for every bone (the
                self-check in b5_import_check asserts the invariant).
    """
    rest, rel, restworld = {}, {}, {}
    for b in arm.data.bones:
        rest[b.name] = b.matrix_local.copy()
        rel[b.name] = _rel(b)

    def restworld_of(name):
        if name in restworld:
            return restworld[name]
        b = arm.data.bones[name]
        par = b.parent
        if par is None:
            w = rest[name]
        else:
            w = restworld_of(par.name) @ rel[name]
        restworld[name] = w
        return w

    for b in arm.data.bones:
        restworld_of(b.name)
    return rest, rel, restworld


def retarget_action(src_action, src_arm, target_arm, name, first, num,
                    loop, fps):
    """Copy ``src_action`` (keyed on ``src_arm``) into a NEW action on
    ``target_arm`` named ``name``, with the g2 props + an NLA strip.

    Two execution paths, no evaluated depsgraph reads (``pose_bone.matrix``
    is stale/unstable in ``--background`` — it is the root cause of the
    Sheng-retest fidelity divergence):

    * full-chain bones (see ``_exact_copy_bones``): the source's keyed
      location + rotation_quaternion are copied VERBATIM onto the target.
      Bit-exact — this is the form the GLA importer keyed and the
      exporter re-samples, so the re-exported GLA round-trips unchanged.
    * divergent-chain bones: the desired target pose is computed directly
      in the target's armature space — per engine bone E,

        A_t = T.matrix_world.inverted() @ S.matrix_world @ A_src(E)

      (S = the throwaway armature object, T = the target — object scale/
      parenting never enters, both are armature-space poses). The pose is
      then written via the mode-aware ``pb.matrix_basis`` — never the
      stale/evaluated ``pb.matrix`` setter. For a child bone, the
      parent-relative basis is

        basis = _basis_from_pose(parent_pose, bone, A_t)

      where ``parent_pose`` is the parent's armature-space pose computed
      in this same pass (or the parent's stored ``matrix_basis`` if it
      was not set this frame); root: ``basis = A_t``. Unit scale is
      forced. Quaternion continuity is kept per bone (the previous
      frame's quaternion is retained; negate if it flips sign).

    Bones of the target that do not exist in the source (IK controls)
    are never touched. The source is read at action-local frame ``f``
    (the RANGE import keys 0..num-1); the target is keyed at absolute
    frames ``first..first+num-1``. Keys are the location channel plus
    the rotation channel matching the bone's rotation_mode — QUATERNION
    -> rotation_quaternion, EULER family -> rotation_euler. AXIS_ANGLE
    is refused up front (Blender 5.3.0 does not propagate the pose
    through ``matrix_basis`` for that mode — keying it would produce a
    pose the evaluator ignores).
    """
    # rotation-mode guard — fail fast, before any key is written
    for pb in target_arm.pose.bones:
        if pb.rotation_mode == 'AXIS_ANGLE':
            raise JkaError(
                f"bone {pb.name!r} on the target rig uses rotation_mode "
                "'AXIS_ANGLE' — Blender 5.3.0 propagates neither location "
                "nor rotation through matrix_basis for that mode, so "
                "keying it would produce a pose the evaluator ignores. "
                "Use 'QUATERNION' (or an EULER mode) on the target rig.")
    scene = bpy.context.scene
    ad = target_arm.animation_data or target_arm.animation_data_create()
    ad.use_nla = True
    # Save the previous active action before keying (T1.5): the NLA strip
    # plays the import — the user's active action is not replaced.
    prev_action = ad.action
    if hasattr(ad, "action_slot"):
        prev_slot = ad.action_slot
    else:
        prev_slot = None
    action = make_action(name, loop, fps)
    slot = _action_slot(action)
    ad.action = action
    if hasattr(ad, "action_slot"):
        ad.action_slot = slot

    sad = src_arm.animation_data
    if sad is not None:
        sad.action = src_action

    # The RANGE import keys the throwaway at ACTION-LOCAL frames
    # (0..num-1 — JAG2GLA's else branch enumerates self.frames from 0),
    # so the source is read at local frame f while the target is
    # keyed at the absolute frame first+f.
    src_names = {b.name for b in src_arm.data.bones}
    full_chain = _exact_copy_bones(src_arm, target_arm)
    src_rest, src_rel, _ = _rest_data(src_arm)
    tgt_rest, tgt_rel, tgt_restworld = _rest_data(target_arm)
    tgt_order = _topo_order(target_arm)
    # The keys are inserted at the ABSOLUTE frames first..first+num-1.
    # The scene range is left untouched (T1.5: 0.2.6 overwrote the user's
    # frame_start/end) — the PREVIEW range flags the import instead; the
    # export operator reads the scene range and has its own overrides.
    scene.use_preview_range = True
    scene.frame_preview_start = int(first)
    scene.frame_preview_end = int(first) + int(num) - 1

    # Desired target pose per bone, in the TARGET's armature space: the
    # source bone's world pose (rest-chain composed, object-transform
    # included) re-based through the target's world matrix.
    src_world_mat = src_arm.matrix_world
    tgt_world_inv = target_arm.matrix_world.inverted()
    tgt_pose_bones = {pb.name: pb for pb in tgt_order}
    # per-bone previous-frame quaternion / euler — continuity (non-exact path)
    prev_quats = {}
    prev_eulers = {}

    for f in range(int(num)):
        frame = int(first) + f
        memo = {}

        def src_pose(bname):
            """The source bone's armature-space pose at local frame ``f`` —
            (rest-chain composition of the keyed pose) — no evaluation."""
            if bname in memo:
                return memo[bname]
            loc = _fc_value(src_action, bname, "location", f)
            quat = _fc_value(src_action, bname, "rotation_quaternion", f)
            if loc is None or quat is None:
                memo[bname] = None
                return None
            P = _pose_local_matrix(loc, quat)
            b = src_arm.data.bones[bname]
            par = b.parent
            w = (src_rest[bname] @ P if par is None
                 else src_pose(par.name) @ src_rel[bname] @ P)
            memo[bname] = w
            return w

        tgt_world = {}
        for pb in tgt_order:
            bname = pb.name
            if bname not in src_names:
                continue  # IK control — never touched
            par_t = pb.bone.parent
            par_t_name = par_t.name if par_t else None
            if bname in full_chain and pb.rotation_mode == 'QUATERNION':
                # exact path — verbatim copy (bit-exact) — QUATERNION
                # bones only; a non-quaternion target bone routes through
                # the non-exact path below, which keys the matching channel
                loc = _fc_value(src_action, bname, "location", f)
                quat = _fc_value(src_action, bname,
                                 "rotation_quaternion", f)
                if loc is None or quat is None:
                    continue
                pb.location = Vector(loc)
                pb.rotation_quaternion = Quaternion(quat)
                P = _pose_local_matrix(loc, quat)
                w = (tgt_rest[bname] @ P if par_t_name is None
                     else tgt_world.get(par_t_name,
                                        tgt_restworld[par_t_name])
                     @ tgt_rel[bname] @ P)
                tgt_world[bname] = w
                continue

            # non-exact path — match the engine bone's pose directly
            w_src = src_pose(bname)
            if w_src is None:
                continue
            desired = tgt_world_inv @ src_world_mat @ w_src
            if par_t_name is None:
                basis = _basis_from_pose(None, pb.bone, desired)
            else:
                parent_pose = tgt_world.get(par_t_name)
                if parent_pose is None:
                    # not set this frame — the parent's CURRENT pose
                    # (rest @ the stored basis — the IK control's own
                    # rest/last position)
                    parent_pose = (tgt_pose_bones[par_t_name].bone.matrix_local
                                   @ tgt_pose_bones[par_t_name].matrix_basis)
                basis = _basis_from_pose(parent_pose, pb.bone, desired)
            pb.matrix_basis = basis
            pb.scale = (1.0, 1.0, 1.0)
            if pb.rotation_mode == 'QUATERNION':
                # quaternion continuity — keep the previous frame's
                # quaternion sign (negate if it flips)
                q = pb.rotation_quaternion.copy()
                prev = prev_quats.get(bname)
                if prev is not None and q.dot(prev) < 0.0:
                    q = Quaternion((-q.w, -q.x, -q.y, -q.z))
                    pb.rotation_quaternion = q
                prev_quats[bname] = q
            else:
                # EULER family — the matching channel, from the desired
                # quaternion with the previous frame's euler as the
                # continuity reference (spec step 5); never key
                # rotation_quaternion on a non-quaternion bone
                q = basis.to_quaternion().normalized()
                prev_euler = prev_eulers.get(bname)
                euler = q.to_euler(pb.rotation_mode, prev_euler)
                pb.rotation_euler = euler
                prev_eulers[bname] = euler
            tgt_world[bname] = desired

        for pb in tgt_order:
            bname = pb.name
            if bname not in tgt_world:
                continue
            pb.keyframe_insert('location', frame=frame)
            if pb.rotation_mode == 'QUATERNION':
                pb.keyframe_insert('rotation_quaternion', frame=frame)
            else:  # EULER family — never key the quaternion channel
                pb.keyframe_insert('rotation_euler', frame=frame)
        bpy.context.view_layer.update()

    # Restore the target's previous active action (T1.5): the NLA strip
    # plays the import; the previous active action is not replaced.
    # (The frame_current stays where the loop left it — the operator sets
    # it to the segment's first frame afterwards.)
    track, strip = add_strip(target_arm, action, int(first), int(num))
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
    scene.frame_current = int(first)
    notes = [f"action {name!r}: {num} frames on {target_arm.name!r} "
             f"(track {track.name!r})"]
    return action, strip, notes
