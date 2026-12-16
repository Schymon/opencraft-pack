package de.opencraft.wegpunkte;

import dev.diorama.api.BlockCoord;
import dev.diorama.api.DimensionId;
import dev.diorama.api.NewWaypoint;
import dev.diorama.api.Waypoint;
import dev.diorama.api.WaypointBatch;
import dev.diorama.api.WaypointUpdate;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Rechnet aus den Server-Wegpunkten (Soll) und Dioramas Wegpunkten aus, was sich ändern muss. Ohne eigenen Zustand und
 * ohne Minecraft: Diorama hält die Kopien, erkennbar an {@code addedBy} = eigene Mod-ID. Andere Wegpunkte (die des
 * Spielers, Server-Ordner, Tode, Portale) werden nie angefasst, auch nicht bei gleichem Namen.
 */
public final class Abgleich {
    private Abgleich() {
    }

    /** Was {@link #planen} vorhat: der Stapel für {@code Waypoints.edit} und Zahlen fürs Log. */
    public record Plan(WaypointBatch batch, int neu, int geaendert, int entfernt, List<String> uebersprungen) {
    }

    private record Schluessel(DimensionId dimension, String name) {
    }

    public static Plan planen(List<Soll> soll, List<Waypoint> alle, String modId) {
        List<String> uebersprungen = new ArrayList<>();
        Map<Schluessel, Soll> gewollt = new LinkedHashMap<>();
        for (Soll s : soll) {
            String name = s.name() == null ? "" : s.name().strip();
            if (name.isEmpty() || name.length() > NewWaypoint.MAX_NAME_LENGTH) {
                uebersprungen.add("Name leer oder länger als " + NewWaypoint.MAX_NAME_LENGTH + ": " + s.name());
                continue;
            }
            DimensionId dimension;
            try {
                dimension = DimensionId.of(s.dimension());
            } catch (IllegalArgumentException | NullPointerException e) {
                uebersprungen.add("Dimension unbekannt: " + s.dimension() + " (" + name + ")");
                continue;
            }
            if (gewollt.putIfAbsent(new Schluessel(dimension, name), s) != null) {
                uebersprungen.add("Name doppelt in " + dimension + ": " + name);
            }
        }

        Map<Schluessel, Waypoint> unsere = new HashMap<>();
        List<UUID> weg = new ArrayList<>();
        for (Waypoint w : alle) {
            if (w.kind() != Waypoint.Kind.MANUAL || !w.addedBy().filter(modId::equals).isPresent()) {
                continue;
            }
            Schluessel k = new Schluessel(w.dimension(), w.name());
            if (!gewollt.containsKey(k) || unsere.containsKey(k)) {
                weg.add(w.id());     // nicht mehr am Server, umbenannt oder doppelt
            } else {
                unsere.put(k, w);
            }
        }

        WaypointBatch.Builder stapel = WaypointBatch.builder();
        int neu = 0;
        int geaendert = 0;
        for (Map.Entry<Schluessel, Soll> e : gewollt.entrySet()) {
            Soll s = e.getValue();
            BlockCoord pos = BlockCoord.of(s.x(), s.y(), s.z());
            int rgb = s.rgb() & 0xFFFFFF;
            String initialen = initialen(s.initials());
            Waypoint w = unsere.get(e.getKey());
            if (w == null) {
                stapel.add(NewWaypoint.builder(e.getKey().name(), e.getKey().dimension(), pos)
                        .rgb(rgb).initials(initialen).build());
                neu++;
                continue;
            }
            WaypointUpdate.Builder u = WaypointUpdate.builder();
            boolean anders = false;
            if (!w.pos().equals(pos)) {
                u.pos(pos);
                anders = true;
            }
            if (w.rgb() != rgb) {
                u.rgb(rgb);
                anders = true;
            }
            if (!w.initials().equals(initialen)) {
                u.initials(initialen);
                anders = true;
            }
            if (anders) {          // Sichtbarkeit und Ordner, die der Spieler gewählt hat, bleiben
                stapel.update(w.id(), u.build());
                geaendert++;
            }
        }
        for (UUID id : weg) {
            stapel.remove(id);
        }
        return new Plan(stapel.build(), neu, geaendert, weg.size(), List.copyOf(uebersprungen));
    }

    /** Kürzel von Server Waypoint, wenn Diorama es nimmt (bis 4 Zeichen), sonst leer: Diorama bildet es dann selbst. */
    static String initialen(String roh) {
        String s = roh == null ? "" : roh.strip();
        if (s.isEmpty() || s.length() > NewWaypoint.MAX_INITIALS) {
            return "";
        }
        try {
            NewWaypoint.builder("x", DimensionId.OVERWORLD, BlockCoord.of(0, 0, 0)).initials(s);
            return s;
        } catch (IllegalArgumentException e) {
            return "";
        }
    }
}
