package de.opencraft.wegpunktetest;

import dev.diorama.api.DioramaAddon;
import dev.diorama.api.DioramaApi;
import dev.diorama.api.Waypoint;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;

/**
 * Nur für test/echt.py: Dioramas Sicht für die Prüfungen. Die API zeigt die Wegpunkte des Spielers; die Server-Wegpunkte
 * von Diorama hält Diorama nur im Speicher (nicht in waypoints.json), sie werden hier per Reflexion gelesen.
 */
public final class Sicht implements DioramaAddon {
    static volatile DioramaApi api;

    @Override
    public void onReady(DioramaApi diorama) {
        api = diorama;
    }

    /** Name|Kind|addedBy|Ordner|Dimension je Wegpunkt der API, sortiert; null ohne Welt. */
    static List<String> apiListe() {
        DioramaApi a = api;
        if (a == null || a.world().isEmpty()) {
            return null;
        }
        List<String> out = new ArrayList<>();
        for (Waypoint w : a.waypoints().all()) {
            out.add(w.name() + "|" + w.kind() + "|" + w.addedBy().orElse("-") + "|" + w.folder().orElse("-") + "|"
                    + w.dimension());
        }
        out.sort(null);
        return out;
    }

    /**
     * Server Waypoints Anzeige in der Welt zur Laufzeit: Schalter in seiner Client-Config und Zustand seines Renderers
     * (privates Feld DISABLED). null, solange Server Waypoint keine Config geladen hat.
     */
    static String swWelt() throws ReflectiveOperationException {
        Object cfg = Class.forName("_959.server_waypoint.common.client.WaypointClientMod").getMethod("getClientConfig")
                .invoke(null);
        if (cfg == null) {
            return null;
        }
        Field aus = Class.forName("_959.server_waypoint.common.client.render.OptimizedWaypointRenderer")
                .getDeclaredField("DISABLED");
        aus.setAccessible(true);
        return "config=" + cfg.getClass().getMethod("isEnableWaypointRender").invoke(cfg) + " renderer="
                + !aus.getBoolean(null);
    }

    /** Namen der Server-Wegpunkte, die Diorama vom Server bekommen hat, sortiert. */
    static List<String> serverWegpunkte() throws ReflectiveOperationException {
        Class<?> k = Class.forName("dev.diorama.waypoint.ServerWaypoints");
        Method alle = k.getDeclaredMethod("all");
        alle.setAccessible(true);
        Class<?> wp = Class.forName("dev.diorama.waypoint.Waypoint");
        Field name = wp.getField("name");
        Field dim = wp.getField("dimension");
        List<String> out = new ArrayList<>();
        for (Object w : (List<?>) alle.invoke(null)) {
            out.add(name.get(w) + "|" + dim.get(w));
        }
        out.sort(null);
        return out;
    }
}
