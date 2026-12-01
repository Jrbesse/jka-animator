# SPDX-License-Identifier: MIT
"""Shared names and the error type. bpy-free (importable anywhere)."""

# The GLA importer and the export pipeline both key onto the armature
# OBJECT named exactly "skeleton_root" (decision #9 evidence; the engine's
# GLA exporter hard-requires it). The skeleton_root in the scene is the
# rig's working export skeleton — it is the default import target.
MIRROR = "skeleton_root"


class JkaError(Exception):
    """User-facing failure with a complete message (raise, never print).

    The CLI wrappers convert it to SystemExit; the operators report it.
    """
