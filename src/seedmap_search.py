# SPDX-License-Identifier: GPL-3.0-or-later
"""Looking for seeds that have a spot meeting every condition: what the finder's window
(seedmap_finder.py) and the phone app (phone/) share. No Qt here."""

import ctypes
import random
import threading

import seedmap_core as core

COND_BIOME, COND_STRUCTURE, COND_SPAWN, COND_SLIME = 1, 2, 3, 4
STRONGHOLD = -2
KINDS = [("Biome", COND_BIOME), ("Structure", COND_STRUCTURE), ("World spawn", COND_SPAWN),
         ("Slime chunk", COND_SLIME)]
BATCH = 16


class Cond(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_int), ("id", ctypes.c_int), ("dist", ctypes.c_int),
                ("count", ctypes.c_int)]


core.lib.sm_search.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                               ctypes.c_int, ctypes.c_int, ctypes.c_int,
                               ctypes.POINTER(ctypes.c_uint64), ctypes.c_int, ctypes.c_void_p,
                               ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                               ctypes.c_void_p]
core.lib.sm_biome_ids.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]


def biomes(mc, dim):
    buf = (ctypes.c_int * 256)()
    n = core.lib.sm_biome_ids(mc, dim, buf, 256)
    out = [(core.biome_name(mc, buf[i]), buf[i]) for i in range(n)]
    return sorted(out)


def structures(mc, dim):
    out = []
    if dim == core.OVERWORLD:
        out.append(("Stronghold", STRONGHOLD))
    for stype, name, _l, _c, sdim, _z in core.STRUCTURES:
        if sdim == dim and core.structure_in_version(stype, mc):
            out.append((name, stype))
    return out


def problems(mc, dim, conds):
    """(sentences about conditions that can't all be met, whether searching makes no sense)."""
    msgs, hopeless = [], False
    spawn = [c[2] for c in conds if c[0] == COND_SPAWN]
    sh = [c[2] for c in conds if c[0] == COND_STRUCTURE and c[1] == STRONGHOLD]
    if spawn and sh and mc >= core.lib.sm_version(b"1.9"):
        if min(spawn) + min(sh) < 1000:
            msgs.append("Strongholds are never closer than about 1,280 blocks to 0, 0 and the "
                        "world spawn is always close to 0, 0, so a spot this near to both "
                        "almost never exists. Try a bigger spawn distance (about 1,500).")
    if spawn and dim != core.OVERWORLD:
        hopeless = True
        msgs.append("The world spawn is in the Overworld: pick the Overworld for the spot.")
    if len({c[1] for c in conds if c[0] == COND_BIOME and c[2] == 0}) > 1:
        hopeless = True
        msgs.append("The spot can only be in one biome at a time (two biomes 'within 0').")
    if not conds:
        hopeless = True
        msgs.append("Add at least one condition.")
    return msgs, hopeless


# what to start with: mushroom fields, a jungle near, the world spawn near, a stronghold right below
EXAMPLE = [(COND_BIOME, 14, 0, 1), (COND_BIOME, 21, 300, 1), (COND_SPAWN, 0, 2000, 1),
           (COND_STRUCTURE, STRONGHOLD, 0, 1)]


class Search:
    """Searches on its own threads, which call on_found, on_progress and on_done."""

    def on_found(self, seed, x, z, spawn_x, spawn_z):
        pass

    def on_progress(self, tried):
        pass

    def on_done(self, message):
        pass

    def __init__(self, mc, large, dim, conds, area, mode, start, limit, threads):
        self.args = (mc, large, dim)
        self.conds = (Cond * len(conds))(*[Cond(*c) for c in conds])
        self.n = len(conds)
        self.area, self.mode, self.start, self.limit = area, mode, start, limit
        self.threads = threads
        self.stop_flag = threading.Event()
        self.cstop = ctypes.c_int(0)            # read by the C search, even mid-seed
        nw = threads if mode != "one" else 1
        self.done_n = (ctypes.c_int * nw)()      # seeds checked, per worker
        self.part = (ctypes.c_int * nw)()        # thousandths of the current seed's area
        self.matches = 0
        self.lock = threading.Lock()
        self.next_seq = start

    @property
    def tried(self):
        return sum(self.done_n)

    def current_part(self):
        """How far (0..1) the workers are, on average, through the seeds they are on."""
        return sum(self.part) / (1000.0 * len(self.part))

    def run(self):
        self.workers = [threading.Thread(target=self._work, args=(i,), daemon=True)
                        for i in range(len(self.done_n))]
        for w in self.workers:
            w.start()
        threading.Thread(target=self._watch, daemon=True).start()

    def stop(self):
        self.stop_flag.set()
        self.cstop.value = 1

    def _watch(self):
        for w in self.workers:
            w.join()
        self._report()

    def _report(self):
        self.on_progress(self.tried)
        if self.mode == "one":
            msg = "This seed has that spot." if self.matches else "This seed has no such spot in the area."
        elif self.stop_flag.is_set() and self.matches < self.limit:
            msg = "Stopped."
        else:
            msg = "Done."
        self.on_done(msg)

    def _work(self, i):
        mc, large, dim = self.args
        seeds = (ctypes.c_uint64 * BATCH)()
        info = (ctypes.c_int * (4 * BATCH))()
        state = ctypes.c_uint64(random.getrandbits(64))
        rand = 1
        while not self.stop_flag.is_set():
            if self.mode == "one":
                state.value, tries, rand = core.u64(self.start), 1, 0
                self.stop_flag.set()
            elif self.mode == "count":
                with self.lock:
                    state.value = core.u64(self.next_seq)
                    self.next_seq += BATCH
                tries, rand = BATCH, 0
            else:
                tries = BATCH
            n = core.lib.sm_search(mc, int(large), dim, self.conds, self.n, self.area, rand,
                                   ctypes.byref(state), tries, seeds, info, BATCH,
                                   ctypes.byref(self.cstop),
                                   ctypes.byref(self.done_n, 4 * i), ctypes.byref(self.part, 4 * i))
            with self.lock:
                for k in range(n):
                    if self.matches >= self.limit:
                        break
                    self.matches += 1
                    s = seeds[k]
                    s = s - (1 << 64) if s >= 1 << 63 else s
                    self.on_found(s, info[4 * k], info[4 * k + 1], info[4 * k + 2],
                                    info[4 * k + 3])
                if self.matches >= self.limit:
                    self.stop()
            self.on_progress(self.tried)
