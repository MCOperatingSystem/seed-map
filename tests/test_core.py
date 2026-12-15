# Checks the cubiomes front and the seed finder. Needs `make` first.
import ctypes
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import seedmap_core as core  # noqa: E402

NEWEST = core.versions()[0][1]


class Cond(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_int), ("id", ctypes.c_int), ("dist", ctypes.c_int),
                ("count", ctypes.c_int)]


def search(conds, tries, area=3000, mc=NEWEST, seed=7):
    arr = (Cond * len(conds))(*[Cond(*c) for c in conds])
    state = ctypes.c_uint64(seed)
    seeds = (ctypes.c_uint64 * 8)()
    info = (ctypes.c_int * 32)()
    stop, done, part = ctypes.c_int(0), ctypes.c_int(0), ctypes.c_int(0)
    n = core.lib.sm_search(mc, 0, 0, arr, len(conds), area, 1, ctypes.byref(state), tries,
                           seeds, info, 8, ctypes.byref(stop), ctypes.byref(done),
                           ctypes.byref(part))
    return [(seeds[i] - (1 << 64) if seeds[i] >= 1 << 63 else seeds[i], info[4 * i],
             info[4 * i + 1], info[4 * i + 2], info[4 * i + 3]) for i in range(n)]


class Core(unittest.TestCase):
    def test_text_seed_is_java_hash(self):
        self.assertEqual(core.parse_seed("hello"), 99162322)
        self.assertEqual(core.parse_seed("-5"), -5)
        self.assertEqual(core.parse_seed("9223372036854775807"), 9223372036854775807)

    def test_versions(self):
        labels = [v[0] for v in core.VERSIONS]
        self.assertEqual(labels[core.version_index("26.1")], "1.21.5 to 26.x")
        self.assertEqual(labels[core.version_index("1.20.1")], "1.20.x")
        self.assertEqual(labels[core.version_index("1.19.4")], "1.19.3 to 1.19.4")
        self.assertEqual(len(core.versions()), len(core.VERSIONS))

    def test_biome_map(self):
        rgb = core.biome_rgb(NEWEST, 32, 32, 0, 0, 4, core.OVERWORLD, False, 12345, 63)
        self.assertEqual(len(rgb), 32 * 32 * 3)
        self.assertGreater(len(set(rgb)), 3)

    def test_structures_and_strongholds(self):
        villages = core.structures(NEWEST, False, 12345, 5, -4096, -4096, 4096, 4096)
        self.assertTrue(villages)
        sh = core.strongholds(NEWEST, False, 12345, 3)
        self.assertEqual(len(sh), 3)
        for x, z in sh:  # first ring: 1280 to 2816 blocks from 0,0
            self.assertTrue(1100 < math.hypot(x, z) < 3000)

    def test_finder_spot_under_village(self):
        found = search([(2, 5, 0, 1), (3, 0, 600, 1)], 200)
        self.assertTrue(found)
        for seed, x, z, sx, sz in found:
            self.assertLessEqual(math.hypot(x - sx, z - sz), 600)
            villages = core.structures(NEWEST, False, seed, 5, x, z, x + 1, z + 1)
            self.assertEqual(villages, [(x, z)])

    def test_finder_stronghold_under_mushrooms(self):
        found = search([(2, -2, 0, 1), (1, 14, 0, 1)], 400)
        self.assertTrue(found)
        for seed, x, z, _sx, _sz in found:
            self.assertIn((x, z), core.strongholds(NEWEST, False, seed, 128))
            self.assertEqual(core.biome_at(NEWEST, 0, False, seed, x, 63, z), 14)


class Place(unittest.TestCase):
    def test_typed_and_pasted(self):
        P = core.parse_place
        self.assertEqual(P("120", "-340"), (120, -340))
        self.assertEqual(P("120.7", "-340.2"), (120, -340))
        self.assertEqual(P("120 64 -340"), (120, -340))
        self.assertEqual(P("/tp @s 120 64 -340", "0"), (120, -340))
        self.assertEqual(P("X: 120 Y: 64 Z: -340"), (120, -340))
        self.assertEqual(P("120, -340"), (120, -340))
        self.assertEqual(P("99999999999", "0"), (30_000_000, 0))
        self.assertIsNone(P("", ""))
        self.assertIsNone(P("abc", "def"))
        self.assertIsNone(P("12", ""))


if __name__ == "__main__":
    unittest.main()
