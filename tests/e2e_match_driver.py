# SPDX-License-Identifier: MIT
"""B1 headless E2E regression driver (ONE Blender process).

Simulates one session's export flow over a pristine rig — prep (in memory)
+ export — in a single Blender process (two ``--python`` blocks do not
chain on the Blender CLI):

  blender --background RIG.blend --python tests/e2e_match_driver.py -- \
      --base /staging/mod-folder --out /staging/mod-folder/b1_e2e.gla \
      --addon-dir /path/containing/jediacademy-package

The ``--base`` folder must stage ``models/players/_humanoid/_humanoid.gla``
(the reference). Env fallbacks: ``JKA_E2E_BASE``, ``JKA_E2E_ADDON_DIR``.

Gate (B1 exit criterion): the exported GLA must be BYTE-IDENTICAL to the
pre-refactor script-flow baseline — sha256
``6b0e2cecc28af4f703b268a2e095dd31897386c4452672a859d521b941326cd0``
(Blender 5.3.0, the doc_9f2fca7e JustJordyn rig, gabase staging,
frame 0..239).
"""
import os
import sys


def _arg(args, name, default):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return default


args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
HERE = os.path.dirname(os.path.abspath(__file__))
G = _arg(args, "--base", os.environ.get("JKA_E2E_BASE", ""))
ADDON = _arg(args, "--addon-dir", os.environ.get("JKA_E2E_ADDON_DIR", ""))
OUT = _arg(args, "--out", "")
if not (G and OUT):
    raise SystemExit("e2e_match_driver: pass --base <staging mod folder> "
                     "--out <abs path inside it> "
                     "(or set JKA_E2E_BASE / JKA_E2E_ADDON_DIR)")

sys.path.insert(0, os.path.dirname(HERE))
import bpy  # noqa: E402
from jka_anim_tools import rigprep, exportop  # noqa: E402

rigprep.strip_rig()
exportop.export_gla(
    out=OUT,
    basepath=G,
    glapath="models/players/humanoid/humanoid.gla",
    ref="models/players/_humanoid/_humanoid.gla",
    frame_start=0,
    frame_end=239,
    addon_dir=ADDON,
)
