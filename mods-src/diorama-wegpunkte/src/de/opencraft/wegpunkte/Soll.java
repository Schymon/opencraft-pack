package de.opencraft.wegpunkte;

/** Ein Wegpunkt, wie Server Waypoint ihn dem Client geschickt hat: Dimension als {@code namespace:pfad}, Farbe 0xRRGGBB. */
public record Soll(String dimension, String name, int x, int y, int z, int rgb, String initials) {
}
