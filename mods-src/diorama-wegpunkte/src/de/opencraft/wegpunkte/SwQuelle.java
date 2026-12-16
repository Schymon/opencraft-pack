package de.opencraft.wegpunkte;

import _959.server_waypoint.common.client.WaypointClientMod;
import _959.server_waypoint.core.waypoint.SimpleWaypoint;
import _959.server_waypoint.core.waypoint.WaypointList;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Optional;

/**
 * Liest, was Server Waypoint (4.1.0) dem Client geschickt hat. Server Waypoint hat dafür keine öffentliche Schnittstelle;
 * die Lesezugriffe auf seine Klassen stehen nur hier (den Anzeige-Schalter setzt {@link SwAnzeige}). Leer, solange
 * er nicht fertig abgeglichen hat: „noch keine Daten“ darf nie wie „keine Wegpunkte“ aussehen, sonst würden alle
 * Kopien gelöscht.
 */
final class SwQuelle {
    private SwQuelle() {
    }

    static Optional<List<Soll>> lesen() {
        if (WaypointClientMod.getNetworkState() != WaypointClientMod.ClientNetworkState.SYNC_FINISHED) {
            return Optional.empty();
        }
        WaypointClientMod mod = WaypointClientMod.getInstance();
        if (mod == null) {
            return Optional.empty();
        }
        List<Soll> alle = new ArrayList<>();
        for (String dimension : mod.getDimensionNames()) {
            List<WaypointList> listen = mod.getWaypointListsByDimensionName(dimension);
            if (listen == null) {
                continue;
            }
            for (WaypointList liste : listen) {
                for (SimpleWaypoint w : liste.simpleWaypoints()) {
                    alle.add(new Soll(dimension, w.displayName(), w.x(), w.y(), w.z(), w.rgb(), w.initials()));
                }
            }
        }
        alle.sort(Comparator.comparing(Soll::dimension).thenComparing(Soll::name)
                .thenComparingInt(Soll::x).thenComparingInt(Soll::y).thenComparingInt(Soll::z));
        return Optional.of(List.copyOf(alle));
    }
}
