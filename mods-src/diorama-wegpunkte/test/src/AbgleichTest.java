import de.opencraft.wegpunkte.Abgleich;
import de.opencraft.wegpunkte.Soll;
import dev.diorama.api.BlockCoord;
import dev.diorama.api.DimensionId;
import dev.diorama.api.MapId;
import dev.diorama.api.NewWaypoint;
import dev.diorama.api.ResourceId;
import dev.diorama.api.Waypoint;
import dev.diorama.api.WaypointBatch;
import dev.diorama.api.WaypointUpdate;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/** Abgleich ohne Minecraft: nur die Addon-API aus dem Diorama-Jar. Aufruf über test/einheit.sh. */
public final class AbgleichTest {
    static final String ICH = "opencraft_wegpunkte";
    static int ok;
    static int fehl;

    record W(UUID id, String name, String initials, BlockCoord pos, DimensionId dimension, int rgb, Optional<String> folder,
             Kind kind, Optional<String> addedBy) implements Waypoint {
        public Optional<ResourceId> icon() { return Optional.empty(); }
        public boolean visible() { return true; }
        public MapId mapId() { return MapId.MAIN; }
    }

    static W unser(String name, String dim, int x, int y, int z, int rgb) {
        return new W(UUID.randomUUID(), name, "", BlockCoord.of(x, y, z), DimensionId.of(dim), rgb, Optional.empty(),
                Waypoint.Kind.MANUAL, Optional.of(ICH));
    }

    static void pruef(String name, boolean bed, Object info) {
        if (bed) { ok++; System.out.println("  OK    " + name); }
        else { fehl++; System.out.println("  FEHL  " + name + "  →  " + info); }
    }

    static List<Object> schritte(Abgleich.Plan p) { return new ArrayList<>(p.batch().steps()); }
    static long anzahl(Abgleich.Plan p, Class<?> art) { return p.batch().steps().stream().filter(art::isInstance).count(); }

    public static void main(String[] a) {
        String ow = "minecraft:overworld", ne = "minecraft:the_nether";
        List<Soll> drei = List.of(new Soll(ow, "Lager", 10, 64, -20, 0x00AA00, "LA"),
                new Soll(ow, "Spawn", 0, 70, 0, 0xFFFFFF, ""), new Soll(ne, "Portal", 5, 80, 5, 0xAA00AA, "P"));

        // A1 leer → drei neu, Dimension richtig, kein Ordner, Farbe, Kürzel
        Abgleich.Plan p = Abgleich.planen(drei, List.of(), ICH);
        List<NewWaypoint> neu = p.batch().steps().stream().filter(s -> s instanceof WaypointBatch.Add)
                .map(s -> ((WaypointBatch.Add) s).waypoint()).toList();
        pruef("A1 leeres Diorama → 3 neu, 0 geändert, 0 entfernt", p.neu() == 3 && p.geaendert() == 0 && p.entfernt() == 0
                && neu.size() == 3, p);
        NewWaypoint portal = neu.stream().filter(n -> n.name().equals("Portal")).findFirst().orElseThrow();
        pruef("A1 Portal im Nether, ohne Ordner (= Ordner der Dimension), Farbe, Kürzel P",
                portal.dimension().equals(DimensionId.NETHER) && portal.folder().isEmpty() && portal.rgb() == 0xAA00AA
                        && portal.initials().equals("P") && portal.pos().equals(BlockCoord.of(5, 80, 5)), portal);

        // A2 alles schon da → leerer Stapel
        List<Waypoint> da = List.of(unser("Lager", ow, 10, 64, -20, 0x00AA00), unser("Spawn", ow, 0, 70, 0, 0xFFFFFF),
                unser("Portal", ne, 5, 80, 5, 0xAA00AA));
        // Kürzel: unser() legt "" an, Soll hat "LA"/"P" → das wäre eine Änderung; für A2 Kürzel angleichen
        da = List.of(new W(UUID.randomUUID(), "Lager", "LA", BlockCoord.of(10, 64, -20), DimensionId.OVERWORLD, 0x00AA00,
                        Optional.empty(), Waypoint.Kind.MANUAL, Optional.of(ICH)),
                unser("Spawn", ow, 0, 70, 0, 0xFFFFFF),
                new W(UUID.randomUUID(), "Portal", "P", BlockCoord.of(5, 80, 5), DimensionId.NETHER, 0xAA00AA,
                        Optional.empty(), Waypoint.Kind.MANUAL, Optional.of(ICH)));
        p = Abgleich.planen(drei, da, ICH);
        pruef("A2 alles da → leerer Stapel", p.batch().isEmpty(), schritte(p));

        // A3 Lager verschoben → genau ein Update, nur Position
        List<Soll> verschoben = List.of(new Soll(ow, "Lager", 11, 64, -20, 0x00AA00, "LA"), drei.get(1), drei.get(2));
        p = Abgleich.planen(verschoben, da, ICH);
        WaypointUpdate u = p.batch().steps().stream().filter(s -> s instanceof WaypointBatch.Update)
                .map(s -> ((WaypointBatch.Update) s).update()).findFirst().orElse(null);
        pruef("A3 verschoben → 1 Update (nur pos), sonst nichts", p.batch().steps().size() == 1 && u != null
                && u.pos().equals(Optional.of(BlockCoord.of(11, 64, -20))) && u.name().isEmpty() && u.rgb().isEmpty()
                && u.visible().isEmpty() && u.folder().isEmpty(), schritte(p));

        // A4 Spawn am Server gelöscht → genau ein Remove mit dessen ID
        p = Abgleich.planen(List.of(drei.get(0), drei.get(2)), da, ICH);
        UUID spawnId = da.get(1).id();
        pruef("A4 am Server entfernt → 1 Remove (Spawn)", p.batch().steps().size() == 1 && anzahl(p, WaypointBatch.Remove.class) == 1
                && ((WaypointBatch.Remove) p.batch().steps().get(0)).id().equals(spawnId), schritte(p));

        // A5 Wegpunkte anderer bleiben: Spieler (gleicher Name), anderes Addon, Server-Ordner (OTHER), Tod
        List<Waypoint> fremd = new ArrayList<>(da);
        fremd.add(new W(UUID.randomUUID(), "Lager", "", BlockCoord.of(1, 1, 1), DimensionId.OVERWORLD, 0x123456,
                Optional.empty(), Waypoint.Kind.MANUAL, Optional.empty()));
        fremd.add(new W(UUID.randomUUID(), "Spawn", "", BlockCoord.of(2, 2, 2), DimensionId.OVERWORLD, 0x123456,
                Optional.empty(), Waypoint.Kind.MANUAL, Optional.of("anderes_addon")));
        fremd.add(new W(UUID.randomUUID(), "Lager", "", BlockCoord.of(10, 64, -20), DimensionId.OVERWORLD, 0x123456,
                Optional.of("server"), Waypoint.Kind.OTHER, Optional.empty()));
        fremd.add(new W(UUID.randomUUID(), "Tod", "", BlockCoord.of(3, 3, 3), DimensionId.OVERWORLD, 0x123456,
                Optional.empty(), Waypoint.Kind.DEATH, Optional.empty()));
        p = Abgleich.planen(List.of(), fremd, ICH);
        List<UUID> entfernt = p.batch().steps().stream().filter(s -> s instanceof WaypointBatch.Remove)
                .map(s -> ((WaypointBatch.Remove) s).id()).toList();
        pruef("A5 Server leer → nur die 3 eigenen weg, Spieler/Addon/Server-Ordner/Tod bleiben",
                entfernt.size() == 3 && entfernt.containsAll(da.stream().map(Waypoint::id).toList())
                        && p.batch().steps().size() == 3, schritte(p));
        p = Abgleich.planen(drei, fremd, ICH);
        pruef("A5b mit gleichnamigen fremden → kein Schritt (eigene passen schon)", p.batch().isEmpty(), schritte(p));

        // A6 eigener doppelt (z. B. Kopie von Hand) → eins weg
        List<Waypoint> doppelt = new ArrayList<>(da);
        W zweites = new W(UUID.randomUUID(), "Lager", "LA", BlockCoord.of(10, 64, -20), DimensionId.OVERWORLD, 0x00AA00,
                Optional.empty(), Waypoint.Kind.MANUAL, Optional.of(ICH));
        doppelt.add(zweites);
        p = Abgleich.planen(drei, doppelt, ICH);
        pruef("A6 eigener doppelt → 1 Remove (das zweite)", p.batch().steps().size() == 1
                && ((WaypointBatch.Remove) p.batch().steps().get(0)).id().equals(zweites.id()), schritte(p));

        // A7 vom Spieler umbenannte Kopie → alte weg, neu angelegt
        List<Waypoint> umbenannt = new ArrayList<>(da);
        W alt = new W(da.get(1).id(), "Mein Spawn", "", BlockCoord.of(0, 70, 0), DimensionId.OVERWORLD, 0xFFFFFF,
                Optional.empty(), Waypoint.Kind.MANUAL, Optional.of(ICH));
        umbenannt.set(1, alt);
        p = Abgleich.planen(drei, umbenannt, ICH);
        pruef("A7 umbenannte Kopie → 1 neu (Spawn), 1 Remove (Mein Spawn)", p.neu() == 1 && p.entfernt() == 1
                && p.batch().steps().size() == 2, schritte(p));

        // A8 Übersprungenes: zu lang, Dimension kaputt, doppelt in einer Dimension, leer; Farbe mit Alpha, Kürzel zu lang
        List<Soll> schief = List.of(new Soll(ow, "x".repeat(33), 0, 0, 0, 0, ""), new Soll("Kaputt Dim", "A", 0, 0, 0, 0, ""),
                new Soll(ow, "Lager", 10, 64, -20, 0x00AA00, ""), new Soll(ow, " Lager ", 1, 2, 3, 0, ""),
                new Soll(ow, "  ", 0, 0, 0, 0, ""), new Soll(ne, "Lager", 9, 9, 9, 0xFF112233, "ABCDE"));
        p = Abgleich.planen(schief, List.of(), ICH);
        NewWaypoint netherLager = p.batch().steps().stream().filter(s -> s instanceof WaypointBatch.Add)
                .map(s -> ((WaypointBatch.Add) s).waypoint()).filter(n -> n.dimension().equals(DimensionId.NETHER))
                .findFirst().orElse(null);
        pruef("A8 4 übersprungen (lang, Dimension, doppelt, leer), 2 neu (Lager Oberwelt + Nether)",
                p.uebersprungen().size() == 4 && p.neu() == 2, p.uebersprungen());
        pruef("A8 Farbe ohne Alpha (0x112233), Kürzel ABCDE → leer", netherLager != null && netherLager.rgb() == 0x112233
                && netherLager.initials().isEmpty(), netherLager);

        System.out.println("Einheitentest Abgleich: " + ok + " OK, " + fehl + " FEHL");
        System.exit(fehl == 0 ? 0 : 1);
    }
}
