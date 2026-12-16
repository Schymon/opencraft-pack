package de.opencraft.wegpunkte;

import _959.server_waypoint.common.client.ClientConfig;
import _959.server_waypoint.common.client.WaypointClientMod;
import net.fabricmc.loader.api.FabricLoader;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;

/**
 * Schaltet bei jedem Spieler einmal „Show in-world waypoints“ von Server Waypoint (4.1.0) aus. Die Server-Wegpunkte
 * zeigt jetzt Diorama in der Welt (als Kopien dieses Addons); mit beiden Mods stünden sie doppelt da (Ticket #5).
 * Nur dieser eine Schalter, auf demselben Weg wie Server Waypoints Einstellungsseite: Setter (stellt auch den Renderer
 * um), dann saveConfig. Danach merkt sich eine Datei im config-Ordner, dass es geschehen ist: Wer den Schalter wieder
 * einschaltet, behält ihn.
 */
final class SwAnzeige {
    private static final Logger LOG = LoggerFactory.getLogger("opencraft_wegpunkte");
    static final String MERKER = "opencraft_wegpunkte.txt";

    private SwAnzeige() {
    }

    /** true: nichts mehr zu tun (eben erledigt oder schon früher). false: Server Waypoint ist noch nicht bereit. */
    static boolean einmalAusschalten() {
        Path merker = FabricLoader.getInstance().getConfigDir().resolve(MERKER);
        if (Files.exists(merker)) {
            return true;
        }
        WaypointClientMod mod = WaypointClientMod.getInstance();
        ClientConfig config = WaypointClientMod.getClientConfig();
        if (mod == null || config == null) {
            return false;
        }
        boolean warAn = config.isEnableWaypointRender();
        if (warAn) {
            config.setEnableWaypointRender(false);
            mod.saveConfig();
        }
        try {
            Files.writeString(merker, "Das Addon „OpenCraft Server Waypoints for Diorama“ hat am " + LocalDate.now()
                    + " bei Server Waypoint „Show in-world waypoints“ einmal ausgeschaltet"
                    + (warAn ? "" : " (war schon aus)") + ".\n"
                    + "Die Server-Wegpunkte zeigt Diorama in der Welt, mit beiden Mods stünden sie doppelt da.\n"
                    + "Solange diese Datei da ist, schaltet das Addon nichts mehr um. Wieder einschalten:\n"
                    + "Esc → Mods → Server Waypoint → Einstellungen → Show in-world waypoints.\n");
        } catch (IOException e) {
            LOG.warn("Server Waypoint: Merkdatei {} nicht geschrieben, beim nächsten Start wird erneut ausgeschaltet",
                    merker, e);
        }
        LOG.info(warAn ? "Server Waypoint: Anzeige in der Welt einmalig ausgeschaltet (Diorama zeigt die Server-Wegpunkte)"
                : "Server Waypoint: Anzeige in der Welt war schon aus");
        return true;
    }
}
