# SPDX-License-Identifier: GPL-3.0-or-later
"""The phone app's side of Seed Map: map tiles, structures and the seed finder, from the same
code as the computer version."""

import math
import os
import struct
import time

import phone

if os.path.exists(os.path.join(phone.libs, "libmcos-seedmap.so")):
    os.environ["SEEDMAP_LIB"] = phone.libs
import seedmap_core as core  # noqa: E402
import seedmap_search as search  # noqa: E402

TILE = 256
_search = None


def _seed(w):
    return int(w["seed"])


def start():
    versions = core.versions()
    return {
        # (two entries can share a world generation, so versions are told apart by their place)
        "versions": [[label, mc, mc >= core.MC_1_18] for label, mc in versions],
        "structures": [{"id": i, "name": n, "short": s, "color": c, "dim": d, "zoom": z,
                        "in": [mc for mc in {m for _, m in versions} if core.structure_in_version(i, mc)]}
                       for i, n, s, c, d, z in core.STRUCTURES],
        "example": search.EXAMPLE,
    }


def seed(text):
    return str(core.parse_seed(text))


def place(text):
    got = core.parse_place(text)
    if not got:
        raise phone.Problem("Type two numbers, like 120 -340.")
    return got


def _tile(w, level, tx, tz):
    bpp = 2.0 ** level
    scale = 1 if bpp <= 1 else max(s for s in (4, 16, 64, 256) if s <= max(bpp, 4))
    blocks = TILE * bpp
    cells = max(1, int(blocks / scale))
    rgb = core.biome_rgb(w["mc"], cells, cells, math.floor(tx * blocks / scale), math.floor(tz * blocks / scale),
                         scale, w["dim"], w["large"], _seed(w), w["y"])
    if rgb is None:
        return None
    out = bytearray(len(rgb))         # a .bmp: quick to make, and every browser draws it
    out[0::3], out[1::3], out[2::3] = rgb[2::3], rgb[1::3], rgb[0::3]
    return struct.pack("<2sIIIIiiHHIIiiII", b"BM", 54 + len(out), 0, 54, 40, cells, -cells, 1, 24, 0, len(out), 2835, 2835, 0, 0) + out


def serve(path, q):
    if path == "tile":
        w = {"seed": q["seed"], "mc": int(q["mc"]), "dim": int(q["dim"]), "large": q["large"] == "1", "y": int(q["y"])}
        got = _tile(w, int(q["level"]), int(q["x"]), int(q["z"]))
        return got and ("image/bmp", got)


def special(world):
    if world["dim"] != core.OVERWORLD:
        return {"spawn": None, "strongholds": []}
    return {"spawn": core.spawn(world["mc"], world["large"], _seed(world)),
            "strongholds": core.strongholds(world["mc"], world["large"], _seed(world), 128)}


def structures(world, cells):
    """cells: [[structure id, size, x, z], ...]"""
    return [core.structures(world["mc"], world["large"], _seed(world), i, x * size, z * size, (x + 1) * size, (z + 1) * size)
            for i, size, x, z in cells]


def slime(world, x, z, w, h):
    return [i for i, v in enumerate(core.slime_chunks(_seed(world), x, z, w, h)) if v]


def look(world, x, z):
    """What's at a block."""
    y = world["y"] if world["mc"] >= core.MC_1_18 else 63
    return {"biome": core.biome_name(world["mc"], core.biome_at(world["mc"], world["dim"], world["large"], _seed(world), x, y, z)),
            "slime": world["dim"] == core.OVERWORLD and bool(core.slime_chunks(_seed(world), x >> 4, z >> 4, 1, 1)[0])}


# ---- the finder ---------------------------------------------------------------------------

def choices(mc, dim):
    return {"biomes": [[i, n] for n, i in search.biomes(mc, dim)], "structures": [[i, n] for n, i in search.structures(mc, dim)]}


def problems(mc, dim, conds):
    msgs, hopeless = search.problems(mc, dim, conds)
    return {"messages": msgs, "hopeless": hopeless}


class _Search(search.Search):
    told = 0

    def on_found(self, seed_, x, z, sx, sz):
        phone.emit("found", {"seed": str(seed_), "x": x, "z": z, "spawn": [sx, sz]})

    def on_progress(self, tried):
        now = time.time()
        if now - self.told > 0.5:
            self.told = now
            phone.emit("tried", tried)
            phone.busy(f"{tried:,} seeds tried, {self.matches} found")

    def on_done(self, message):
        global _search
        _search = None
        phone.busy(None)
        phone.emit("done", {"tried": self.tried, "message": message})


def find(mc, large, dim, conds, area, mode, start, limit):
    global _search
    stop()
    # one core stays free, so the phone doesn't stutter
    _search = _Search(mc, large, dim, [tuple(c) for c in conds], area, mode, core.parse_seed(start or "0"), limit, max(1, (os.cpu_count() or 2) - 1))
    phone.busy("Looking for seeds")
    _search.run()


def stop():
    if _search:
        _search.stop()
