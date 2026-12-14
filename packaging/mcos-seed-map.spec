Name:           mcos-seed-map
Version:        %{?app_version}%{!?app_version:0.1.0}
Release:        1%{?dist}
Summary:        Find Minecraft seeds with the spot you want, and map them in 2D and 3D
License:        GPL-3.0-or-later AND MIT
URL:            https://github.com/MCOperatingSystem/seed-map
Source0:        %{name}-%{version}.tar.gz
BuildRequires:  gcc
BuildRequires:  make
BuildRequires:  desktop-file-utils
Requires:       python3
Requires:       python3-pyqt6
Requires:       python3-pyopengl
Requires:       python3-numpy

%global debug_package %{nil}

%description
Describe one spot (in a mushroom island, a jungle within 300 blocks, spawn within
500, a stronghold right below...) and Seed Map searches seeds for one that has it.
Then see any seed on an offline map with biomes, structures and slime chunks, or
look at the land in 3D. Minecraft Java Edition 1.7 to the newest release.

%prep
%autosetup

%build
make CFLAGS="%{optflags}"

%install
packaging/install.sh %{buildroot} %{_licensedir}/%{name}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/mcos-seed-map.desktop

%files
%license %{_licensedir}/%{name}/
%doc README.md
%{_bindir}/mcos-seed-map
%{_datadir}/mcos-seed-map/
%{_prefix}/lib/mcos-seed-map/
%{_datadir}/applications/mcos-seed-map.desktop
