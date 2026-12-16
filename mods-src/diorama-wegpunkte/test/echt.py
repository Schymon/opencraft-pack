#!/usr/bin/env python3
"""Echter Test des Addons: lokaler Server und unsichtbarer Client, offline. Aufruf nur über test/echt.sh.

Server: Fabric 0.19.5 + Minecraft 26.3 aus Prism, Fabric API, Server Waypoint 4.1.0, Diorama 0.13.0 (dieselben Jars wie
live, aus der Instanz OpenCraft) und Diorama-Pflicht (falls $PFLICHT da), Configs von Server Waypoint und Diorama aus
infra-vps main. Flache Wegwerf-Welt, Wegwerf-RCON-Passwort.
Client: dieselben drei Mods + das frisch gebaute Addon, Spieler OcTest offline, Fenster in einem virtuellen KWin
(eigene D-Bus-Sitzung, eigene Config-Ordner). Der Testhelfer (test/helfer, nie im Pack) verbindet, sobald das Titelmenü
da ist; Quick Play kam im unsichtbaren Client nicht an.
Ohne --offlineDeveloperMode wartet der 26.3-Client beim Laden endlos auf die Mojang-Dienste (Services Discovery).
Geprüft wird über Dioramas waypoints.json im Client, nicht über das Log des Addons; Dioramas eigene Server-Wegpunkte
(nur im Speicher) und die API-Sicht schreibt der Testhelfer ins Log. Der Client läuft dreimal: Vorlauf (Diorama nennt
die Welt beim allerersten Besuch anders; E10 Teil 1), dann E1–E6 (E10 Teil 2), dann E7–E9. Rund 3 Minuten.

  E0 Vorlauf, zweiter Beitritt, Welt nach Server-ID benannt
  E1 Beitritt → Lager, Spawn (Oberwelt), Portal (Nether) als normale Wegpunkte im Ordner der Dimension, Farbe von /wp
  E2 /wp add → neu   E3 /wp … set position → verschoben, gleiche ID   E4 /wp remove → weg   E5 End
  E6 Anzeigename geändert → Kopie heißt neu
  Client aus; in der Datei: Spieler-Wegpunkt „Lager“ (gleicher Name) dazu, Kopie „Portal“ gelöscht; am Server Insel weg
  E7 Neustart: Lager-Kopie bleibt bei jeder Lesung erhalten (nichts gelöscht, bevor Server Waypoint fertig ist),
     danach: Portal wieder da, Insel weg, keine doppelten, Spieler-Wegpunkt unverändert
  E9 diorama-server waypoint remove → Dioramas Server-Wegpunkt im Client weg, Kopien und Spieler-Wegpunkt unverändert
  E8 Logs: Addon geladen, nicht abgeschaltet, kein ERROR des Addons, kein Absturzbericht
  E10 Server Waypoints Anzeige in der Welt: Spieler-Config vorgegeben (an, eigene Werte); Vorlauf → einmal aus, nur dieser
      Schalter geändert, Merkdatei da, Renderer aus; Spieler schaltet wieder an → bleibt an (Client 2), keine Warnung
"""
import atexit
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

HIER = Path(__file__).resolve().parent
MOD = HIER.parent
PRISM = Path(os.environ.get("PRISM", Path.home() / ".local/share/PrismLauncher"))
LIB = PRISM / "libraries"
JDK = PRISM / "java/java-runtime-epsilon/bin"
CLIENT_JAR = LIB / "com/mojang/minecraft/26.3/minecraft-26.3-client.jar"
MODS = Path(os.environ.get("MODS", PRISM / "instances/OpenCraft/minecraft/mods"))
INFRA = Path(os.environ.get("INFRA", Path.home() / "git/infra-vps"))
PFLICHT = Path(os.environ.get("PFLICHT", Path.home() / "audit/2026-12-14-opencraft/bot-team/vollserver/mods/diorama-pflicht.jar"))
AUSGABE = Path(os.environ["AUSGABE"])
JARS = ["fabric-api-0.169.0+26.3.jar", "diorama-0.13.0+26.3.jar", "server_waypoint-4.1.0-fabric-mc26.3.jar"]
ADDON_ID = "opencraft_wegpunkte"
PORT, RPORT, NAME = 25597, 25577, "OcTest"
OW, NE, END = "minecraft:overworld", "minecraft:the_nether", "minecraft:the_end"
ZAEHLER = [0, 0]
# Client-Config von Server Waypoint, wie ein Spieler sie hat (Anzeige an, einige eigene Werte); E10 prüft, dass das Addon
# nur enableWaypointRender umstellt
SW_SPIELER = {"enableWaypointRender": True, "renderWaypointsUnderF1": False, "waypointScalingFactor": 100,
              "waypointVerticalOffset": 0, "waypointBackgroundAlpha": 200, "viewDistance": 9,
              "autoSyncToXaerosMinimap": True, "xaeroDefaultListDirectSync": False, "autoSyncToVoxelMap": True,
              "syncNotificationMode": "CHAT", "waypointUpdateNotificationMode": "CHAT", "waypointManagerSortMode": "DEFAULT",
              "waypointManagerSortReversed": False, "waypointManagerGroupByLists": True,
              "waypointManagerShowAllDimensions": False, "waypointManagerView": "COMBINED", "teleportMethod": "KEY",
              "teleportKey": "key.keyboard.g", "closeWaypointManagerAfterTeleport": True}
GRUPPEN = []


def pruef(name, bed, info=""):
    try:
        b = bed() if callable(bed) else bed
    except Exception as e:  # noqa: BLE001
        b, info = False, f"Absturz: {e!r}"
    ZAEHLER[0 if b else 1] += 1
    i = info() if callable(info) else info
    print(("OK   " if b else "FEHL ") + name + ("" if b or not i else f"  -> {str(i)[:1500]}"), flush=True)
    return bool(b)


def notiz(text):
    print("  " + str(text), flush=True)


def warten(bed, timeout=30, takt=0.5):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if bed():
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(takt)
    return False


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@atexit.register
def alles_beenden():
    for p in reversed(GRUPPEN):
        if p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGTERM)
                p.wait(timeout=60)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
    for p in GRUPPEN:        # die ganze Gruppe abwarten (KWin endet nach dbus-run-session und schreibt dabei noch)
        for _ in range(60):
            try:
                os.killpg(p.pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.25)


def starten(args, **kw):
    p = subprocess.Popen(args, start_new_session=True, **kw)
    GRUPPEN.append(p)
    return p


def beenden(p, timeout=60):
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGTERM)
        try:
            p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()


class Rcon:
    """Je Befehl ein Paket, lange Antworten mit Ende-Marke (wie im Vollserver-Gerüst)."""
    def __init__(self, port, pw):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=120)
        self.n = 0
        self._senden(3, pw)
        self._lesen()

    def _senden(self, typ, text):
        self.n += 1
        b = text.encode() + b"\0\0"
        self.s.sendall(struct.pack("<iii", len(b) + 8, self.n, typ) + b)
        return self.n

    def _genau(self, n):
        d = b""
        while len(d) < n:
            t = self.s.recv(n - len(d))
            if not t:
                raise ConnectionError("RCON zu")
            d += t
        return d

    def _lesen(self):
        n = struct.unpack("<i", self._genau(4))[0]
        d = self._genau(n)
        return struct.unpack("<i", d[:4])[0], d[8:-2].decode("utf-8", "replace")

    def __call__(self, befehl):
        a = self._senden(2, befehl)
        i, t = self._lesen()
        while i != a:
            i, t = self._lesen()
        t = re.sub(r"§.", "", t)
        print(f"    rcon> {befehl}  →  {t.strip()[:160]}", flush=True)
        return t


def klassenpfad(metas, mit_lwjgl):
    teile = []
    for meta in metas:
        for lib in json.load(open(PRISM / "meta" / meta))["libraries"]:
            regeln = lib.get("rules") or []
            if regeln and not any(r.get("action") == "allow" and r.get("os", {}).get("name") == "linux" for r in regeln):
                continue
            t = lib["name"].split(":")
            if len(t) != 3 or (not mit_lwjgl and "lwjgl" in t[0]):
                continue
            g, a, v = t
            p = LIB.joinpath(*g.split("."), a, v, f"{a}-{v}.jar")
            if p.exists() and str(p) not in teile:
                teile.append(str(p))
    return ":".join(teile + [str(CLIENT_JAR)])


def server_aufbauen(ordner):
    (ordner / "mods").mkdir(parents=True)
    for j in JARS:
        shutil.copy(MODS / j, ordner / "mods" / j)
    if PFLICHT.exists():
        shutil.copy(PFLICHT, ordner / "mods" / PFLICHT.name)
    for rel, ziel in (("configs/minecraft/config/server_waypoint/config.json", "config/server_waypoint/config.json"),
                      ("configs/minecraft/config/diorama-server.properties", "config/diorama-server.properties")):
        roh = subprocess.run(["git", "-C", str(INFRA), "show", f"main:{rel}"], check=True, capture_output=True).stdout
        (ordner / ziel).parent.mkdir(parents=True, exist_ok=True)
        (ordner / ziel).write_bytes(roh)
    pw = secrets.token_hex(16)
    (ordner / "eula.txt").write_text("eula=true\n")
    (ordner / "server.properties").write_text("\n".join([
        # 26.3 legt server.properties mit Whitelist an: ohne diese Zeilen „You are not white-listed“
        "online-mode=false", "enforce-secure-profile=false", "white-list=false", "enforce-whitelist=false",
        "server-ip=127.0.0.1", f"server-port={PORT}",
        "enable-rcon=true", f"rcon.port={RPORT}", f"rcon.password={pw}", "broadcast-rcon-to-ops=false",
        "level-type=minecraft\\:flat", "generate-structures=false", "view-distance=4", "simulation-distance=4",
        "spawn-protection=0", ""]))
    return pw


def offline_uuid(name):
    b = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode()).digest())
    b[6] = (b[6] & 0x0F) | 0x30
    b[8] = (b[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(b)))


def main():
    netz = [z.split(":")[1].strip() for z in subprocess.run(["ip", "-o", "link"], capture_output=True,
                                                             text=True).stdout.splitlines() if ":" in z]
    if netz != ["lo"]:
        raise SystemExit(f"nur in eigenem Netz-Namensraum (test/echt.sh), gesehen: {netz}")
    for p in [JDK / "java", CLIENT_JAR, *(MODS / j for j in JARS)]:
        if not p.exists():
            raise SystemExit(f"FEHLT: {p}")
    AUSGABE.mkdir(parents=True, exist_ok=True)
    arbeit = Path(tempfile.mkdtemp(prefix="arbeit-", dir=AUSGABE))
    srv, cli = arbeit / "server", arbeit / "client"
    # kurzer Pfad: Sockets im Laufzeit-Ordner (Wayland, Xwayland) scheitern über 108 Zeichen, unter ~/audit kam Xwayland
    # nicht hoch
    kw = Path(tempfile.mkdtemp(prefix="ocwp-", dir="/tmp"))
    atexit.register(lambda: aufraeumen(arbeit, kw))
    notiz(f"Arbeitsordner {arbeit}")

    addon = arbeit / "opencraft-wegpunkte-1.0.0.jar"
    subprocess.run(["bash", str(MOD / "build.sh")], env=dict(os.environ, ZIEL=str(addon)), check=True)
    notiz(f"Addon {addon.name} sha256 {sha(addon)}")
    notiz("Server: " + ", ".join(JARS) + (f", {PFLICHT.name} ({sha(PFLICHT)[:12]})" if PFLICHT.exists() else ""))

    # Server
    pw = server_aufbauen(srv)
    server = starten([str(JDK / "java"), "-Xmx2G", "-cp", klassenpfad(
        ["net.fabricmc.fabric-loader/0.19.5.json", "net.fabricmc.intermediary/26.3.json", "net.minecraft/26.3.json"], False),
        "net.fabricmc.loader.impl.launch.knot.KnotServer", "nogui"], cwd=srv, stdin=subprocess.PIPE,
        stdout=open(arbeit / "server-konsole.txt", "w"), stderr=subprocess.STDOUT)
    slog = srv / "logs/latest.log"
    if not warten(lambda: re.search(r"Done \(", slog.read_text(errors="replace")), 300, 1):
        raise SystemExit("Server startet nicht – server-konsole.txt")
    r = None
    for _ in range(60):
        try:
            r = Rcon(RPORT, pw)
            break
        except OSError:
            time.sleep(1)
    r("gamerule spawn_mobs false")
    r("wp add 10 64 -20 gemeinschaft Lager")
    r(f"wp edit waypoint {OW} gemeinschaft Lager set color green")
    r("wp add 0 70 0 spawn Spawn")
    r(f"execute in {NE} run wp add 5 80 5 portale Portal")
    r(f"execute in {OW} positioned 1 64 1 run diorama-server waypoint add Serverpunkt")

    # virtueller Bildschirm
    for d in ("cfg", "data", "cache", "run", "home"):
        (kw / d).mkdir(parents=True)
    notiz(f"KWin-Ordner {kw} (Laufzeit-Ordner {len(str(kw / 'run'))} Zeichen)")
    (kw / "run").chmod(0o700)
    bereit = kw / "bereit.sh"
    # hält eine X-Verbindung offen: sonst beendet KWin Xwayland, solange kein X-Programm verbunden ist, und SDL_Init im
    # Client wartet ewig am Socket. Endet von selbst mit dem Bildschirm (kein verwaister Prozess).
    bereit.write_text(f'#!/bin/sh\necho "$DISPLAY" > {kw}/display.txt\nexec xprop -root -spy _NET_ACTIVE_WINDOW > /dev/null\n')
    bereit.chmod(0o755)
    basis_env = {"HOME": str(kw / "home"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "XDG_CONFIG_HOME": str(kw / "cfg"),
                 "XDG_DATA_HOME": str(kw / "data"), "XDG_CACHE_HOME": str(kw / "cache"), "XDG_RUNTIME_DIR": str(kw / "run")}
    starten(["dbus-run-session", "--", "kwin_wayland", "--virtual", "--xwayland", "--socket", "wl-oc", "--width", "1280",
             "--height", "720", str(bereit)], env=basis_env, stdout=open(arbeit / "kwin.txt", "w"), stderr=subprocess.STDOUT)
    if not warten(lambda: (kw / "display.txt").read_text().strip().startswith(":"), 60):
        raise SystemExit("virtueller Bildschirm startet nicht – kwin.txt")
    display = (kw / "display.txt").read_text().strip()
    notiz(f"virtueller Bildschirm {display}")

    # Client
    (cli / "mods").mkdir(parents=True)
    for j in JARS:
        shutil.copy(MODS / j, cli / "mods" / j)
    shutil.copy(addon, cli / "mods" / addon.name)
    subprocess.run(["bash", str(HIER / "helfer/build.sh"), str(cli / "mods/oc-test-helfer.jar")], check=True)
    (cli / "options.txt").write_text("\n".join(["onboardAccessibility:false", "skipMultiplayerWarning:true",
                                                "joinedFirstServer:true", "pauseOnLostFocus:false", "renderDistance:2",
                                                "simulationDistance:5", "maxFps:20", "soundCategory_master:0.0",
                                                "tutorialStep:none", "narrator:0", ""]))
    swcfg = cli / "config/server_waypoint/client-config.json"
    swcfg.parent.mkdir(parents=True)
    swcfg.write_text(json.dumps(SW_SPIELER, indent=2))
    merker = cli / "config/opencraft_wegpunkte.txt"
    ccp = klassenpfad(["net.fabricmc.fabric-loader/0.19.5.json", "net.fabricmc.intermediary/26.3.json",
                       "net.minecraft/26.3.json", "org.lwjgl3/3.4.3.json"], True)
    cenv = dict(basis_env, DISPLAY=display, SDL_VIDEO_DRIVER="x11")
    nr = [0]

    def client_starten():
        nr[0] += 1
        return starten([str(JDK / "java"), "-Xmx3G", f"-Duser.home={kw / 'home'}", f"-Djava.io.tmpdir={arbeit / 'tmp'}",
                        f"-Dorg.lwjgl.system.SharedLibraryExtractPath={arbeit / 'natives'}", f"-Doc.ziel=127.0.0.1:{PORT}", "-cp", ccp,
                        "net.fabricmc.loader.impl.launch.knot.KnotClient", "--username", NAME, "--version", "26.3",
                        "--gameDir", str(cli), "--assetsDir", str(PRISM / "assets"), "--assetIndex", "34",
                        "--uuid", offline_uuid(NAME), "--accessToken", "0", "--versionType", "release",
                        "--offlineDeveloperMode", "--width", "854", "--height", "480"],
                       cwd=cli, env=cenv, stdout=open(arbeit / f"client-konsole-{nr[0]}.txt", "w"), stderr=subprocess.STDOUT)
    (arbeit / "tmp").mkdir()

    # Diorama benennt die Welt beim allerersten Besuch eines Servers anders (server-…-world-<hash>) als ab dem zweiten,
    # sobald es weiß, dass der Server eine Welt-ID schickt (server-…-id-<id>). Echte Spieler sind längst im id-Ordner,
    # also gibt es einen Vorlauf und geprüft wird nur der id-Ordner.
    WELT = "diorama/server-*-id-*/waypoints.json"

    def beigetreten(n):
        return len(re.findall(rf"{NAME} joined the game", slog.read_text(errors="replace"))) >= n

    def alle():
        dateien = sorted(cli.glob(WELT))
        if not dateien:
            return None
        return [w for f in dateien for w in json.loads(f.read_text()) if not w.get("deleted")]

    def sicht(art):
        """Letzte Zeile "[helfer] api …" bzw. "[helfer] server …" des laufenden Clients (siehe test/helfer/Sicht.java)."""
        log = cli / "logs/latest.log"
        z = [x.split(f"[helfer] {art} ", 1)[1] for x in (log.read_text(errors="replace") if log.exists() else "").splitlines()
             if f"[helfer] {art} " in x]
        return z[-1] if z else None

    def abgleiche():
        log = cli / "logs/latest.log"
        return (log.read_text(errors="replace") if log.exists() else "").count("Diorama abgeglichen")

    def unsere():
        a = alle()
        return None if a is None else [w for w in a if w.get("addedBy") == ADDON_ID]

    def form(ws):
        return sorted((w["dimension"], w["name"], w["x"], w["y"], w["z"]) for w in ws or [])

    def gleich(soll, timeout=20):
        ok = warten(lambda: form(unsere()) == sorted(soll), timeout)
        return ok, form(unsere())

    t0 = time.time()
    client = client_starten()
    if not pruef("E0 Vorlauf: Client tritt bei (offline, über den Testhelfer)", warten(lambda: beigetreten(1), 150, 1),
          lambda: [z.split("]: ", 1)[-1] for z in (cli / "logs/latest.log").read_text(errors="replace").splitlines()
                   if "[helfer]" in z or "Disconnect" in z or "Connecting" in z][-12:]):
        (arbeit / "client-threads.txt").write_text(subprocess.run([str(JDK / "jstack"), str(client.pid)],
                                                                   capture_output=True, text=True).stdout)
        ps = subprocess.run(["ps", "-eo", "pid,ppid,stat,etime,args"], capture_output=True, text=True).stdout
        eigen = re.compile(r"PID +PPID|ocwp-|arbeit-|Knot(Client|Server)|kwin_wayland --virtual|Xwayland :[2-9]|echt\.py|"
                           r"dbus-run-session -- kwin|xprop -root -spy")
        (arbeit / "prozesse.txt").write_text("".join(z + "\n" for z in ps.splitlines() if eigen.search(z)))  # nur Testprozesse
        raise SystemExit("Abbruch: Client nicht beigetreten (client-threads.txt, prozesse.txt)")
    notiz(f"Beitritt nach {time.time() - t0:.0f} s")
    warten(lambda: "Diorama abgeglichen" in (cli / "logs/latest.log").read_text(errors="replace"), 30)
    pruef("E10 Vorlauf: Renderer von Server Waypoint aus", warten(lambda: sicht("swwelt") == "config=false renderer=false", 20),
          sicht("swwelt"))
    beenden(client)
    notiz(f"Vorlauf beendet, Ordner: {sorted(f.parent.name for f in cli.glob('diorama/server-*/waypoints.json'))}")
    log1 = (cli / "logs/latest.log").read_text(errors="replace")
    (arbeit / "client-log-1.txt").write_text(log1)
    sw1 = [z.split("[helfer] swwelt ", 1)[1] for z in log1.splitlines() if "[helfer] swwelt " in z]
    pruef("E10 Vorlauf: erst an (Spieler-Config geladen), dann aus", sw1[-2:] == ["config=true renderer=true",
                                                                                "config=false renderer=false"], sw1)
    pruef("E10 Vorlauf: Addon meldet „einmalig ausgeschaltet“, keine Warnung dazu",
          log1.count("Anzeige in der Welt einmalig ausgeschaltet") == 1 and "nicht umgestellt" not in log1
          and "Merkdatei" not in log1)
    swd = json.loads(swcfg.read_text())
    pruef("E10 Vorlauf: in der Datei nur enableWaypointRender umgestellt (true → false), alles andere wie vom Spieler",
          swd == dict(SW_SPIELER, enableWaypointRender=False), {k: v for k, v in swd.items() if SW_SPIELER.get(k) != v})
    pruef("E10 Vorlauf: Merkdatei da", merker.exists() and "einmal ausgeschaltet" in merker.read_text(),
          merker.read_text()[:200] if merker.exists() else "fehlt")
    swd["enableWaypointRender"] = True      # Spieler schaltet die Anzeige wieder ein
    swcfg.write_text(json.dumps(swd, indent=2))
    notiz("Server Waypoint: Anzeige in der Datei wieder eingeschaltet (wie ein Spieler über Mod Menu)")
    client = client_starten()
    pruef("E0 Client tritt bei (zweiter Besuch)", warten(lambda: beigetreten(2), 150, 1))
    pruef("E0 Diorama nennt die Welt nach der Server-ID (wie bei echten Spielern)",
          warten(lambda: "The server names this world" in (cli / "logs/latest.log").read_text(errors="replace"), 30))
    pruef("E10 Client 2: Anzeige bleibt an (Wahl des Spielers)",
          warten(lambda: sicht("swwelt") == "config=true renderer=true", 20), sicht("swwelt"))
    soll = [(OW, "Lager", 10, 64, -20), (OW, "Spawn", 0, 70, 0), (NE, "Portal", 5, 80, 5)]
    ok, ist = gleich(soll, 60)
    pruef("E1 Lager, Spawn (Oberwelt), Portal (Nether) als Kopien da", ok, ist)
    u = unsere() or []
    pruef("E1 alle MANUAL, ohne Ordner (= Ordner der Dimension), Urheber Addon",
          u and all(w["kind"] == "MANUAL" and not w.get("folder") for w in u), u)
    lager = next((w for w in u if w["name"] == "Lager"), {})
    ordner_e1 = sorted(f.parent.name for f in cli.glob(WELT))
    notiz(f"Diorama-Weltordner nach E1: {ordner_e1}")
    pruef("E1 genau ein id-Weltordner", len(ordner_e1) == 1, ordner_e1)
    pruef("E1 Farbe von /wp (green = 55FF55; Diorama speichert mit Alpha), Kürzel LA",
          (lager.get("color", 0) & 0xFFFFFF) == 0x55FF55 and lager.get("initials") == "LA",
          lager)
    pruef("E1 Client hat Dioramas Server-Wegpunkt „Serverpunkt“ bekommen (Diorama-Speicher, nicht in der Datei)",
          warten(lambda: "Serverpunkt|minecraft:overworld" in (sicht("server") or ""), 20), sicht("server"))
    notiz(f"Diorama-API sieht: {sicht('api')}")
    pruef("E1 „Serverpunkt“ nicht kopiert (weder in der Datei noch in der API als Kopie des Addons)",
          not any(w["name"] == "Serverpunkt" for w in alle() or [])
          and f"Serverpunkt|MANUAL|{ADDON_ID}" not in (sicht("api") or ""), sicht("api"))

    r("wp add 30 64 30 gemeinschaft Mobfarm")
    soll.append((OW, "Mobfarm", 30, 64, 30))
    ok, ist = gleich(soll)
    pruef("E2 /wp add → Mobfarm kommt dazu", ok, ist)

    lager_id = lager.get("id")
    r(f"wp edit waypoint {OW} gemeinschaft Lager set position 11 64 -20")
    soll[soll.index((OW, "Lager", 10, 64, -20))] = (OW, "Lager", 11, 64, -20)
    ok, ist = gleich(soll)
    pruef("E3 /wp set position → Lager verschoben", ok, ist)
    pruef("E3 … dieselbe Kopie (ID gleich, nicht neu angelegt)",
          any(w["id"] == lager_id and w["x"] == 11 for w in unsere() or []), unsere())

    r(f"wp remove {OW} gemeinschaft Mobfarm")
    soll.remove((OW, "Mobfarm", 30, 64, 30))
    ok, ist = gleich(soll)
    pruef("E4 /wp remove → Mobfarm weg", ok, ist)

    r(f"execute in {END} run wp add 100 50 0 entdeckungen Insel")
    soll.append((END, "Insel", 100, 50, 0))
    ok, ist = gleich(soll)
    pruef("E5 End: Insel im End", ok, ist)

    r(f"wp edit waypoint {OW} spawn Spawn set display-name Weltspawn")
    soll[soll.index((OW, "Spawn", 0, 70, 0))] = (OW, "Weltspawn", 0, 70, 0)
    ok, ist = gleich(soll)
    pruef("E6 Anzeigename geändert → Kopie heißt Weltspawn", ok, ist)
    shutil.copy(next(cli.glob(WELT)), arbeit / "waypoints-nach-E6.json")
    log2 = (cli / "logs/latest.log").read_text(errors="replace")
    pruef("E10 Client 2: Addon schaltet nichts mehr um, Datei weiter an",
          "Anzeige in der Welt" not in log2 and sicht("swwelt") == "config=true renderer=true"
          and json.loads(swcfg.read_text())["enableWaypointRender"] is True,
          [z.split("]: ", 1)[-1] for z in log2.splitlines() if "Anzeige in der Welt" in z or "swwelt" in z])

    # Client aus, Datei vorbereiten, am Server Insel weg
    beenden(client)
    notiz(f"Client 2 beendet (Rückgabe {client.returncode})")
    datei = next(cli.glob(WELT))
    daten = json.loads(datei.read_text())
    vorlage = next(w for w in daten if w.get("addedBy") == ADDON_ID and w["name"] == "Lager")
    spieler = {k: v for k, v in vorlage.items() if k != "addedBy"}
    spieler.update(id=str(uuid.uuid4()), x=1, y=65, z=1, color=0x123456, initials="")
    daten.append(spieler)
    daten = [w for w in daten if not (w.get("addedBy") == ADDON_ID and w["name"] == "Portal")]
    datei.write_text(json.dumps(daten, indent=2))
    notiz(f"in der Datei: Spieler-Wegpunkt „Lager“ {spieler['id'][:8]} dazu, Kopie „Portal“ entfernt")
    r(f"wp remove {END} entdeckungen Insel")
    soll.remove((END, "Insel", 100, 50, 0))

    lesungen, lager_fehlt = 0, []
    client = client_starten()
    t0 = time.time()
    while time.time() - t0 < 300:
        u = unsere()
        if u is not None:
            lesungen += 1
            if not any(w["id"] == lager_id for w in u):
                lager_fehlt.append(round(time.time() - t0, 1))
        if beigetreten(3) and form(u) == sorted(soll):
            break
        time.sleep(0.25)
    for _ in range(12):      # noch 3 s weiter lesen: kein Nachzucken
        u = unsere()
        if u is not None and not any(w["id"] == lager_id for w in u):
            lager_fehlt.append(round(time.time() - t0, 1))
        time.sleep(0.25)
    pruef("E7 Client 3 tritt bei", beigetreten(3))
    notiz(f"Diorama-Weltordner nach E7: {sorted(f.parent.name for f in cli.glob(WELT))}")
    pruef(f"E7 Lager-Kopie in allen {lesungen} Lesungen da (nichts gelöscht, bevor Server Waypoint fertig war)",
          lesungen > 10 and not lager_fehlt, lager_fehlt[:20])
    pruef("E7 danach: Portal wieder da, Insel weg, Lager/Weltspawn wie vorher", form(unsere()) == sorted(soll), form(unsere()))
    namen = [(w["dimension"], w["name"]) for w in unsere() or []]
    pruef("E7 keine doppelten Kopien", len(namen) == len(set(namen)), namen)
    sp = [w for w in alle() or [] if w["id"] == spieler["id"]]
    pruef("E7 derselbe Weltordner wie in E1", sorted(f.parent.name for f in cli.glob(WELT)) == ordner_e1,
          sorted(f.parent.name for f in cli.glob(WELT)))
    pruef("E7 Spieler-Wegpunkt „Lager“ unverändert (gleiche ID, 1 65 1, ohne Urheber)",
          len(sp) == 1 and (sp[0]["x"], sp[0]["y"], sp[0]["z"]) == (1, 65, 1) and "addedBy" not in sp[0], sp)
    shutil.copy(datei, arbeit / "waypoints-nach-E7.json")

    # E9: Dioramas Server-Wegpunkte am Server entfernen (wie beim Rollout geplant), Kopien und Spieler-Wegpunkte bleiben
    vorher_u, vorher_n = sorted((w["id"], w["name"], w["x"]) for w in unsere() or []), abgleiche()
    pruef("E9 vorher: Client hat „Serverpunkt“", "Serverpunkt|" in (sicht("server") or ""), sicht("server"))
    antwort = r("diorama-server waypoint remove Serverpunkt")
    pruef("E9 Server: diorama-server waypoint remove → Removed", antwort.startswith("Removed "), antwort[:200])
    pruef("E9 Client: „Serverpunkt“ weg", warten(lambda: sicht("server") == "[]", 20), sicht("server"))
    time.sleep(5)
    pruef("E9 Kopien des Addons unverändert (gleiche IDs, Namen, Lage), kein neuer Abgleich",
          sorted((w["id"], w["name"], w["x"]) for w in unsere() or []) == vorher_u and abgleiche() == vorher_n,
          (form(unsere()), abgleiche() - vorher_n))
    sp = [w for w in alle() or [] if w["id"] == spieler["id"]]
    pruef("E9 Spieler-Wegpunkt „Lager“ unverändert", len(sp) == 1 and (sp[0]["x"], sp[0]["y"], sp[0]["z"]) == (1, 65, 1), sp)

    beenden(client)
    clog = (cli / "logs/latest.log").read_text(errors="replace") if (cli / "logs/latest.log").exists() else ""
    pruef("E8 Addon geladen (Diorama-API gemeldet)", "Server-Wegpunkte → Diorama bereit" in clog)
    pruef("E8 Addon nicht abgeschaltet, kein ERROR des Addons",
          "abgeschaltet" not in clog and not re.search(r"ERROR.*(opencraft_wegpunkte|de\.opencraft)", clog),
          [z for z in clog.splitlines() if "opencraft" in z.lower()][-10:])
    pruef("E8 kein Absturzbericht im Client", not list((cli / "crash-reports").glob("*")) if (cli / "crash-reports").exists()
          else True)
    notiz("Addon-Zeilen im Log: " + " | ".join(z.split("]: ", 1)[-1] for z in clog.splitlines() if "opencraft_wegpunkte" in z)[:900])
    r("stop")
    server.wait(timeout=120)
    print(f"\nErgebnis: {ZAEHLER[0]} OK, {ZAEHLER[1]} FEHL", flush=True)
    return 0 if ZAEHLER[1] == 0 else 1


def aufraeumen(arbeit, kw):
    alles_beenden()
    if (kw / "display.txt").exists():
        shutil.copy(kw / "display.txt", arbeit / "kwin-display.txt")
    shutil.rmtree(kw, ignore_errors=True)
    ziel = AUSGABE / "letzter-lauf"
    shutil.rmtree(ziel, ignore_errors=True)
    ziel.mkdir(parents=True)
    for q in [*arbeit.glob("*.txt"), *arbeit.glob("waypoints-*.json"), arbeit / "server/logs/latest.log",
              arbeit / "client/logs/latest.log", *arbeit.glob("client/crash-reports/*")]:
        if q.is_file():
            shutil.copy(q, ziel / (q.name if q.parent == arbeit else f"{q.parent.parent.name}-{q.name}"))
    (arbeit / "server/server.properties").unlink(missing_ok=True)     # Wegwerf-Passwort nicht liegen lassen
    shutil.rmtree(arbeit, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
