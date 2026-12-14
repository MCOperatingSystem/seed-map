#!/usr/bin/bash
# Installs Seed Map into DESTDIR (used by the .rpm, .deb and Arch builds).
# Run from the repository after `make`.  Usage: install.sh DESTDIR LICENSEDIR
set -euo pipefail
dest=$1
licdir=$2
install -Dm755 src/mcos-seed-map "$dest/usr/bin/mcos-seed-map"
install -Dm644 -t "$dest/usr/share/mcos-seed-map" src/seedmap_*.py
install -Dm755 build/libmcos-seedmap.so "$dest/usr/lib/mcos-seed-map/libmcos-seedmap.so"
install -Dm644 data/mcos-seed-map.desktop "$dest/usr/share/applications/mcos-seed-map.desktop"
install -Dm644 LICENSE "$dest$licdir/LICENSE"
install -Dm644 vendor/cubiomes/LICENSE "$dest$licdir/cubiomes-LICENSE"
