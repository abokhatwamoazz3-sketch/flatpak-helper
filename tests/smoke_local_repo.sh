#!/bin/sh
# Real flatpak, no network: builds a made-up app (org.example.Editor) in a
# local repo, installs it for the current user, publishes 1.2.3 then 1.3.0,
# and checks fph against it. Uses a throwaway HOME. Needs: flatpak, gzip.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
export HOME="$W/home"
export PATH="$HOME/.local/bin:$PATH"
mkdir -p "$HOME" "$W/rt/files" "$W/rt/usr"
cd "$W"
fph() { python3 -m flatpak_helper "$@"; }
appinfo() {
  mkdir -p app/files/share/app-info/xmls
  printf '<?xml version="1.0"?>\n<components version="0.8" origin="flatpak"><component type="desktop"><id>org.example.Editor</id><name>Example Editor</name><summary>Test</summary><releases><release version="%s" timestamp="%s"/></releases></component></components>\n' "$1" "$2" \
    | gzip > app/files/share/app-info/xmls/org.example.Editor.xml.gz
}
publish() { flatpak build-export repo app stable >/dev/null; flatpak build-update-repo repo >/dev/null; }

printf '[Runtime]\nname=org.example.Platform\nruntime=org.example.Platform/x86_64/1\nsdk=org.example.Platform/x86_64/1\n' > rt/metadata
flatpak build-export --runtime repo rt 1 >/dev/null
flatpak remote-add --user --no-gpg-verify local "file://$W/repo"
flatpak install --user -y --noninteractive local org.example.Platform//1 >/dev/null
flatpak build-init app org.example.Editor org.example.Platform org.example.Platform 1 >/dev/null
mkdir -p app/files/bin app/files/share/applications
printf '#!/bin/sh\necho "editor got: $*"\n' > app/files/bin/editor
chmod +x app/files/bin/editor
printf '[Desktop Entry]\nName=Example Editor\nExec=editor %%U\nType=Application\n' > app/files/share/applications/org.example.Editor.desktop
flatpak build-finish app --command=editor >/dev/null
appinfo 1.2.3 1764547200; publish
flatpak install --user -y --noninteractive local org.example.Editor//stable >/dev/null
appinfo 1.3.0 1764633600; publish
flatpak update --user --appstream >/dev/null

cd "$ROOT"
fph updates | tee "$W/out"
grep -q "Example Editor  1.2.3 -> 1.3.0" "$W/out"

fph args set org.example.Editor -- --hello "two words"
grep '^Exec=.*org.example.Editor --hello "two words" @@u %U @@' "$HOME/.local/share/applications/org.example.Editor.desktop"
fph args show
fph args clear org.example.Editor
test ! -e "$HOME/.local/share/applications/org.example.Editor.desktop"

fph alias add org.example.Editor exampleeditor
grep -q 'exec flatpak run org.example.Editor "$@"' "$HOME/.local/bin/exampleeditor"
fph alias remove exampleeditor
test ! -e "$HOME/.local/bin/exampleeditor"

fph gl
fph doctor
echo "local repo smoke test passed"
