# SPDX-License-Identifier: MIT
"""Pure-Python tests for the Import box's search-box resolver
(anims.resolve_import_search).

Runs without Blender. The resolver picks the one segment the import
operator should act on: an exact name wins, a unique substring is
picked, and everything else is refused loudly — the caller never acts
on the wrong segment.

Run:  python -m unittest tests.test_resolve
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from jka_anim_tools.anims import resolve_import_search  # noqa: E402
from jka_anim_tools.common import JkaError  # noqa: E402


class Seg:
    def __init__(self, name):
        self.name = name


SEGMENTS = [
    Seg("BOTH_RUN1"),
    Seg("BOTH_RUN2"),
    Seg("BOTH_SPRINT_MIN"),
    Seg("BOTH_SPRINT_MID"),
    Seg("BOTH_SPRINT_MAX"),
    Seg("BOTH_STAND1"),
]


class TestResolveImportSearch(unittest.TestCase):
    def test_empty_query_refused(self):
        with self.assertRaises(JkaError) as ctx:
            resolve_import_search(SEGMENTS, "   ")
        self.assertIn("type a segment name", str(ctx.exception))

    def test_no_segments_refused(self):
        with self.assertRaises(JkaError) as ctx:
            resolve_import_search([], "BOTH_RUN1")
        self.assertIn("no segments loaded", str(ctx.exception))

    def test_exact_match_wins_over_substring_ambiguity(self):
        # "BOTH_RUN1" is an exact name; no other segment contains it as a
        # substring, and it must still resolve.
        self.assertEqual(resolve_import_search(SEGMENTS, "BOTH_RUN1").name,
                         "BOTH_RUN1")

    def test_exact_match_wins_when_substring_is_ambiguous(self):
        # A segment named exactly "BOTH" plus a substring-only neighbour:
        segs = [Seg("BOTH"), Seg("BOTH_RUN1")]
        self.assertEqual(resolve_import_search(segs, "BOTH").name, "BOTH")

    def test_case_insensitive(self):
        self.assertEqual(resolve_import_search(SEGMENTS, "both_run2").name,
                         "BOTH_RUN2")

    def test_unique_substring_picked(self):
        self.assertEqual(resolve_import_search(SEGMENTS, "RUN2").name,
                         "BOTH_RUN2")

    def test_multiple_matches_refused_with_candidates(self):
        with self.assertRaises(JkaError) as ctx:
            resolve_import_search(SEGMENTS, "SPRINT")
        msg = str(ctx.exception)
        self.assertIn("3 segments match", msg)
        self.assertIn("BOTH_SPRINT_MIN", msg)
        self.assertIn("BOTH_SPRINT_MAX", msg)

    def test_zero_matches_refused(self):
        with self.assertRaises(JkaError) as ctx:
            resolve_import_search(SEGMENTS, "NO_SUCH_SEGMENT")
        self.assertIn("no loaded segment matches", str(ctx.exception))

    def test_duplicate_exact_names_refused(self):
        segs = [Seg("DUP"), Seg("DUP"), Seg("OTHER")]
        with self.assertRaises(JkaError) as ctx:
            resolve_import_search(segs, "DUP")
        self.assertIn("2 segments match", str(ctx.exception))

    def test_candidates_capped_at_eight(self):
        segs = [Seg(f"X{i:03d}") for i in range(12)]
        with self.assertRaises(JkaError) as ctx:
            resolve_import_search(segs, "X")
        msg = str(ctx.exception)
        self.assertIn("12 segments match", msg)
        self.assertIn("+4 more", msg)


if __name__ == "__main__":
    unittest.main()
