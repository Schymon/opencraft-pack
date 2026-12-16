package de.opencraft.wegpunkte;

import dev.diorama.api.DioramaAddon;
import dev.diorama.api.DioramaApi;
import dev.diorama.api.EditResult;
import dev.diorama.api.World;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.loader.api.FabricLoader;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.List;
import java.util.Optional;

/**
 * Legt die Server-Wegpunkte (Server Waypoint) in Diorama als normale Wegpunkte in den Ordner ihrer Dimension
 * (Oberwelt, Nether, End) und hält sie aktuell, so wie es Dioramas Addon-API für „Wegpunkte eines anderen Mods“
 * beschreibt: einmal je Sekunde lesen, nur bei Änderung einen Stapel schicken, bei „nicht angewandt“ später neu.
 * Ein Fehler (etwa nach einem Update von Server Waypoint) schaltet nur diesen Mod ab, nie das Spiel.
 * Schaltet außerdem einmal je Spieler die Anzeige von Server Waypoint in der Welt aus ({@link SwAnzeige}).
 */
public final class WegpunkteAddon implements DioramaAddon {
    private static final Logger LOG = LoggerFactory.getLogger("opencraft_wegpunkte");
    private static final int TAKT = 20;

    private DioramaApi api;
    private boolean aus;
    private boolean anzeigeErledigt;
    private int ticks;
    private List<Soll> zuletztGelesen;
    private World welt;
    private long revision = -1;
    private List<Soll> abgeglichen;
    private List<String> gemeldet = List.of();

    @Override
    public void onReady(DioramaApi api) {
        this.api = api;
        if (!FabricLoader.getInstance().isModLoaded("server_waypoint")) {
            LOG.info("Server Waypoint fehlt – nichts abzugleichen");
            return;
        }
        ClientTickEvents.END_CLIENT_TICK.register(client -> tick());
        LOG.info("Server-Wegpunkte → Diorama bereit (Diorama-API {})", api.apiVersion());
    }

    private void tick() {
        if (++ticks % TAKT != 0) {
            return;
        }
        if (!anzeigeErledigt) {
            try {
                anzeigeErledigt = SwAnzeige.einmalAusschalten();
            } catch (Throwable t) {
                anzeigeErledigt = true;     // eigener Fehlerweg: der Abgleich läuft weiter
                LOG.warn("Server Waypoint: Anzeige in der Welt nicht umgestellt", t);
            }
        }
        if (aus) {
            return;
        }
        try {
            schritt();
        } catch (Throwable t) {
            aus = true;
            LOG.error("Abgleich Server-Wegpunkte → Diorama abgeschaltet (bis zum Neustart)", t);
        }
    }

    private void schritt() {
        Optional<World> jetzt = api.world();
        Optional<List<Soll>> soll = jetzt.isPresent() ? SwQuelle.lesen() : Optional.empty();
        if (soll.isEmpty()) {
            zuletztGelesen = null;
            return;
        }
        // Erst handeln, wenn zwei Lesungen hintereinander gleich sind: kein Abgleich mitten in einer Übertragung.
        if (!soll.get().equals(zuletztGelesen)) {
            zuletztGelesen = soll.get();
            return;
        }
        long rev = api.waypoints().revision();
        if (jetzt.get().equals(welt) && rev == revision && soll.get().equals(abgeglichen)) {
            return;
        }
        Abgleich.Plan plan = Abgleich.planen(soll.get(), api.waypoints().all(), api.modId());
        if (!plan.uebersprungen().equals(gemeldet)) {
            gemeldet = plan.uebersprungen();
            gemeldet.forEach(s -> LOG.warn("übersprungen: {}", s));
        }
        if (!plan.batch().isEmpty()) {
            EditResult r = api.waypoints().edit(jetzt.get(), rev, plan.batch());
            if (!r.applied()) {
                return;     // inzwischen geändert: nächste Sekunde neu
            }
            LOG.info("Diorama abgeglichen: {} neu, {} geändert, {} entfernt{}", plan.neu(), plan.geaendert(),
                    plan.entfernt(), r.saved() ? "" : " (Speichern teils fehlgeschlagen, Diorama versucht es erneut)");
        }
        welt = jetzt.get();
        revision = api.waypoints().revision();
        abgeglichen = soll.get();
    }
}
