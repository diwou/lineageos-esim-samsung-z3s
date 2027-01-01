# Vom Nightly zum Testgerät

[Privater Generator für Hybrid-Builds und weitere Nightlys](rom-pairs-de.md)

[English](rom.md) · [Testprotokoll](clean-install.md) · [Build aus dem Quellcode](build.md)

**Nur Samsung Galaxy S20 Ultra 5G SM-G988B (z3s), Build 1798464222.**
Das Ziel ist das unabhängig signierte LineageOS 24.0 vom 28.12.2026 mit OpenEUICC als privilegierter System-App. Am 29.12.2026 wurde das bytegenau rekonstruierte ZIP aus dem 150,90-MiB-Patch nach „Format data“ auf dem Testgerät installiert. Alle drei gespeicherten Profile blieben sichtbar. Vodafone und O₂ waren nach den Profilwechseln und einem Neustart wieder eingebucht. Ein neuer QR-Download steht für diesen Durchlauf noch aus. Das ist kein reguläres Update der offiziellen Nightly.

## Was brauche ich?

- Einen Linux-Rechner mit Python ab 3.11, Brotli und `dump.erofs` mit `--cat`. Unter Manjaro gehören dazu die Pakete `python`, `brotli` und `erofs-utils`. Für ADB kommt `android-tools` hinzu. Der Referenzlauf verwendete Brotli 1.1.0 und zlib 1.4. Abweichende Kompression kann den Bytevergleich scheitern lassen.
- Mindestens 6 GiB freien Platz für die Anwendung. Das Ergebnis kommt in einen neuen privaten Unterordner.
- Das unveränderte `lineage-24.0-20261227-nightly-z3s-signed.zip` aus vertrauenswürdiger Quelle und einen zum Build gehörenden Patch mit separat bestätigter SHA-256-Summe. Das Repository enthält weder ROM noch Patch. Der Patch ist aktuell ein privates Testergebnis. Ohne beide Eingaben hier aufhören.
- Prüfsumme des Nightly `a407b0fa06d2c59b1a49e9bbfdeae85341d2ab91c3d588ccaf05a493170a372e`.

## ROM erzeugen

Wer schon den Ordner `z3s-test-…` aus dem Erstellerlauf hat, springt direkt zur Prüfung. Ansonsten im Projektverzeichnis ausführen. Die Pfade in diesem Beispiel setzen Downloads im eigenen Downloadordner voraus.

```bash
python3 tools/z3s.py apply ~/Downloads/lineage-24.0-20261227-nightly-z3s-signed.zip ~/Downloads/z3s-1798464222.v6delta
```

Dieser Aufruf kennt die Prüfsumme des getesteten V6-Patches. Bei einem anderen lokal erzeugten Patch den tatsächlichen Dateinamen einsetzen und `--sha256` mit dessen bestätigtem 64-stelligen Wert ergänzen. Das gilt auch für das kompakte Format `.z3s`. Eine Prüfsumme aus unbekannter Quelle belegt keine Herkunft. Keine Schlüssel, kein Docker, kein Root und kein angeschlossenes Telefon erforderlich.

## Vor dem Löschen prüfen

1. Im neu ausgegebenen Ordner `sha256sum -c SHA256SUMS` ausführen. Alle aufgeführten Dateien müssen OK melden. Die Prüfsumme des **OTA-ZIP** muss zusätzlich mit der folgenden Referenz übereinstimmen.
2. Nur `lineage-24.0-20261228-UNOFFICIAL-z3s-signed.zip` ist das Installationspaket. Es bleibt gepackt. Der Patch, das Werkzeugarchiv und Codebergs Quelltextarchiv lassen sich nicht installieren.
3. `recovery.img` und `vbmeta.img` sind Vergleichsdateien für diesen Build. Bei bereits passender Recovery ist kein separater Flash-Schritt dafür vorgesehen. Keinesfalls andere Partitionen auf Verdacht überschreiben.
4. Bei einer Abweichung, fehlendem Backup oder unklarer Recovery hier anhalten.

| Datei | SHA-256 |
| --- | --- |
| OTA-ZIP | `688b9f1dbf7d08b657d61ed948b56756f6e9bcdfd5e190af4caabb4c2c094334` |
| recovery.img | `1d808320d7067d5b3be5d67ecbfe47642ea4239fd253f83f437e41381b36759d` |
| vbmeta.img | `205c51e9f1154de05f84abaeacb46cf431e2ba80215b7441b3f16c1f7fbc83d7` |

## Manueller Neuinstallationstest

Auf dem Testgerät war bereits derselbe Build installiert. Die Recovery meldete beim Sideload erneut eine Warnung zur Geometrie der logischen Partitionen und anschließend Status 0. Die Ursache ist offen. Bei Fehlerstatus oder Signaturwarnung abbrechen.

Dieses Protokoll gilt nur für das bereits entsperrte Testgerät mit der zum eigenen Signaturschlüssel passenden Recovery. Für Samsung-Originalsoftware, unbekannte Firmware, andere Modellvarianten oder eine unbekannte Recovery fehlt ein geprüfter Installationsweg. Auch ein Wechsel mit Datenübernahme ist ungetestet.

1. Modell, Firmwarestand, Recovery und aktiven Kartenaufbau im [Protokoll](clean-install.md) festhalten. Persönliche Dateien, Zugangsdaten, Wiederherstellungscodes und einen bekannten Rückweg außerhalb des Telefons bereithalten. Sicherung testweise öffnen. Die Erreichbarkeit über eine andere Leitung sowie die Ersatzaktivierung beider eSIMs vorher klären. Keine Profile löschen. Eine Datenformatierung ist kein Test einer fabrikneuen eUICC.
2. Telefon laden, USB-Verbindung prüfen. In die bereits passende Recovery starten. Vorher klären, wie die letzte funktionierende Installation wiederhergestellt werden kann. Bei falschem Gerät, nicht passender Recovery oder unerwarteten Menüs abbrechen.
3. **Erst jetzt bewusst am Telefon bestätigen.** In der passenden Lineage Recovery über „Factory reset“ und „Format data/factory reset“ die Nutzerdaten einschließlich internem Speicher löschen. Kein Löschen von EFS, Modem, Bootloader oder der gesamten Partitionstabelle. Der Generator führt diesen Schritt niemals aus.
4. „Apply update“ und „Apply from ADB“ wählen. Im Ergebnisordner zuerst `adb devices` prüfen. Genau das Testgerät muss im Zustand `sideload` stehen. Dann ausschließlich das geprüfte ZIP übertragen.

```bash
adb sideload lineage-24.0-20261228-UNOFFICIAL-z3s-signed.zip
```

5. Den Abschluss **auf dem Telefon** prüfen. Eine Signaturwarnung, ein Gerätefehler oder ein Installationsfehler bedeutet Abbruch. Keine Warnung übergehen. Keine Zusatzpakete einspielen. Bei Erfolg „Reboot system now“ wählen.
6. Den ersten Start ohne Rücksicherung und ohne manuell installierte OpenEUICC-APK durchführen. USB-Debugging erneut freigeben. Im Projektverzeichnis `python3 tools/z3s.py check-device` ausführen. Die Prüfung liest Gerätekennung, Build, Feature, App-Pfad und LPA-Dienst. Sie schaltet keine Profile um.
7. Beide Karten, Downloads, Profilwechsel, Anrufe, SMS, Daten und Neustart anhand des [Protokolls](clean-install.md) prüfen. Sobald die andere Karte deaktiviert werden soll, abbrechen und den Dialog dokumentieren. Erst anschließend die Sicherung zurückspielen.

## Für den Ersteller

Im eigenen Checkout genügt `python3 tools/z3s.py build` für einen Neuaufbau des Patches aus den beiden vorhandenen ZIPs. `--reuse PFAD` verwendet den bekannten V6-Patch erneut. Das einmalige Projektpaket findet den geprüften V6-Stand automatisch. Weitere Pfade stehen in `build --help`. Die Vorgaben entsprechen dem ursprünglichen Manjaro-Build. 9 GiB freier Platz, der Samsung-Extraktionsbaum, das signierte target_files-Archiv neben dem Ziel, e2fsprogs und beim Neuaufbau ein C-Compiler sind erforderlich.

Der Erstellerlauf prüft die V6-Rekonstruktion, 274 Vendor- und zwei system_ext-Treffer, Boot und Recovery. Er versucht anschließend, vollständige Literalblöcke der AVB-Hashbäume lokal nachzubilden. Bei einer Abweichung oder fehlender Ersparnis bleibt die geprüfte V6-Datei erhalten. `--no-avb` überspringt nur die Optimierung. Die AVB-Prüfung des Geräts bleibt unverändert. Fehlerkorrektur, vbmeta und Signaturen bleiben im Datenstrom erhalten.

`files.tsv` und `audit.txt` beschreiben den V6-Ausgangsstand. Physisch gemeinsam belegte Dateibereiche können mehrfach zählen. Das Verfahren erkennt keine beliebig veränderten oder eingebetteten Fremdbestandteile. Es erteilt keine Freigabe zur Weitergabe. Den gesamten Testordner privat halten. [Lizenzinventar](../THIRD_PARTY_LICENSES.md) und [Quellpakete](source-release.md) vor einer Veröffentlichung prüfen.
