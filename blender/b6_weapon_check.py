# SPDX-License-Identifier: MIT
"""b6_weapon_check.py — weapon hot-swap (item 4 / B3a) headless driver.

Runs in `--background` Blender 5.3 on the JustJordyn IK-rig fixture:

  blender --background IKRIG.blend --factory-startup \\
      --python blender/b6_weapon_check.py -- \\
      --weapon /path/to/models/weapons2/blaster_pistol/blaster_pistol_w.glm \\
      --addon-dir /path/containing/jediacademy-package \\
      [--base /staging/mod-folder] [--out /staging/mod-folder/b6_weapon_check.gla] \\
      [--render OUTDIR] [--animkit-dir DIR]

The import goes through the REAL panel operator (bpy.ops.jka_anim.weapon_swap)
— the same path the N-panel takes. The export gate reuses the B1 gate's
args (frame 0..239, skeleton_root) so the swap must leave the export
byte-identical to the B1 gate hash.

Checks (each via bpy.ops / the core; exit 0 + 'B6 WEAPON CHECK PASSED'):
  1. swap FINISHED via the operator; the LOD 0 root exists, is EMPTY,
     visible, and carries a CHILD_OF constraint onto skeleton_root/rhang_tag_bone
  2. LOD 1/2 roots (when the .glm carries them) are viewport+render hidden
  3. the reference weapons that were in the scene before the swap are hidden
     (one active weapon per scene — the old weapon is kept, not deleted)
  4. the reference weapons' old child meshes are hidden too (no orphan mesh)
  5. export is byte-identical to the B1 gate (sha256 6b0e2cee…) despite the
     swap (the weapon is a world model, not part of the GLA export)
  6. animkit check clean over the exported GLA (scratch skeleton-only dir
     + a minimal synthetic animation.cfg describing the 240-frame pool —
     GLA + cfgs, engine-mirrored severity)
  7. re-swap (same weapon): exactly one LOD 0 root visible; the previous
     instance's root is hidden (one active weapon per scene)
  --render: write a solid workbench render framed on the shown meshes
            (the character + the swapped weapon in the hand)
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import bpy  # noqa: E402

B1_HASH = "6b0e2cecc28af4f703b268a2e095dd31897386c4452672a859d521b941326cd0"


def _arg(args, name, default):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return default


args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WEAPON = _arg(args, "--weapon", "")
ADDON = _arg(args, "--addon-dir", "")
BASE = _arg(args, "--base", "")
OUT = _arg(args, "--out", "")
RENDER = _arg(args, "--render", "")
ANIMKIT = _arg(args, "--animkit-dir", os.environ.get("JKA_ANIMKIT_DIR", ""))
if not WEAPON:
    raise SystemExit("b6_weapon_check: pass --weapon <abs path to *_w.glm>")

from jka_anim_tools import weaponswap, exportop, rigprep  # noqa: E402
import jka_anim_tools  # noqa: E402

jka_anim_tools.register()

scene = bpy.context.scene
p = scene.jka_anim
if ADDON:
    p.addon_dir = ADDON
p.weapon_path = WEAPON

# The reference weapons present BEFORE any swap (scene_root children carrying
# a CHILD_OF constraint). Hidden by the swap, kept in the scene.
scene_root = scene.objects.get("scene_root")
old_reference_names = [
    c.name for c in scene_root.children
    if any(c.type == 'CHILD_OF' for c in c.constraints)
] if scene_root else []

failures = []
checks = []


def check(name, fn):
    try:
        fn()
    except Exception as e:
        failures.append(f"{name}: {e}")
        checks.append((name, False))
        print(f"  FAIL {name}: {e}", flush=True)
        return
    checks.append((name, True))
    print(f"  ok  {name}", flush=True)


def weapon_roots():
    """The weapon roots (any collision-suffixed variant), LOD-ordered."""
    roots = []
    for o in scene.objects:
        lod = weaponswap.weapon_lod(o.name)
        if lod is not None:
            roots.append((lod, o))
    roots.sort(key=lambda t: (t[0], t[1].name))
    return roots


def descendants(root):
    seen = []

    def walk(o):
        if any(x.name == o.name for x in seen):
            return
        seen.append(o)
        for child in o.children:
            walk(child)

    walk(root)
    return seen


def _check_lod0():
    roots = weapon_roots()
    lod0 = [o for lod, o in roots if lod == 0]
    if len(lod0) != 1:
        raise AssertionError(f"expected exactly one LOD 0 root, found {len(lod0)}")
    root = lod0[0]
    if root.type != 'EMPTY':
        raise AssertionError(f"LOD 0 root is {root.type}, expected EMPTY")
    if root.hide_viewport:
        raise AssertionError("LOD 0 root is viewport-hidden")
    if root.hide_render:
        raise AssertionError("LOD 0 root is render-hidden")
    constraint = next((c for c in root.constraints if c.type == 'CHILD_OF'), None)
    if constraint is None:
        raise AssertionError("LOD 0 root carries no CHILD_OF constraint")
    if constraint.subtarget != weaponswap.HANDOBONE:
        raise AssertionError(f"attach bone {constraint.subtarget!r} != {weaponswap.HANDOBONE!r}")
    if constraint.target is None or constraint.target.type != "ARMATURE":
        raise AssertionError("attach constraint has no armature target")
    if constraint.target.data.bones.get(weaponswap.HANDOBONE) is None:
        raise AssertionError(f"attach target {constraint.target.name!r} lacks {weaponswap.HANDOBONE!r}")


def _check_lod1_2_hidden():
    for lod, root in weapon_roots():
        if lod == 0:
            continue
        if not root.hide_viewport or not root.hide_render:
            raise AssertionError(f"LOD {lod} root {root.name!r} is not hidden")
        for child in descendants(root):
            if not child.hide_viewport or not child.hide_render:
                raise AssertionError(f"LOD {lod} descendant {child.name!r} is not hidden")


def _check_reference_hidden():
    for name in old_reference_names:
        root = scene.objects.get(name)
        if root is None:
            raise AssertionError(f"reference weapon {name!r} vanished")
        if not root.hide_viewport or not root.hide_render:
            raise AssertionError(f"reference weapon {name!r} is still visible")
        if not old_reference_names:
            raise AssertionError("the scene held no reference weapons before the swap (expected the fixture's blaster/saber set)")


def _check_orphan_mesh_hidden():
    # the reference roots' own child meshes (e.g. w_blaster_pistol_inworld_0)
    # must be hidden too — no orphan geometry left rendering
    for name in old_reference_names:
        root = scene.objects.get(name)
        if root is None:
            continue
        for o in descendants(root):
            if o.hide_viewport is False and o.hide_render is False:
                raise AssertionError(f"descendant {o.name!r} of reference weapon {name!r} is visible")


def _check_export():
    if not (BASE and OUT):
        raise AssertionError("export gate skipped — pass --base and --out (B1-style)")
    # the B1 flow: strip the rig in-memory, then export
    rigprep.strip_rig()
    exportop.export_gla(
        out=OUT,
        basepath=BASE,
        glapath="models/players/humanoid/humanoid.gla",
        ref="models/players/_humanoid/_humanoid.gla",
        frame_start=0,
        frame_end=239,
        addon_dir=ADDON,
    )
    h = hashlib.sha256(open(OUT, "rb").read()).hexdigest()
    if h != B1_HASH:
        raise AssertionError(f"export hash {h} != B1 gate {B1_HASH}")
    return h


def _check_animkit():
    if not (BASE and OUT) or not os.path.isfile(OUT):
        raise AssertionError("animkit gate skipped — pass --base and --out")
    import shutil
    import tempfile
    from jka_anim_tools import animkit_bridge, checkop
    # scratch skeleton-only dir: the EXPORT is not a character dir, so
    # stage a scratch dir holding the exported .gla + a minimal cfg that
    # honestly describes the exported pool (GLA + cfgs, engine-mirrored
    # severity).
    scratch = tempfile.mkdtemp(prefix="jka_b6_animkit_")
    try:
        shutil.copy(OUT, os.path.join(scratch, "_b6_check.gla"))
        # The stock _humanoid animation.cfg is a ~26k-frame canonical
        # library — every segment past frame 239 errors against our
        # 240-frame export. Stage a minimal cfg that honestly describes
        # exactly the exported pool (BOTH_STAND1, the benchmark name,
        # 0..239, no loop, 20fps) so animkit validates the GLA that the
        # export actually produced.
        with open(os.path.join(scratch, "animation.cfg"), "w") as f:
            f.write("BOTH_STAND1 0 240 -1 20\n")
        ak = animkit_bridge.get_animkit(ANIMKIT)
        result = checkop.check_dir(ak, scratch)
        if not result.ok:
            raise AssertionError(
                f"animkit check failed: {result.summary()}; errors: {result.errors}")
        print(f"  animkit: {result.summary()} ({len(result.warnings)} warnings)", flush=True)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _check_one_active_lod0():
    roots = weapon_roots()
    lod0 = [o for lod, o in roots if lod == 0]
    visible = [o for o in lod0 if not o.hide_viewport and not o.hide_render]
    hidden = [o for o in lod0 if o.hide_viewport or o.hide_render]
    if len(visible) != 1:
        raise AssertionError(f"expected exactly 1 visible LOD 0 root, found {len(visible)}")
    if not hidden:
        raise AssertionError("expected the previous instance hidden after the re-swap")


def _render(out_path):
    # solid (BLENDER_WORKBENCH) side-view render (b3_finger_apply_check pattern),
    # framed on the bounding box of the shown meshes
    from mathutils import Vector
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    n = 0
    for o in scene.objects:
        if o.type != 'MESH' or o.hide_viewport:
            continue
        for vert in o.data.vertices:
            w = o.matrix_world @ vert.co
            for i in range(3):
                mn[i] = min(mn[i], w[i])
                mx[i] = max(mx[i], w[i])
        n += 1
    if n == 0:
        raise AssertionError("no visible MESH objects to frame the render on")
    ctr = (mn + mx) * 0.5
    size = (mx - mn).length
    cam_data = bpy.data.cameras.get("_jka_cam") or bpy.data.cameras.new("_jka_cam")
    cam_data.lens = 50
    cam = bpy.data.objects.get("_jka_cam")
    if cam is None:
        cam = bpy.data.objects.new("_jka_cam", cam_data)
        scene.collection.objects.link(cam)
    cam.hide_render = False
    cam.hide_viewport = True
    dist = size * 1.4
    cam.location = (ctr.x + dist * 0.35, ctr.y - dist, ctr.z)
    direction = ctr - cam.location
    cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = 1000
    scene.render.resolution_y = 1000
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)
    print(f"  render: {out_path}", flush=True)


print("--- swap via operator ---", flush=True)
r = bpy.ops.jka_anim.weapon_swap()
print("  operator:", r, flush=True)
assert r == {'FINISHED'}, f"weapon_swap did not finish: {r}"

check("LOD 0 root visible + attached", _check_lod0)
check("LOD 1/2 roots hidden", _check_lod1_2_hidden)
check("reference weapons hidden", _check_reference_hidden)
check("reference weapon child meshes hidden", _check_orphan_mesh_hidden)

# render the posed scene BEFORE the export check strips the rig — the strip
# is export-time-only (B1 flow), and would misplace the weapon vs the mesh.
print("--- render ---", flush=True)
if RENDER:
    os.makedirs(RENDER, exist_ok=True)
    _render(os.path.join(RENDER, "weapon_swap.png"))

check("export byte-identical to B1 gate", _check_export)
check("animkit check clean", _check_animkit)

print("--- re-swap (same weapon) ---", flush=True)
r2 = bpy.ops.jka_anim.weapon_swap()
print("  operator:", r2, flush=True)
assert r2 == {'FINISHED'}, f"re-swap did not finish: {r2}"

check("one active LOD 0 root after re-swap", _check_one_active_lod0)

print()
print("B6 WEAPON CHECK:", "PASSED" if not failures else "FAILED", flush=True)
for name, ok in checks:
    print(f"  [{'ok' if ok else 'FAIL'}] {name}", flush=True)
sys.exit(0 if not failures else 1)
