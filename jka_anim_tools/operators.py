# SPDX-License-Identifier: MIT
"""The Blender Operators: one button per verified flow step.

Each operator is a thin delegate to the core module of the same job —
the headless blender/ scripts call the SAME functions, so interactive and
automation can never drift.

The operators read the ONE base path + character from the scene
(review item #4): the export output is derived (paths.derive_*), never
re-entered.
"""
import bpy

from . import rigprep, exportop, paths
from .cfgops import _sync_results
from .common import JkaError


class JKA_OT_PrepRig(bpy.types.Operator):
    """Strip IK constraints + stored pose offsets from the rig's
    skeleton_root mirror (in memory only; the .blend is never saved)"""
    bl_idname = "jka_anim.prep_rig"
    bl_options = {'REGISTER', 'UNDO'}
    bl_label = "Prep rig for export"
    bl_description = ("Strip IK constraints and zero the stored pose "
                     "offsets on skeleton_root (in memory only)")

    def execute(self, context):
        p = context.scene.jka_anim
        try:
            n = rigprep.strip_rig()
        except JkaError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        _sync_results(p, [(f"Prepped rig ({n} constraints stripped — "
                           "in memory only, the .blend was not saved)",
                           False)])
        self.report({'INFO'}, f"Prepped rig ({n} constraints stripped)")
        return {'FINISHED'}


class JKA_OT_ExportGla(bpy.types.Operator):
    """Export skeleton_root to .gla via the installed jediacademy addon
    (restores the legacy g2 scale; validate afterwards with animkit)"""
    bl_idname = "jka_anim.export_gla"
    bl_label = "Export GLA"
    bl_description = ("Export the scene to .gla via the jediacademy "
                     "addon; restore legacy g2 scale; run the animkit "
                     "gate after")

    def execute(self, context):
        p = context.scene.jka_anim
        try:
            # the output is DERIVED from the one base path + character
            # (review item #4): <base>/models/players/<char>/<char>.gla
            out, base, glapath, ref_gla = paths.derive_export_paths(
                p.basepath, p.character, glapath="", ref=p.exp_ref)
            fs = p.exp_frame_start if p.exp_custom_frames else None
            fe = p.exp_frame_end if p.exp_custom_frames else None
            exportop.export_gla(
                out=out, basepath=base,
                glapath=glapath, ref=ref_gla,
                frame_start=fs, frame_end=fe, addon_dir=p.addon_dir)
            _sync_results(p, [(f"exported {out} ({glapath}) — run the "
                               "check before in-engine use", False)])
            self.report({'INFO'}, f"exported {out}")
            return {'FINISHED'}
        except JkaError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}

    def invoke(self, context, event):
        return self.execute(context)


CLASSES = (
    JKA_OT_PrepRig,
    JKA_OT_ExportGla,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
