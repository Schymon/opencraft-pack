#!/usr/bin/env bash
# Baut den Testhelfer nach $1 (nur für test/echt.py, nie ins Pack). Gleiche Quellen wie ../../build.sh.
set -euo pipefail
cd "$(dirname "$0")"
ziel=${1:?Ziel-Jar}
prism="${PRISM:-$HOME/.local/share/PrismLauncher}"
jdk="${JDK:-$prism/java/java-runtime-epsilon/bin}"
lib="$prism/libraries"
mods="${MODS:-$prism/instances/OpenCraft/minecraft/mods}"
api=$(find "$mods" -maxdepth 1 -name 'fabric-api-0.169.0+26.3.jar' | head -1)
diorama=$(find "$mods" -maxdepth 1 -name 'diorama-0.13.0+26.3.jar' | head -1)
test -f "$api" && test -f "$diorama" || { echo "Fabric API oder Diorama fehlt in $mods" >&2; exit 1; }
client="$lib/com/mojang/minecraft/26.3/minecraft-26.3-client.jar"
loader="$lib/net/fabricmc/fabric-loader/0.19.5/fabric-loader-0.19.5.jar"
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
(cd "$out/fapi" && "$jdk/jar" --extract --file "$api" META-INF/jars/)
fapi=$(find "$out/fapi" -name 'fabric-lifecycle-events-v1-*.jar' -o -name 'fabric-api-base-*.jar' | LC_ALL=C sort | tr '\n' ':')
"$jdk/javac" --release 25 -proc:none -encoding UTF-8 -cp "$mclibs$client:$loader:$fapi:$diorama" -d "$out/k" \
	src/de/opencraft/wegpunktetest/Helfer.java src/de/opencraft/wegpunktetest/Sicht.java
cp fabric.mod.json "$out/k/"
"$jdk/jar" --create --no-manifest --file "$ziel" -C "$out/k" .
