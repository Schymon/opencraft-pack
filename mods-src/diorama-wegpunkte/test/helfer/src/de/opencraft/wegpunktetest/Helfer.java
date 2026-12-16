package de.opencraft.wegpunktetest;

import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.ConnectScreen;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.client.multiplayer.ServerData;
import net.minecraft.client.multiplayer.resolver.ServerAddress;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Nur für test/echt.py, kommt nie ins Pack: schreibt Bildschirm/Ladezustand ins Log, sobald er wechselt, und verbindet
 * zu -Doc.ziel=host:port, sobald das Titelmenü da ist (Quick Play allein kam im unsichtbaren Client nicht an). Schreibt
 * außerdem Dioramas Sicht ({@link Sicht}) ins Log, sobald sie sich ändert: "[helfer] api …", "[helfer] server …" und
 * "[helfer] swwelt …" (Anzeige von Server Waypoint in der Welt).
 */
public final class Helfer implements ClientModInitializer {
    private static final Logger LOG = LoggerFactory.getLogger("oc_test_helfer");
    private String zuletzt = "";
    private boolean verbunden;
    private int ticks;
    private String apiZuletzt = "";
    private String serverZuletzt = "";
    private String swZuletzt = "";

    @Override
    public void onInitializeClient() {
        ClientTickEvents.END_CLIENT_TICK.register(this::tick);
        LOG.info("[helfer] bereit, Ziel {}", System.getProperty("oc.ziel"));
    }

    private void tick(Minecraft mc) {
        if (++ticks % 10 != 0) {
            return;
        }
        Screen s = mc.gui.screen();
        String jetzt = "screen=" + (s == null ? "-" : s.getClass().getSimpleName()) + " overlay="
                + (mc.gui.overlay() == null ? "-" : mc.gui.overlay().getClass().getSimpleName()) + " geladen="
                + mc.isGameLoadFinished() + " welt=" + (mc.level != null);
        if (!jetzt.equals(zuletzt)) {
            zuletzt = jetzt;
            LOG.info("[helfer] {}", jetzt);
        }
        sicht();
        String ziel = System.getProperty("oc.ziel");
        if (ziel != null && !verbunden && s instanceof TitleScreen && mc.gui.overlay() == null) {
            verbunden = true;
            LOG.info("[helfer] verbinde zu {}", ziel);
            ConnectScreen.startConnecting(s, mc, ServerAddress.parseString(ziel),
                    new ServerData("Test", ziel, ServerData.Type.OTHER), false, null);
        }
    }

    private void sicht() {
        String a = String.valueOf(Sicht.apiListe());
        if (!a.equals(apiZuletzt)) {
            apiZuletzt = a;
            LOG.info("[helfer] api {}", a);
        }
        String s;
        try {
            s = String.valueOf(Sicht.serverWegpunkte());
        } catch (ReflectiveOperationException | RuntimeException e) {
            s = "FEHLER " + e;
        }
        if (!s.equals(serverZuletzt)) {
            serverZuletzt = s;
            LOG.info("[helfer] server {}", s);
        }
        String w;
        try {
            w = String.valueOf(Sicht.swWelt());
        } catch (ReflectiveOperationException | RuntimeException e) {
            w = "FEHLER " + e;
        }
        if (!w.equals(swZuletzt)) {
            swZuletzt = w;
            LOG.info("[helfer] swwelt {}", w);
        }
    }
}
