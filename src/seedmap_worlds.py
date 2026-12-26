# SPDX-License-Identifier: GPL-3.0-or-later
"""Finds Minecraft worlds on this computer and reads seed, version and name from level.dat."""

import glob
import gzip
import os
import struct
import sys

HOME = os.path.expanduser("~")
DATA = os.environ.get("XDG_DATA_HOME", os.path.join(HOME, ".local/share"))

# Folders that hold game folders (each with a saves/ folder) or saves folders.
SAVE_GLOBS = [
    os.path.join(HOME, ".minecraft/saves/*/level.dat"),
    os.path.join(DATA, "PrismLauncher/instances/*/*/saves/*/level.dat"),
    os.path.join(HOME, ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/instances/*/*/saves/*/level.dat"),
    os.path.join(DATA, "multimc/instances/*/*/saves/*/level.dat"),
    os.path.join(DATA, "mcos-launcher/instances/*/saves/*/level.dat"),
    os.path.join(DATA, "atlauncher/instances/*/saves/*/level.dat"),
    os.path.join(HOME, ".atlauncher/instances/*/saves/*/level.dat"),
    os.path.join(DATA, "mcos/server/*/level.dat"),
    os.path.join(DATA, "mcos/server/world/level.dat"),
]
if sys.platform == "win32":
    ROAMING = os.environ.get("APPDATA") or os.path.join(HOME, "AppData", "Roaming")
    SAVE_GLOBS = [os.path.join(ROAMING, p) for p in (
        ".minecraft/saves/*/level.dat", "PrismLauncher/instances/*/*/saves/*/level.dat",
        "ATLauncher/instances/*/saves/*/level.dat")]
elif sys.platform == "darwin":
    SUPPORT = os.path.join(HOME, "Library", "Application Support")
    SAVE_GLOBS = [os.path.join(SUPPORT, p) for p in (
        "minecraft/saves/*/level.dat", "PrismLauncher/instances/*/*/saves/*/level.dat",
        "ATLauncher/instances/*/saves/*/level.dat", "com.atlauncher.ATLauncher/instances/*/saves/*/level.dat")]


class NBTError(Exception):
    pass


def _read_nbt(data):
    pos = 0

    def take(n):
        nonlocal pos
        if pos + n > len(data):
            raise NBTError("level.dat is cut short")
        chunk = data[pos:pos + n]
        pos += n
        return chunk

    def string():
        (n,) = struct.unpack(">H", take(2))
        return take(n).decode("utf-8", "replace")

    def payload(tag):
        if tag == 1:
            return struct.unpack(">b", take(1))[0]
        if tag == 2:
            return struct.unpack(">h", take(2))[0]
        if tag == 3:
            return struct.unpack(">i", take(4))[0]
        if tag == 4:
            return struct.unpack(">q", take(8))[0]
        if tag == 5:
            return struct.unpack(">f", take(4))[0]
        if tag == 6:
            return struct.unpack(">d", take(8))[0]
        if tag == 7:
            (n,) = struct.unpack(">i", take(4))
            take(n)
            return None
        if tag == 8:
            return string()
        if tag == 9:
            sub = take(1)[0]
            (n,) = struct.unpack(">i", take(4))
            return [payload(sub) for _ in range(n)]
        if tag == 10:
            out = {}
            while True:
                t = take(1)[0]
                if t == 0:
                    return out
                name = string()
                out[name] = payload(t)
        if tag == 11:
            (n,) = struct.unpack(">i", take(4))
            take(4 * n)
            return None
        if tag == 12:
            (n,) = struct.unpack(">i", take(4))
            take(8 * n)
            return None
        raise NBTError(f"unknown NBT tag {tag}")

    if take(1)[0] != 10:
        raise NBTError("not an NBT compound")
    string()
    return payload(10)


def read_level(path):
    """dict with name, seed, version (e.g. '1.21.4' or ''), large (bool), path."""
    with open(path, "rb") as f:
        raw = f.read()
    try:
        raw = gzip.decompress(raw)
    except OSError:
        pass
    root = _read_nbt(raw)
    d = root.get("Data", root)
    wgs = d.get("WorldGenSettings") or {}
    seed = wgs.get("seed", d.get("RandomSeed"))
    if seed is None:
        raise NBTError("no seed in level.dat")
    version = (d.get("Version") or {}).get("Name", "")
    large = "largebiomes" in str(d.get("generatorName", "")).lower() or "large_biomes" in str(wgs)
    return {"name": d.get("LevelName") or os.path.basename(os.path.dirname(path)),
            "seed": seed, "version": version, "large": large, "path": path}


def find_worlds():
    seen, worlds = set(), []
    for pattern in SAVE_GLOBS:
        for path in glob.glob(pattern):
            real = os.path.realpath(path)
            if real in seen:
                continue
            seen.add(real)
            try:
                w = read_level(path)
            except (OSError, NBTError, struct.error):
                continue
            w["mtime"] = os.path.getmtime(path)
            worlds.append(w)
    worlds.sort(key=lambda w: -w["mtime"])
    return worlds
