# SPDX-License-Identifier: MIT
"""Pure-Python tests for the weapon hot-swap core (weaponswap.py).

Runs without Blender and without animkit. Two jobs:

1. The weapon-path/LOD/object-set helpers the swap operator leans on.
2. The in-hand rotation DERIVATION (decision #32): the offset is derived
   from the *r_hand tag's own vertices, not an empirical constant. The
   test re-checks the whole chain — tag vertices -> tag axes -> the
   bone-frame relation -> the XYZ Euler decomposition -> round-trip — so
   a future edit that 'fixes' the constant without the geometry fails
   here with the derivation cited.

Run:  python -m unittest tests.test_weapon
"""
import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from jka_anim_tools import weaponswap  # noqa: E402
from jka_anim_tools.common import JkaError  # noqa: E402


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _norm(v):
    n = math.sqrt(_dot(v, v))
    return tuple(x / n for x in v)


class TestPathValidation(unittest.TestCase):
    def test_empty_path_refused(self):
        for bad in ("", "   ", None, 42):
            with self.assertRaises(JkaError):
                weaponswap.validate_weapon_path(bad)

    def test_missing_file_refused(self):
        with self.assertRaises(JkaError) as ctx:
            weaponswap.validate_weapon_path("/nonexistent/weapons2/x_w.glm")
        self.assertIn("not found", str(ctx.exception))

    def test_non_glm_refused(self):
        with tempfile.NamedTemporaryFile(suffix=".dae", delete=False) as f:
            f.write(b"x")
            try:
                with self.assertRaises(JkaError) as ctx:
                    weaponswap.validate_weapon_path(f.name)
                self.assertIn(".glm", str(ctx.exception))
            finally:
                os.unlink(f.name)

    def test_valid_file_absolutized(self):
        with tempfile.NamedTemporaryFile(suffix="_w.glm", delete=False) as f:
            f.write(b"2LGM")
            try:
                got = weaponswap.validate_weapon_path(f.name)
                self.assertTrue(os.path.isabs(got))
                self.assertEqual(got, os.path.abspath(f.name))
            finally:
                os.unlink(f.name)


class TestLodAndObjectSet(unittest.TestCase):
    def test_weapon_lod(self):
        self.assertEqual(weaponswap.weapon_lod("model_root_0"), 0)
        self.assertEqual(weaponswap.weapon_lod("model_root_2"), 2)
        # Blender collision suffixes keep the LOD number
        self.assertEqual(weaponswap.weapon_lod("model_root_0.001"), 0)
        self.assertIsNone(weaponswap.weapon_lod("BlasterPistol"))
        self.assertIsNone(weaponswap.weapon_lod("xmodel_root_1"))
        self.assertIsNone(weaponswap.weapon_lod("model_root_x"))

    def test_is_weapon_root(self):
        self.assertTrue(weaponswap.is_weapon_root("model_root_0"))
        self.assertFalse(weaponswap.is_weapon_root("w_blaster_0"))

    def test_split_objects(self):
        self.assertEqual(weaponswap.split_objects(""), [])
        self.assertEqual(weaponswap.split_objects(None), [])
        self.assertEqual(weaponswap.split_objects("a,b , c"),
                         ["a", "b", "c"])


class TestInHandRotationDerivation(unittest.TestCase):
    """The decision #32 chain, re-checked end to end."""

    # Kyle model.glm, surface '*r_hand' (the hand tag), model space.
    # Convention (mrwonko manual): v2 = origin, v0 = X-axis direction,
    # v1 = Y-axis direction. Source: animkit glm.parse_glm over
    # jka-animkit models/players/kyle/model.glm (surface index 20).
    TAG_V0 = (-19.4783, -0.1768, 36.7195)
    TAG_V1 = (-19.4969, 0.0598, 38.1738)
    TAG_V2 = (-20.0354, -0.1025, 36.9560)

    # rhang_tag_bone world-frame axes (normalized columns of the bone's
    # world matrix), IK-rig fixture probe (IK_Rig/rhang_tag_bone). The
    # fixture places the character model at world = 0.1 * model with NO
    # rotation (verified via the GLM's 'stupidtriangle_off' surface:
    # local (0.3822, -2.4771, 49.6112) -> world (0.038218, -0.247710,
    # 4.961116)), so the tag axes in world == the tag axes in model space.
    BONE_X = (0.06372990, 0.98514849, -0.15943976)
    BONE_Y = (0.91364241, -0.12187032, -0.38782102)
    BONE_Z = (-0.40149018, -0.12096006, -0.90784043)

    def test_tag_vertices_give_the_bone_frame_relation(self):
        """The measurement the constant is built on: the tag's axes,
        expressed in the bone frame, are exactly [bone+Y, bone-Z,
        bone-X] (the probe residual is rounding noise, <= 6e-5)."""
        tag_x = _norm(_sub(self.TAG_V0, self.TAG_V2))
        tag_y = _norm(_sub(self.TAG_V1, self.TAG_V2))
        tag_z = _norm(_cross(tag_x, tag_y))
        measured = (
            (_dot(tag_x, self.BONE_X), _dot(tag_x, self.BONE_Y),
             _dot(tag_x, self.BONE_Z)),
            (_dot(tag_y, self.BONE_X), _dot(tag_y, self.BONE_Y),
             _dot(tag_y, self.BONE_Z)),
            (_dot(tag_z, self.BONE_X), _dot(tag_z, self.BONE_Y),
             _dot(tag_z, self.BONE_Z)),
        )
        expected = weaponswap.TAG_AXES_IN_BONE_FRAME
        for got, exp in zip(measured, expected):
            for g, e in zip(got, exp):
                self.assertAlmostEqual(g, e, delta=1e-4,
                                       msg=f"tag axis in bone frame: {got}")

    def test_axes_are_pure_basis_permutations(self):
        """TAG_AXES_IN_BONE_FRAME must stay exact axis permutations —
        the measured relation was axis-aligned to <= 6e-5; any other
        value means someone edited the constant without the geometry."""
        for axis in weaponswap.TAG_AXES_IN_BONE_FRAME:
            nonzero = [i for i, v in enumerate(axis) if v != 0.0]
            self.assertEqual(len(nonzero), 1,
                             f"axis {axis} is not a basis vector")
            self.assertIn(abs(axis[nonzero[0]]), (1.0,))

    def test_offset_is_minus90_zero_plus90(self):
        """The derived decomposition — the empirical field value Sheng
        measured (fbeed6f), confirmed from the tag geometry."""
        off = weaponswap.in_hand_rotation_offset()
        self.assertAlmostEqual(math.degrees(off[0]), -90.0, places=9)
        self.assertAlmostEqual(math.degrees(off[1]), 0.0, places=9)
        self.assertAlmostEqual(math.degrees(off[2]), 90.0, places=9)

    def test_euler_round_trip_rebuilds_the_axes_matrix(self):
        """Rebuilding R = Rz@Ry@Rx (Blender 'XYZ') from the offset must
        reproduce the matrix whose columns are the tag axes in bone
        frame — the decomposition and the relation agree."""
        a, b, g = weaponswap.in_hand_rotation_offset()
        ca, sa = math.cos(a), math.sin(a)
        cb, sb = math.cos(b), math.sin(b)
        cg, sg = math.cos(g), math.sin(g)
        # R = Rz(g) @ Ry(b) @ Rx(a), row-major
        R = ((cb * cg,
              cg * sb * sa - sg * ca,
              cg * sb * ca + sg * sa),
             (sg * cb,
              sg * sb * sa + cg * ca,
              sg * sb * ca - cg * sa),
             (-sb,
              cb * sa,
              cb * ca))
        tx, ty, tz = weaponswap.TAG_AXES_IN_BONE_FRAME
        M = ((tx[0], ty[0], tz[0]),
             (tx[1], ty[1], tz[1]),
             (tx[2], ty[2], tz[2]))
        for i in range(3):
            for j in range(3):
                self.assertAlmostEqual(R[i][j], M[i][j], places=12)

    def test_gimbal_lock_branch_round_trips(self):
        """The lock branch (cos beta = 0) must still round-trip: Ry(90°)
        decomposes to (0, +90°, 0) and rebuilds itself."""
        m = ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0))
        a, b, g = weaponswap._xyz_euler_from_matrix(m)
        self.assertAlmostEqual(b, math.pi / 2, places=12)
        ca, sa = math.cos(a), math.sin(a)
        cb, sb = math.cos(b), math.sin(b)
        cg, sg = math.cos(g), math.sin(g)
        R = ((cb * cg, cg * sb * sa - sg * ca, cg * sb * ca + sg * sa),
             (sg * cb, sg * sb * sa + cg * ca, sg * sb * ca - cg * sa),
             (-sb, cb * sa, cb * ca))
        for i in range(3):
            for j in range(3):
                self.assertAlmostEqual(R[i][j], m[i][j], places=12)


if __name__ == "__main__":
    unittest.main()
