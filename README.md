# Seed Map

Find Minecraft Java Edition seeds that have the spot you want, then look at any seed
on a map. Everything is worked out on your computer, with no internet. Made
for MC OS and available in the MCOS Store.

## Find seeds

Describe **one spot** in the world with as many conditions as you like, and Seed Map
looks through seeds until it finds ones where a single place has all of them. For
example:

- the spot is in **Mushroom Fields**
- **Jungle** within 300 blocks
- **world spawn** within 500 blocks
- a **stronghold** within 0 blocks (right below it)

Distances are measured across the ground: height does not count. Conditions can be a
biome (at the spot or within a distance), a structure (at least N of them within a
distance), the world spawn or a slime chunk. Search random seeds, seeds counting up
from a number, or just one seed to find where in that world such a spot is. It uses
all your CPU cores, and double-clicking a result opens it on the map with the spot
marked. Seed Map warns about conditions that can't happen together (strongholds are
never near 0, 0, so "spawn within 500 and a stronghold right below" almost never
exists).

## Map

- Biomes for any seed, version and dimension, with large biomes and (1.18 and later)
  the height you look at, since caves are biomes too.
- Villages, temples, witch huts, igloos, outposts, mansions, monuments, ocean ruins,
  shipwrecks, buried treasure, ruined portals, ancient cities, trail ruins, trial
  chambers, strongholds, the world spawn, nether fortresses, bastions and end cities.
- Slime chunks and chunk lines when zoomed in.
- Hover to see the biome and coordinates, right-click to copy coordinates or a
  `/tp` command, save the map as a picture.
- **My worlds** reads the seed and version of your own worlds (`.minecraft`, Prism
  Launcher, the MC OS launcher and server), or any `level.dat`.

## Versions

1.7 to 1.21.4 exactly; 1.21.5 to 26.x use 1.21.4's world generation for these biomes
and structures.

## Install

**Windows:** run `mcos-seed-map-VERSION-windows-setup.exe` from [Releases](../../releases/latest).
On a PC with an ARM processor (Snapdragon), take `mcos-seed-map-VERSION-windows-arm64-setup.exe`.

**Mac (not tested):** `mcos-seed-map-VERSION-mac-apple-silicon-untested.dmg`, or `mac-intel` for an Intel Mac, from
[Releases](../../releases/latest). Nobody has tried it on a real Mac, so parts of it may not work. macOS 14 or newer; the first
time, allow it in System Settings > Privacy & Security.

**Linux:** From the MCOS Store, or download the package for your system from the latest
release: `.pkg.tar.zst` (Arch, MC OS), `.rpm` (Fedora) or `.deb` (Debian, Ubuntu).

## Build from source

The MCOS Store's advanced mode can build the newest code before it is released:
`mcos-build.json` lists what it needs and `packaging/mcos-build.sh` builds the package.

## Develop

    make                                    # builds build/libmcos-seedmap.so
    python3 -m unittest discover -s tests   # tests
    src/mcos-seed-map                       # runs it from the checkout

Needs a C compiler, Python 3 and PyQt6. Every push to `main` builds
the packages and publishes them as release `v<VERSION>.<build number>`.

## Credits

World generation by [cubiomes](https://github.com/Cubitect/cubiomes) (MIT, in
`vendor/cubiomes`). Seed Map itself is GPL-3.0-or-later.

## On a phone

The finder and the map as an Android app (`phone/`): install it with MCOS Updater, or take
`seed-map-VERSION.apk` from the releases. To try its screens on a computer, see
[the MCOS phone kit](https://github.com/Kinggregv2/MCOS-store/tree/main/phone-kit).
