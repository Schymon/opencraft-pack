#!/usr/bin/env bash
# Einheitentest der Abgleich-Logik ohne Minecraft: braucht nur JDK und das Diorama-Jar (Addon-API). Baut die Klassen
# selbst (ohne Server Waypoint und Fabric, die nur SwQuelle und WegpunkteAddon brauchen).
set -euo pipefail
cd "$(dirname "$0")/.."
prism="${PRISM:-$HOME/.local/share/PrismLauncher}"
jdk="${JDK:-$prism/java/java-runtime-epsilon/bin}"
diorama=$(find "${MODS:-$prism/instances/OpenCraft/minecraft/mods}" -maxdepth 1 -name 'diorama-0.13.0+26.3.jar' | head -1)
test -f "$diorama" || { echo "Diorama-Jar fehlt" >&2; exit 1; }
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
"$jdk/javac" --release 25 -proc:none -encoding UTF-8 -Xlint:all,-classfile -cp "$diorama" -d "$out" \
	src/de/opencraft/wegpunkte/Soll.java src/de/opencraft/wegpunkte/Abgleich.java test/src/AbgleichTest.java
"$jdk/java" -cp "$out:$diorama" AbgleichTest
