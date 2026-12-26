# SPDX-License-Identifier: GPL-3.0-or-later
"""Python side of libmcos-seedmap.so (cubiomes): versions, seeds, biomes, structures."""

import ctypes
import os
import random
import re
import sys

LIB_DIRS = [os.environ.get("SEEDMAP_LIB", ""),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build"),
            os.path.dirname(os.path.abspath(__file__)),  # the Windows and Mac builds
            "/usr/lib/mcos-seed-map"]
LIB = "libmcos-seedmap" + (".dll" if sys.platform == "win32" else ".so")


def _load():
    for d in LIB_DIRS:
        path = os.path.join(d, LIB)
        if d and os.path.exists(path):
            return ctypes.CDLL(os.path.abspath(path))
    raise OSError(LIB + " not found (run make)")


lib = _load()
c_int, c_u64, c_char_p = ctypes.c_int, ctypes.c_uint64, ctypes.c_char_p
_buf = ctypes.c_void_p
lib.sm_version.argtypes = [c_char_p]
lib.sm_version_name.restype = c_char_p
lib.sm_version_name.argtypes = [c_int]
lib.sm_biome_name.restype = c_char_p
lib.sm_biome_name.argtypes = [c_int, c_int]
lib.sm_biome_color.argtypes = [c_int, _buf]
lib.sm_biome_image.argtypes = [c_int, c_int, c_int, c_u64, c_int, c_int, c_int, c_int, c_int,
                               c_int, _buf]
lib.sm_biome_at.argtypes = [c_int, c_int, c_int, c_u64, c_int, c_int, c_int]
lib.sm_slime_chunks.argtypes = [c_u64, c_int, c_int, c_int, c_int, _buf]
lib.sm_structure_region.argtypes = [c_int, c_int]
lib.sm_structures.argtypes = [c_int, c_int, c_u64, c_int, c_int, c_int, c_int, c_int, _buf, c_int]
lib.sm_spawn.argtypes = [c_int, c_int, c_u64, _buf]
lib.sm_strongholds.argtypes = [c_int, c_int, c_u64, _buf, c_int]

OVERWORLD, NETHER, END = 0, -1, 1
DIMENSIONS = [("Overworld", OVERWORLD), ("Nether", NETHER), ("The End", END)]

# Minecraft versions, newest first: (label, cubiomes name). Releases after 1.21.4
# kept its world generation for the biomes and structures shown here.
VERSIONS = [
    ("1.21.5 to 26.x", "1.21 WD"), ("1.21.4", "1.21 WD"), ("1.21.2 to 1.21.3", "1.21.3"),
    ("1.21 to 1.21.1", "1.21.1"), ("1.20.x", "1.20.6"), ("1.19.3 to 1.19.4", "1.19.4"),
    ("1.19 to 1.19.2", "1.19.2"), ("1.18.x", "1.18.2"), ("1.17.x", "1.17.1"),
    ("1.16.2 to 1.16.5", "1.16.5"), ("1.16 to 1.16.1", "1.16.1"), ("1.15.x", "1.15.2"),
    ("1.14.x", "1.14.4"), ("1.13.x", "1.13.2"), ("1.12.x", "1.12.2"), ("1.11.x", "1.11.2"),
    ("1.10.x", "1.10.2"), ("1.9.x", "1.9.4"), ("1.8.x", "1.8.9"), ("1.7.x", "1.7.10"),
]


def versions():
    """(label, mc id) pairs, newest first."""
    return [(label, lib.sm_version(key.encode())) for label, key in VERSIONS
            if lib.sm_version(key.encode()) > 0]


MC_1_18 = lib.sm_version(b"1.18")


_NUMBER = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
LIMIT = 30_000_000  # the world border


def parse_place(x_text, z_text=""):
    """(x, z) from what a person typed: two numbers, or coordinates pasted into one box
    ("120 64 -340", "/tp @s 120 64 -340", "X: 120 Y: 64 Z: -340", "120, -340").
    None when there's nothing usable."""
    def numbers(t):
        return [float(n.replace(",", ".")) for n in _NUMBER.findall(t or "")]
    xs, zs = numbers(x_text), numbers(z_text)
    if len(xs) >= 2:          # everything pasted into the X box
        x, z = xs[0], xs[-1]
    elif len(xs) == 1 and len(zs) >= 1:
        x, z = xs[0], zs[-1]
    else:
        return None
    clamp = lambda v: max(-LIMIT, min(LIMIT, int(v)))
    return clamp(x), clamp(z)


def parse_seed(text):
    """A seed the way Minecraft reads the box: a number, or text hashed like Java."""
    text = text.strip()
    if not text:
        return random.getrandbits(64) - (1 << 63)
    try:
        n = int(text)
        if -(1 << 63) <= n < (1 << 63):
            return n
    except ValueError:
        pass
    h = 0
    b = text.encode("utf-16-le")  # Java's String.hashCode works on UTF-16 units
    for i in range(0, len(b), 2):
        h = (31 * h + (b[i] | b[i + 1] << 8)) & 0xFFFFFFFF
    return h - (1 << 32) if h >= 1 << 31 else h


def u64(seed):
    return seed & 0xFFFFFFFFFFFFFFFF


def biome_name(mc, biome_id):
    name = lib.sm_biome_name(mc, biome_id)
    return name.decode().replace("_", " ").title() if name else "?"


def biome_rgb(mc, w, h, x, z, scale, dim, large, seed, y):
    """RGB bytes for a w*h area of cells of `scale` blocks, or None."""
    buf = ctypes.create_string_buffer(w * h * 3)
    err = lib.sm_biome_image(mc, dim, int(large), u64(seed), scale, x, z, w, h, y, buf)
    return None if err else buf.raw


def biome_at(mc, dim, large, seed, x, y, z):
    return lib.sm_biome_at(mc, dim, int(large), u64(seed), x, y, z)


def slime_chunks(seed, cx, cz, w, h):
    buf = ctypes.create_string_buffer(w * h)
    lib.sm_slime_chunks(u64(seed), cx, cz, w, h, buf)
    return buf.raw


# Structure kinds: (cubiomes id, name, short label, colour, dimension, farthest zoom
# in blocks per pixel at which they are still searched).
STRUCTURES = [
    (5, "Village", "V", "#d9822b", OVERWORLD, 32),
    (1, "Desert temple", "DT", "#e8d16f", OVERWORLD, 32),
    (2, "Jungle temple", "JT", "#3f9e3a", OVERWORLD, 32),
    (3, "Witch hut", "WH", "#6b4f8c", OVERWORLD, 32),
    (4, "Igloo", "I", "#cfe8f5", OVERWORLD, 32),
    (10, "Pillager outpost", "PO", "#7a7a7a", OVERWORLD, 32),
    (9, "Woodland mansion", "WM", "#6e4226", OVERWORLD, 128),
    (8, "Ocean monument", "OM", "#2fb5a7", OVERWORLD, 32),
    (6, "Ocean ruin", "OR", "#4f86c6", OVERWORLD, 8),
    (7, "Shipwreck", "SW", "#a0703c", OVERWORLD, 8),
    (14, "Buried treasure", "BT", "#f2c230", OVERWORLD, 2),
    (11, "Ruined portal", "RP", "#8c3fd1", OVERWORLD, 8),
    (13, "Ancient city", "AC", "#0f6a73", OVERWORLD, 32),
    (23, "Trail ruins", "TR", "#c9774f", OVERWORLD, 32),
    (24, "Trial chambers", "TC", "#d47a1d", OVERWORLD, 16),
    (18, "Nether fortress", "NF", "#7a1f1f", NETHER, 32),
    (19, "Bastion remnant", "BR", "#2b2b2b", NETHER, 32),
    (12, "Ruined portal", "RP", "#8c3fd1", NETHER, 8),
    (20, "End city", "EC", "#d6cf9a", END, 32),
]
SPAWN_COLOR = "#ffffff"
STRONGHOLD_COLOR = "#5a5a5a"


def structure_in_version(stype, mc):
    return lib.sm_structure_region(stype, mc) > 0


def structures(mc, large, seed, stype, x0, z0, x1, z1, limit=4096):
    buf = (ctypes.c_int * (2 * limit))()
    n = lib.sm_structures(mc, int(large), u64(seed), stype, x0, z0, x1, z1, buf, limit)
    return [(buf[2 * i], buf[2 * i + 1]) for i in range(n)]


def spawn(mc, large, seed):
    buf = (ctypes.c_int * 2)()
    lib.sm_spawn(mc, int(large), u64(seed), buf)
    return buf[0], buf[1]


def strongholds(mc, large, seed, limit=128):
    buf = (ctypes.c_int * (2 * limit))()
    n = lib.sm_strongholds(mc, int(large), u64(seed), buf, limit)
    return [(buf[2 * i], buf[2 * i + 1]) for i in range(n)]


def _vtuple(text):
    parts = []
    for p in text.split(".")[:3]:
        digits = "".join(ch for ch in p if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


# Oldest release covered by each entry of VERSIONS (same order).
_FIRST = [(1, 21, 5), (1, 21, 4), (1, 21, 2), (1, 21, 0), (1, 20, 0), (1, 19, 3), (1, 19, 0),
          (1, 18, 0), (1, 17, 0), (1, 16, 2), (1, 16, 0), (1, 15, 0), (1, 14, 0), (1, 13, 0),
          (1, 12, 0), (1, 11, 0), (1, 10, 0), (1, 9, 0), (1, 8, 0), (1, 7, 0)]


def version_index(name):
    """Index in VERSIONS for a Minecraft version name such as '1.20.1' or '26.1', or 0."""
    if not name or not name[0].isdigit():
        return 0  # snapshots like 24w14a: assume the newest
    v = _vtuple(name)
    for i, first in enumerate(_FIRST):
        if v >= first:
            return i
    return len(_FIRST) - 1
