# Private ROM-Deltas für z3s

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
Original. Die erste vollständige Delta-Prüfung mit diesen Dateien steht aus.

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

Die SHA-256-Werte vorab aus vertrauenswürdigen Quellen bestätigen.
Das Ziel muss den Hybrid-Funkdienst enthalten und dem unterstützten
Format entsprechen. Ein neuer Dateiname allein genügt nicht.

```sh
python3 tools/z3s.py pair --base "$NIGHTLY" --base-sha256 "$NIGHTLY_SHA256" \
    --target "$OTA" --target-sha256 "$OTA_SHA256"
```

## Getrennte Rekonstruktion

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
