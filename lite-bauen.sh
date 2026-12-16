#!/usr/bin/env bash
# Erzeugt pack-lite/ („OpenCraft Lite“) neu aus pack/. pack/ wird nur gelesen.
#   ./lite-bauen.sh        packwiz aus $PACKWIZ, sonst aus dem PATH
# Was rausfliegt: lite-ohne.txt. Was Lite dazu oder anders macht: lite/.
# Nach jeder Änderung an pack/ laufen lassen und pack-lite/ mit committen. Wiederholte Läufe ergeben dasselbe.
# pack-lite/ nie von Hand ändern: Der nächste Lauf überschreibt es.
set -euo pipefail
export LC_ALL=C.UTF-8

fehler() { printf 'lite-bauen: %s\n' "$*" >&2; exit 1; }

root=$(cd "$(dirname "$0")" && pwd)
cd "$root"

packwiz=${PACKWIZ:-$(command -v packwiz || true)}
[ -n "$packwiz" ] || packwiz=$HOME/audit/2026-12-10-opencraft-2/packwiz/bin/packwiz
[ -x "$packwiz" ] || fehler "packwiz fehlt (PACKWIZ=/pfad/zu/packwiz ./lite-bauen.sh)"
command -v jq > /dev/null || fehler "jq fehlt"
for f in pack/pack.toml pack/index.toml pack/options.txt pack/config/modpack_defaults/options.txt \
    lite-ohne.txt lite/options-lite.txt lite/sodium-extra-lite.json; do
    [ -f "$f" ] || fehler "$f fehlt"
done

# MoreCulling muss zur Sodium-Fassung des Hauptpacks passen, sonst startet Lite nicht:
# bis 1.9.1 läuft nur unter Sodium 0.9.2 oder älter, ab 1.9.2 braucht es mindestens 0.9.3-beta.2.
# Ohne die Datei (MoreCulling wieder entfernt) entfällt die Prüfung.
if [ -f lite/dateien/mods/moreculling.pw.toml ]; then
    sodium=$(sed -n 's/^filename = "sodium-fabric-\([0-9.]*\).*/\1/p' pack/mods/sodium.pw.toml)
    culling=$(sed -n 's/^filename = "moreculling-fabric-26\.3-\([0-9.]*\)\.jar"$/\1/p' lite/dateien/mods/moreculling.pw.toml)
    [ -n "$sodium" ] && [ -n "$culling" ] || fehler "Version von Sodium oder MoreCulling nicht lesbar"
    ab() { [ "$(printf '%s\n' "$2" "$1" | sort -V | head -n 1)" = "$2" ]; } # ab A B: A >= B
    if ab "$sodium" 0.9.3 && ! ab "$culling" 1.9.2; then
        fehler "Sodium $sodium braucht MoreCulling 1.9.2 oder neuer (lite/dateien/mods/moreculling.pw.toml ersetzen)"
    elif ! ab "$sodium" 0.9.3 && ab "$culling" 1.9.2; then
        fehler "MoreCulling $culling braucht Sodium ab 0.9.3, das Pack hat $sodium"
    fi
fi

# In einen Zwischenordner bauen: Bricht etwas ab, bleibt das bisherige pack-lite/ stehen.
neu=$(mktemp -d "$root/.pack-lite.XXXXXX")
trap 'rm -rf -- "$neu"' EXIT
cp -a pack/. "$neu/" # samt index.toml, damit preserve = true erhalten bleibt

# 1. Weglassen
resourcepacks_raus=()
while IFS= read -r zeile || [ -n "$zeile" ]; do
    eintrag=${zeile%%  \#*}
    eintrag=${eintrag%"${eintrag##*[![:space:]]}"}
    case $eintrag in
        '' | '#'*) continue ;;
        /* | *..*) fehler "lite-ohne.txt: unerlaubter Pfad: $eintrag" ;;
    esac
    [ -e "$neu/$eintrag" ] || fehler "lite-ohne.txt: $eintrag gibt es in pack/ nicht (umbenannt? Zeile anpassen)"
    case $eintrag in
        resourcepacks/*.pw.toml)
            datei=$(sed -n 's/^filename = "\(.*\)"$/\1/p' "$neu/$eintrag")
            [ -n "$datei" ] || fehler "$eintrag: kein filename"
            resourcepacks_raus+=("file/$datei")
            ;;
        resourcepacks/*/)
            ordner=${eintrag#resourcepacks/}
            resourcepacks_raus+=("file/${ordner%/}")
            ;;
    esac
    rm -rf -- "${neu:?}/${eintrag%/}"
done < lite-ohne.txt

# 2. Lite-eigene Dateien (z. B. zusätzliche Mods). Ohne solche Dateien gibt es den Ordner in Git nicht.
[ ! -d lite/dateien ] || cp -a lite/dateien/. "$neu/"

# 2b. Abwählbar in Lite: Bobby (Bighead 2026-12-16), Vorgabe an; ohne Updater-Fenster (-g) gilt die Vorgabe.
#     Die Fassung kommt aus pack/mods/bobby.pw.toml.
bobby=$neu/mods/bobby.pw.toml
[ -f "$bobby" ] || fehler "mods/bobby.pw.toml fehlt in pack/ (oder steht in lite-ohne.txt)"
! grep -q '^\[option\]' "$bobby" || fehler "mods/bobby.pw.toml hat schon einen [option]-Block"
cat >> "$bobby" << 'EOF'

[option]
optional = true
default = true
description = "Fernsicht: zeigt Gebiete, die du schon gesehen hast, auch weiter als 10 Chunks. Dafür die Sichtweite im Spiel höher stellen. Kostet etwas FPS, Arbeitsspeicher und Plattenplatz."
EOF

# 3. Voreinstellungen nur beim ersten Start. Der Mod Config Manager kopiert config/modpack_defaults/ ins
#    Spielverzeichnis, aber nur Dateien, die dort noch fehlen. Deshalb darf pack-lite/ dieselbe Datei nicht
#    zusätzlich direkt mitbringen: Der Installer würde sie vorher anlegen und später überschreiben.
vorgaben=$neu/config/modpack_defaults
mkdir -p "$vorgaben/config"

# options.txt: Erststart-Werte des Hauptpacks, darüber pack/options.txt (Tasten), darüber die Lite-Werte.
while IFS= read -r zeile; do
    case $zeile in '' | '#'*) continue ;; esac
    grep -q "^${zeile%%:*}:" pack/options.txt "$vorgaben/options.txt" ||
        fehler "lite/options-lite.txt: unbekannter Schlüssel ${zeile%%:*}"
done < lite/options-lite.txt
awk -F: '/^#/ || !/:/ { next }
    !($1 in wert) { reihe[++n] = $1 }
    { wert[$1] = $0 }
    END { for (i = 1; i <= n; i++) print wert[reihe[i]] }' \
    "$vorgaben/options.txt" pack/options.txt lite/options-lite.txt > "$neu/options.neu"

# Weggelassene Resourcepacks aus der Auswahl nehmen
raus=$(printf '%s\n' "${resourcepacks_raus[@]}" | jq -R . | jq -cs .)
auswahl=$(sed -n 's/^resourcePacks://p' "$neu/options.neu")
[ -n "$auswahl" ] || fehler "pack/options.txt: keine Zeile resourcePacks"
auswahl=$(jq -c --argjson raus "$raus" '. - $raus' <<< "$auswahl")
ZEILE="resourcePacks:$auswahl" awk '/^resourcePacks:/ { print ENVIRON["ZEILE"]; next } { print }' \
    "$neu/options.neu" > "$vorgaben/options.txt"
rm -- "$neu/options.neu" "$neu/options.txt"

# Sodium und Sodium Extra
mv -- "$neu/config/sodium-options.json" "$vorgaben/config/sodium-options.json"
jq -s '.[0] * .[1]' "$neu/config/sodium-extra-options.json" lite/sodium-extra-lite.json \
    > "$vorgaben/config/sodium-extra-options.json"
rm -- "$neu/config/sodium-extra-options.json"

# 4. Name (Version wie im Hauptpack) und Prüfsummen
sed -i 's/^name = .*/name = "OpenCraft Lite"/' "$neu/pack.toml"
grep -qx 'name = "OpenCraft Lite"' "$neu/pack.toml" || fehler "pack.toml: Name nicht gesetzt"
find "$neu" -mindepth 1 -type d -empty -delete
(cd "$neu" && "$packwiz" refresh)

chmod 755 "$neu"
rm -rf -- "${root:?}/pack-lite"
mv -- "$neu" "$root/pack-lite"
trap - EXIT

# Übersicht
zahl() { find "$1" -maxdepth 1 \( -name '*.pw.toml' -o -name '*.jar' \) | wc -l; }
printf 'pack-lite/ gebaut. Hauptpack -> Lite: Mods %s -> %s, Resourcepacks %s -> %s, Shaderpacks %s -> %s\n' \
    "$(zahl pack/mods)" "$(zahl pack-lite/mods)" \
    "$(zahl pack/resourcepacks)" "$(zahl pack-lite/resourcepacks)" \
    "$(zahl pack/shaderpacks)" "$([ -d pack-lite/shaderpacks ] && zahl pack-lite/shaderpacks || echo 0)"
