# Private ROM-Deltas für z3s

Siehe auch [Privater Prüflauf mit Quellpaketen](release-de.md).

Der Generator verarbeitet zwei vollständige BLOCK-OTAs. Ein Entwickler
muss das Ziel mit den gewünschten Änderungen bereits gebaut, signiert
und geprüft haben. Ein anderer Nutzer kann genau dieses ZIP anschließend
aus dem passenden Nightly und dem Delta rekonstruieren. Jede neue
Kombination erfordert ein eigenes Delta. Der Generator passt keine
Android-Quellpatches an neue Revisionen an.

## Referenzlauf

Die Voreinstellung kombiniert das Nightly vom 27.12.2026 mit dem
[Hybrid-Build 1798793689](hybrid-de.md) vom 01.01.2027. Beide
SHA-256-Werte stehen im Werkzeug. Der Gerätetest betraf das signierte
Original. Der Erstellerlauf rekonstruierte es bytegenau. Der getrennte
Aufruf von `restore` mit Nightly, Delta und Profil bestätigte dieselbe
Zielprüfsumme. Beide Läufe verwendeten Brotli 1.1.0 aus dem Android-Build.
Mit Manjaros Brotli 1.2.1 als Encoder wich schon die Länge von
`product` ab. Der Generator brach ab.

Der anschließende Offline-Test mit dem mitgelieferten Brotli-Quellcode
ergab dieselbe SHA-256-Summe für das gesamte OTA wie das signierte
Original. Der Test auf Manjaro nutzte Brotli 1.1.0 zum Komprimieren,
Brotli 1.2.1 zum Entpacken, dump.erofs 1.9.4 und zlib 1.4.
Für andere Systemversionen liegt kein Testergebnis vor.

| Datei | SHA-256 |
| --- | --- |
| Nightly 27.12.2026 | `a407b0fa06d2c59b1a49e9bbfdeae85341d2ab91c3d588ccaf05a493170a372e` |
| z3s-1798793689.z3s (158,58 MiB) | `762e0f7a96bfeef6856a771e43e350a519c4c0f17a31dc1aff2b147b2af93a55` |
| pair.json | `b050f24d4f1a739ac42009b2aff7ebcf529472fac24f0206b1d67772a6bf6066` |
| Hybrid-OTA 01.01.2027 | `633bb93a4c61704c29a275560c6ac38cc940665bd00d0a3be421cd11f5d1604a` |

Im V6-Inventar überschnitten sich die Literalbytes mit keiner der
271 identifizierten Vendor-Dateien und keiner der zwei identifizierten
Dateien in system_ext. Das Inventar entstand vor der AVB-Optimierung.

Wie beim [Dezember-Generator](rom-de.md) werden Linux, Python ab 3.11,
Brotli, zlib und dump.erofs benötigt. Zum Erstellen kommen ein C-Compiler,
debugfs, mindestens 9 GiB freier Platz und der vollständige lokale
Extraktionsbaum unter /data/github/lineageos/vendor/samsung hinzu.
Das Nightly liegt unter /software/lineageos/original. Das Werkzeug sucht
unter /software/lineageos/releases/z3s-sign-*/firmware/releases/hybrid-1798793689
nach dem Ziel und der benachbarten lineage_z3s-signed-target_files.zip.

```sh
python3 tools/z3s.py pair
```

Der Lauf schreibt in einen neuen privaten Ordner unter dem Heimatverzeichnis.
Er prüft den Funkdienst, OpenEUICC-Komponenten, die Kernelgleichheit und
die rekonstruierten OTA-Bytes. Der alte Befehl build behält seine festen
Dezember-Zählwerte. Bei pair ergeben sich die Trefferzahlen aus dem
vorhandenen Extraktionsbaum. Ein unvollständiger Baum kann Treffer
verbergen. Ungeklärte Dateizuordnungen und Literalbytes in erkannten
Extraktionsdateien führen zum Abbruch. Eingebettete Bestandteile bleiben
offen. Delta, Inventar und Binärdateien privat halten.

## Weitere Nightlys und neu signierte Ziele

Ein neues Nightly allein aktualisiert den Hybrid-Build nicht. Der
bisherige Patch bleibt an das Dezember-Nightly gebunden. Die alte
Basis für spätere Rekonstruktionen unverändert aufbewahren.

1. Das neue z3s-Nightly separat speichern und seine Prüfsumme bestätigen.
2. Den zugehörigen Quellstand in einem separaten Arbeitsbaum vorbereiten.
   Die Basisanpassungen aus `patches/` und danach die [Hybrid-Integration](hybrid-de.md)
   prüfen. Bei abweichenden Quellständen die betroffenen Änderungen einzeln
   prüfen. Den bisherigen funktionierenden Stand aufbewahren.
3. Das aktualisierte Ziel bauen, signieren und verifizieren. Vor der
   Erstellung des Deltas Buildnummer, Zeitstempel und Patchstand des
   Ziels mit dem installierten Build vergleichen. Ein neueres Basis-ZIP
   ändert diese Werte im Ziel nicht.
4. Beide ZIPs und beide SHA-256-Werte ausdrücklich angeben. Ohne
   Zielargument sucht `pair` weiterhin den Januar-Build. Nach der
   Erzeugung das neue Paar unabhängig mit `restore` prüfen.

Die SHA-256-Werte vorab aus vertrauenswürdigen Quellen bestätigen.
Das Ziel muss den Hybrid-Funkdienst enthalten und dem unterstützten
Format entsprechen. Ein neuer Dateiname allein genügt nicht.

```sh
python3 tools/z3s.py pair --base "$NIGHTLY" --base-sha256 "$NIGHTLY_SHA256" \
    --target "$OTA" --target-sha256 "$OTA_SHA256"
```

## Getrennte Rekonstruktion

Für `restore` unter Manjaro werden Python ab 3.11, gcc, brotli und
erofs-utils mit Unterstützung für `dump.erofs --cat` benötigt.
Der Ausgabeordner muss das Ausführen temporärer Programme erlauben.
Der Generator prüft das [Brotli-Quellarchiv](../tools/third_party/brotli/README.md)
und kompiliert den Encoder bei jedem Aufruf lokal. Beim Verlassen
räumt er das temporäre Verzeichnis auf. Der Vorgang benötigt weder
Netzzugang noch Android-Buildwerkzeuge und ändert keine Systempakete.
Zum Entpacken dienen /usr/bin/brotli und /usr/bin/dump.erofs.

Bei einem neuen Ziel mit anderer Encoder-Version lässt sich der bisherige
Suchpfad explizit mit `--encoder host` verwenden. Das betrifft nur
`restore`. Die Verfahren für pair, build und apply bleiben unverändert.

Die Datei pair.json bindet den Patch an die Eingabe, das Ziel und
die Image-Prüfsummen. Ihren SHA-256-Wert aus dem Erstellerprotokoll
über einen unabhängigen vertrauenswürdigen Weg bestätigen. PATCH bezeichnet
die erzeugte .z3s- oder .v6delta-Datei. Der Ausgabepfad benötigt 6 GiB.

```sh
python3 tools/z3s.py restore "$NIGHTLY" "$PATCH" "$PROFIL" --profile-sha256 "$PROFIL_SHA256"
```

Eine Prüfsumme allein bestätigt keine Signatur oder Verbreitungsrechte.
Keiner der beiden Befehle greift auf ein Telefon zu. Die Befehle build,
apply und check-device bleiben dem Dezember-Build vorbehalten.
