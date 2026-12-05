# SPDX-License-Identifier: MIT
"""Weapon hot-swap core — the reference blaster/saber replaceable with a
.glm weapon file (plan B3a / handoff item 4).

One active weapon per scene: a swap hides the previously swapped weapon
(the old model is kept in the scene, viewport/render-hidden, so it is
restorable), imports the new .glm, keeps only its LOD 0 root, attaches
the root to the right-hand tag bone, and records the new object set.

The baseline import process (verified against the Jedi Academy mod data,
``models/weapons2/blaster_pistol/blaster_pistol_w.glm`` — animName
``*default``, 3 LODs, 1 bone) is the jediacademy GLM importer:
``import_scene.glm`` with ``loadAnimations='NONE'``. Weapons reference
``*default`` (no .gla needed — the addon builds a 1-bone default skeleton),
so the same process works for every ``*_w.glm`` weapon in the mod.
"""
import math
import os
import re

from .common import JkaError

__all__ = ["WEAPON_ROOT_PREFIX", "HANDOBONE", "JkaError", "validate_weapon_path",
           "split_objects", "is_weapon_root", "weapon_lod",
           "TAG_AXES_IN_BONE_FRAME", "in_hand_rotation_offset"]

# A scene object is a weapon root when it is one of the empties the GLM
# importer creates for a weapon (model_root_<lod>) with at least one mesh
# child. The importer names them deterministically after the surfaces,
# so the LOD set is exactly {model_root_0, model_root_1, ...}. On a
# re-swap, Blender appends ".001" collision suffixes ("model_root_0.001").
WEAPON_ROOT_PREFIX = "model_root_"

# The right-hand tag bone the fixture-era weapons attach to.
HANDOBONE = "rhang_tag_bone"

_ROOT_RE = re.compile(r"^model_root_(\d+)")


def validate_weapon_path(path):
    """Validate a weapon .glm path. Returns the absolute path, or raises
    JkaError with a clear message."""
    if not path or not isinstance(path, str) or not path.strip():
        raise JkaError(
            "set the Weapon .glm path — pick the weapon file to swap in")
    path = path.strip()
    if not os.path.isfile(path):
        raise JkaError(f"weapon file not found: {path}")
    name = os.path.basename(path)
    if not name.lower().endswith(".glm"):
        raise JkaError(f"weapon file must be a .glm — got {name!r}")
    return os.path.abspath(path)


def split_objects(prop_value):
    """The helper used by the operator to record/read the active weapon's
    object set (comma-separated object names). Tokens are stripped (the
    writer emits no spaces; a hand-edited value must still resolve —
    inner spaces in object names survive)."""
    if not prop_value:
        return []
    return [n.strip() for n in prop_value.split(",") if n.strip()]


def is_weapon_root(name):
    return name.startswith(WEAPON_ROOT_PREFIX)


def weapon_lod(name):
    """The LOD number of a weapon root ('model_root_<lod>', possibly with a
    Blender '.001'-style collision suffix), or None."""
    m = _ROOT_RE.match(name)
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------------------
# In-hand rotation — DERIVED from the *r_hand tag frame (decision #32)
# ---------------------------------------------------------------------------
# Why a correction exists at all: the engine bolts the in-hand weapon to the
# character's *r_hand Ghoul2 TAG (g_client.cpp G2API_AddBolt) and draws it at
# the bolt matrix with NO rotation correction (wp_saber.cpp
# G_CreateG2AttachedWeaponModel) — weapon models are authored in the tag's
# axes (the blaster's *parent tag sits at the weapon origin with its axes =
# the weapon's own axes: short leg X, long leg Y, per the mrwonko manual).
# swap_weapon attaches the root to the hand BONE (rhang_tag_bone) via
# CHILD_OF, so the root needs the bone->tag frame rotation.
#
# The derivation (kyle model.glm surface '*r_hand' + the IK-rig fixture):
#   tag vertices, model space (v2 = origin, v0 = X axis, v1 = Y axis —
#   mrwonko manual convention):
#     v0 (-19.4783, -0.1768, 36.7195)
#     v1 (-19.4969,  0.0598, 38.1738)
#     v2 (-20.0354, -0.1025, 36.9560)
#   fixture placement: world = 0.1 * model, NO rotation — verified via the
#   Kyle GLM's 'stupidtriangle_off' surface (local (0.3822, -2.4771,
#   49.6112) -> world (0.038218, -0.247710, 4.961116)), so the tag axes in
#   world == the tag axes in model space:
#     X (0.91363, -0.12185, -0.38785)
#     Y (0.40145,  0.12099,  0.90786)
#     Z = X x Y  (-0.06369, -0.98515,  0.15946)
#   rhang_tag_bone world axes (fixture probe, normalized):
#     X (0.06373, 0.98515, -0.15944)
#     Y (0.91364, -0.12187, -0.38782)
#     Z (-0.40149, -0.12096, -0.90784)
#   => tag X = bone +Y, tag Y = bone -Z, tag Z = bone -X (the measured
#   residual is <= 6e-5 — the axes are exactly permuted/sign-flipped).
#   The matrix M whose COLUMNS are the tag axes in bone frame therefore is
#   TAG_AXES_IN_BONE_FRAME below, and decomposes (Blender 'XYZ' order,
#   R = Rz@Ry@Rx) to (-90 deg, 0, +90 deg) — independently confirming the
#   empirical X-90/Z90 field value Sheng measured (commit fbeed6f) to
#   0.002 deg (tests/test_weapon.py re-checks the decomposition and the
#   vertex->axes measurement).
#
# Rig-scoped: the relation encodes THIS rig family's rhang_tag_bone
# placement against the stock tag frame. A different rig places the bone
# differently — re-derive the relation for it (the method above is the
# recipe; the numbers are the only rig-specific part).

TAG_AXES_IN_BONE_FRAME = (
    (0.0, 1.0, 0.0),    # *r_hand X axis = bone +Y
    (0.0, 0.0, -1.0),   # *r_hand Y axis = bone -Z
    (-1.0, 0.0, 0.0),   # *r_hand Z axis = bone -X
)


def _xyz_euler_from_matrix(m):
    """XYZ-order Euler angles (radians) of a 3x3 rotation given as
    row-major nested tuples — Blender's 'XYZ' convention (R = Rz@Ry@Rx).
    Pure Python (no mathutils): the weapon core stays bpy-free."""
    sin_beta = max(-1.0, min(1.0, -m[2][0]))
    beta = math.asin(sin_beta)
    if abs(math.cos(beta)) > 1e-9:
        alpha = math.atan2(m[2][1], m[2][2])
        gamma = math.atan2(m[1][0], m[0][0])
    else:
        # gimbal lock (cos beta = 0): alpha and gamma degenerate into
        # alpha - gamma — put alpha at 0 and solve for gamma
        alpha = 0.0
        gamma = math.atan2(-m[0][1], m[1][1])
    return (alpha, beta, gamma)


def in_hand_rotation_offset():
    """The weapon root's local rotation (XYZ radians) that lands an
    authored weapon on the *r_hand tag frame — derived from the tag's own
    vertices, decision #32 (see TAG_AXES_IN_BONE_FRAME for the sources)."""
    tx, ty, tz = TAG_AXES_IN_BONE_FRAME
    # M's columns are the tag axes in bone frame
    m = ((tx[0], ty[0], tz[0]),
         (tx[1], ty[1], tz[1]),
         (tx[2], ty[2], tz[2]))
    return _xyz_euler_from_matrix(m)
