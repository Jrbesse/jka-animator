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
import os
import re

from .common import JkaError

__all__ = ["WEAPON_ROOT_PREFIX", "HANDOBONE", "JkaError", "validate_weapon_path",
           "split_objects", "is_weapon_root", "weapon_lod"]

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
    object set (comma-separated object names)."""
    if not prop_value:
        return []
    return [n for n in prop_value.split(",") if n.strip()]


def is_weapon_root(name):
    return name.startswith(WEAPON_ROOT_PREFIX)


def weapon_lod(name):
    """The LOD number of a weapon root ('model_root_<lod>', possibly with a
    Blender '.001'-style collision suffix), or None."""
    m = _ROOT_RE.match(name)
    return int(m.group(1)) if m else None
