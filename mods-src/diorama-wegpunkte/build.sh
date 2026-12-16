#!/usr/bin/env bash
# Baut opencraft-wegpunkte-1.0.0.jar (Client-Mod im Pack, Addon für Diorama). Braucht aus PrismLauncher: JDK, das
# 26.3-Client-Jar samt Bibliotheken laut Prism-Meta, Fabric Loader 0.19.5 und aus der Instanz OpenCraft die Jars von
# Diorama (enthält die Addon-API), Server Waypoint und Fabric API (nur zum Übersetzen, nichts davon kommt ins Jar).
# Ziel: $ZIEL, sonst pack/mods/. Reproduzierbar: feste Zeit, sortierte Einträge, kein Manifest. Danach packwiz refresh.
set -euo pipefail
cd "$(dirname "$0")"
prism="${PRISM:-$HOME/.local/share/PrismLauncher}"
jdk="${JDK:-$prism/java/java-runtime-epsilon/bin}"
lib="$prism/libraries"
mods="${MODS:-$prism/instances/OpenCraft/minecraft/mods}"
ziel="${ZIEL:-../../pack/mods/opencraft-wegpunkte-1.0.0.jar}"
client="$lib/com/mojang/minecraft/26.3/minecraft-26.3-client.jar"
loader="$lib/net/fabricmc/fabric-loader/0.19.5/fabric-loader-0.19.5.jar"
diorama=$(find "$mods" -maxdepth 1 -name 'diorama-0.13.0+26.3.jar' | head -1)
sw=$(find "$mods" -maxdepth 1 -name 'server_waypoint-4.1.0-fabric-mc26.3.jar' | head -1)
api=$(find "$mods" -maxdepth 1 -name 'fabric-api-0.169.0+26.3.jar' | head -1)
for f in "$client" "$loader" "$diorama" "$sw" "$api"; do
	test -f "$f" || { echo "fehlt: ${f:-Diorama, Server Waypoint oder Fabric API in $mods}" >&2; exit 1; }
done
mclibs=$(python3 -I -c '
import json, sys
for l in json.load(open(sys.argv[1]))["libraries"]:
    teile = l["name"].split(":")
    if len(teile) == 3 and "lwjgl" not in teile[0]:
        g, a, v = teile
        print("/".join([sys.argv[2], *g.split("."), a, v, a + "-" + v + ".jar"]))
' "$prism/meta/net.minecraft/26.3.json" "$lib" | while read -r f; do test -f "$f" && printf '%s:' "$f"; done)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
mkdir -p "$out/k" "$out/fapi"
# Fabric API liefert die Module als Jar im Jar; zum Übersetzen nur Lebenszyklus-Ereignisse und Basis
(cd "$out/fapi" && "$jdk/jar" --extract --file "$api" META-INF/jars/)
fapi=$(find "$out/fapi" -name 'fabric-lifecycle-events-v1-*.jar' -o -name 'fabric-api-base-*.jar' | LC_ALL=C sort | tr '\n' ':')
mapfile -t quellen < <(find src -name '*.java' | LC_ALL=C sort)
"$jdk/javac" --release 25 -proc:none -encoding UTF-8 -Xlint:all,-classfile,-processing -Werror \
	-cp "$mclibs$client:$loader:$fapi$diorama:$sw" -d "$out/k" "${quellen[@]}"
cp resources/* "$out/k/"
mkdir -p "$(dirname "$ziel")"
rm -f "$ziel"
mapfile -t dateien < <(cd "$out/k" && find . -type f | sed 's|^\./||' | LC_ALL=C sort)
args=()
for d in "${dateien[@]}"; do args+=(-C "$out/k" "$d"); done
"$jdk/jar" --create --no-manifest --date=2026-12-16T00:00:00Z --file "$ziel" "${args[@]}"
sha256sum "$ziel"
