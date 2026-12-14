#!/usr/bin/bash
# Builds Seed Map's .deb (Debian, Ubuntu) into out/.  Usage: build-deb.sh VERSION
set -euo pipefail
version=$1
make
root=$(mktemp -d)
chmod 755 "$root"
packaging/install.sh "$root" /usr/share/doc/mcos-seed-map
mv "$root/usr/share/doc/mcos-seed-map/LICENSE" "$root/usr/share/doc/mcos-seed-map/copyright"
arch=$(dpkg --print-architecture)
mkdir -p "$root/DEBIAN"
cat > "$root/DEBIAN/control" <<CONTROL
Package: mcos-seed-map
Version: $version-1
Architecture: $arch
Maintainer: MC OS <noreply@github.com>
Depends: libc6, python3, python3-pyqt6, python3-opengl, python3-numpy
Section: games
Priority: optional
Homepage: https://github.com/MCOperatingSystem/seed-map
Description: Find Minecraft seeds with the spot you want, and map them in 2D and 3D
 Describe one spot (in a mushroom island, a jungle within 300 blocks, spawn
 within 500, a stronghold right below...) and Seed Map searches seeds for one
 that has it. Then see any seed on an offline map with biomes, structures and
 slime chunks, or look at the land in 3D.
CONTROL
mkdir -p out
dpkg-deb --root-owner-group --build "$root" "out/mcos-seed-map_${version}-1_${arch}.deb"
rm -rf "$root"
