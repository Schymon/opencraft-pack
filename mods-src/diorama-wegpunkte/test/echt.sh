#!/usr/bin/env bash
# Echter Test (lokaler Server + unsichtbarer Client), offline: eigener Netz- und Mount-Namensraum mit leerem X11-Ordner,
# damit Xwayland im virtuellen KWin starten kann und nichts die echte Sitzung berührt. Ausgabe: $AUSGABE/letzter-lauf/.
set -euo pipefail
cd "$(dirname "$0")"
export AUSGABE="${AUSGABE:-$HOME/audit/$(date +%F)-opencraft/diorama-wegpunkte}"
mkdir -p "$AUSGABE"
exec unshare -rnm sh -c 'mount -t tmpfs -o mode=1777 tmpfs /tmp/.X11-unix && ip link set lo up && exec python3 -B echt.py'
