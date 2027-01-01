# Privater Prüflauf für einen Hybrid-Build

`python3 tools/z3s.py release` bündelt die Erzeugung eines kompakten Deltas,
die Bereinigung der Bootanimation, die Rekonstruktion und die Quellprüfung.
Der Lauf arbeitet lokal und schreibt in einen neuen privaten Ordner. Er nutzt
kein ADB, lädt keine Maven-Dateien herunter und veröffentlicht nichts.

## Voraussetzungen

Benötigt werden der Android-Quellbaum samt extrahierten Vendor-Dateien,
das passende KERNEL_OBJ, die Werkzeuge aus [ROM-Paare](rom-pairs-de.md),
der passende Build-Encoder (hier Brotli 1.1.0), liblz4 bzw. lz4 und
mindestens 12 GiB freier Platz. Größere Builds können mehr Platz benötigen.
Neben dem signierten Ziel muss `lineage_z3s-signed-target_files.zip` liegen.
Signaturen und Herkunft der Eingaben vorab unabhängig prüfen.

## Neues Nightly

Zuerst müssen die Änderungen für die Quellrevisionen geprüft und das Ziel-OTA
gebaut und signiert sein. Für jedes neue Paar sind die drei SHA-256-Werte
aus den geprüften Eingaben und das zugehörige Kernel-Ausgabeverzeichnis anzugeben.
Die folgenden Shell-Variablen stehen für lokale Pfade und Prüfsummen.

```sh
python3 tools/z3s.py release \
  --base "$NIGHTLY" --base-sha256 "$NIGHTLY_SHA" \
  --target "$OTA" --target-sha256 "$OTA_SHA" --tf-sha256 "$TF_SHA" \
  --tree "$TREE" --kernel-obj "$KERNEL_OBJ" \
  --maven "$MAVEN_CACHE" --out "$HOME"
```

Der Maven-Ordner enthält die Quellen und POMs aus `docs/maven.tsv` mit
vollständigem relativem Pfad. Alternativ liest `--support` diese Einträge
aus dem alten Begleitarchiv und prüft jeden Hash. Der Generator unterstützt
vollständige z3s-BLOCK-Paare mit kompatiblem Layout, kompaktem AVB-Delta,
Recovery-Header v2 und einer unkomprimiert gespeicherten PNG-Bootanimation.
Änderungen an Bildsatz, PNG-Struktur oder Bildinhalt stoppen den Lauf.
Ein Abbruch erfordert eine Prüfung des neuen Formats.

Für bereits vorhandene kompakte Paare zusätzlich `--existing ORDNER` und
`--profile-sha256 HASH` angeben. Der Ordner enthält `pair.json` und
`z3s-BUILDNUMMER.z3s`. Die ursprünglichen Dateien bleiben unverändert.

## Januar-Referenz 1798793689

Der lokale Versuch mit dem Nightly vom 27.12.2026 und dem Ziel vom 01.01.2027
ergab für 360 PNGs identische Bildinhalte. Nach dem Ersetzen weiterer 4.645
Literalbytes blieben innerhalb der PNGs 6.834 Bytes in tIME, tEXt date:create
und deren Prüfsummen. ZIP-Köpfe und Verzeichnis werden separat gezählt.

| Objekt | SHA-256 |
| --- | --- |
| Bereinigtes Delta | `2ab47ea9747b9f6f19a65cd60fc0ce938283da8ce38c6960dbac493bc9db98f6` |
| Zugehörige pair.json | `5953b2cc2b1c2f4438c117a27e7836a361a3e23e3d5edaf92c549e905986926c` |
| Signiertes Ziel | `633bb93a4c61704c29a275560c6ac38cc940665bd00d0a3be421cd11f5d1604a` |

Das ältere Paar bleibt separat dokumentiert. Profile und Deltas gehören
jeweils zusammen. Für Januar kann `--archives` auf die beiden geprüften
Dezember-Quellarchive zeigen. `--previous` benennt die damaligen signierten
target_files. Übernommene Archive behalten ihren ursprünglichen Namen.
Der Kernelvergleich prüft das lokale Kernel-Image gegen das Januar-OTA,
die Konfiguration und Release-Datei gegen Dezember sowie die Manifestrevision.
Bei OpenEUICC werden APK, JNI und Projektpatch verglichen.

## Ergebnis und Grenzen

Im Ordner `z3s-review-BUILDNUMMER-…` liegen Delta, Profil, README,
Prüfsummen, Bericht, Dateitabellen und Quellkandidaten. Das temporär
rekonstruierte OTA wird byteweise verglichen und anschließend entfernt.
Zum erneuten Erzeugen des OTA dient wie bisher `restore`.

Bei neuen Builds enthalten die Quellarchive die von Git erfassten lokalen
Dateien inklusive Änderungen der geprüften Projekte. Neue, unversionierte
Quellen und die exakte historische Arbeitskopie sind damit nicht belegt.
Das Begleitarchiv enthält ausgewählte lokale Build-Eingaben, Repo-Werkzeuge,
Patches, Hinweise und Maven-Quellen. Prüfe auch unversionierte Build-Eingaben
auf vertrauliche Inhalte. Fehlende Quellbestandteile werden im Kurzbericht
vermerkt und führen zu einem Fehlerstatus. Der private Prüfstand bleibt dann erhalten.

Die Prüfung ordnet physische Literalbytes zu. Direkte NOTICE-Pfade,
Treffer in proprietary-files und der Vergleich vollständiger Dateien können
eingebettete Bestandteile übersehen. Eine fehlende direkte Zuordnung ist
kein Beleg für fehlende Rechte. Die Weitergabe bleibt separat zu beurteilen.
