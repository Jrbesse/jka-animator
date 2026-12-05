# SPDX-License-Identifier: MIT
"""Registration bridge for the jediacademy (mrwonko/cagelight) addon.

GPL dependency: installed and run as a separate addon — this module only
adds its directory to sys.path and calls its own register(), it never
imports or copies its code (decisions #1/#9).
"""
import os
import sys

import bpy

from .common import JkaError


def _addon_registered():
    """Whether the jediacademy addon's classes are registered in this
    session — probed via its ``g2_sequence_prop`` Action property (RNA
    properties validate reliably). NOTE: ``hasattr(bpy.ops.import_scene,
    'gla')`` is a FALSE POSITIVE on 5.x — bpy.ops attribute access is
    lazy and does not validate registration (only invocation does)."""
    return hasattr(bpy.types.Action, "g2_sequence_prop")


def _import_root(addon_dir):
    """The sys.path entry that makes ``import jediacademy`` resolve.

    The documented contract is the directory CONTAINING the ``jediacademy``
    package (the unzipped zip's top level). The headless drivers and users
    also point the field at the package folder itself — accept both: when
    ``addon_dir`` IS the package folder, its parent is the import root.
    """
    addon_dir = os.path.abspath(addon_dir)
    if os.path.isfile(os.path.join(addon_dir, "jediacademy", "__init__.py")):
        return addon_dir
    if os.path.isfile(os.path.join(addon_dir, "__init__.py")):
        parent = os.path.dirname(addon_dir)
        if parent and parent != addon_dir:
            return parent
    return addon_dir


def ensure_addon(addon_dir, op):
    """Register the jediacademy addon (idempotent) so ``op`` becomes
    available on bpy.ops.

    ``addon_dir`` is the directory that CONTAINS the ``jediacademy``
    package folder (the unzipped zip's top level); the package folder
    itself is also accepted (its parent is used as the import root).
    Raises JkaError when it is missing or the addon fails to load.
    """
    if _addon_registered():
        return
    if not addon_dir:
        raise JkaError(
            f"the jediacademy addon's {op!r} operator is not available in "
            "this Blender. jediacademy is a SEPARATE add-on (it is not "
            "bundled with JKA Anim Tools): install it once from its own "
            "repository (https://github.com/mrwonko/Blender-Jedi-Academy-"
            "Tools, tag v2.1.0) via Edit > Preferences > Add-ons > "
            "Install from Disk, then enable it — or set the 'Add-on dir' "
            "field in the JKA N-panel (CLI: --addon-dir) to the directory "
            "that CONTAINS the 'jediacademy' package folder.")
    import_root = _import_root(addon_dir)
    if import_root not in sys.path:
        sys.path.insert(0, import_root)
    try:
        import jediacademy
        jediacademy.register()
    except Exception as e:
        raise JkaError(f"failed to load the jediacademy addon from {addon_dir}: {e}")
    if not _addon_registered():
        raise JkaError(
            f"the jediacademy addon registered but {op!r} is still "
            f"unavailable (addon_dir={addon_dir})")
