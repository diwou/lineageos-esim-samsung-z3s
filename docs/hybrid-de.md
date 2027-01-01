# Zweiter SIM-Anschluss am Galaxy S20 Ultra 5G

Stand 1. Januar 2027 · SM-G988B (z3s) · LineageOS 24.0 · Android 17

## Was am Telefon funktioniert

Getestet wurde ein signiertes Update von Build `1798464222` auf
`1798726561` über Lineage Recovery ohne Formatierung. Recovery meldete
Status 0. Die Meldung „Logical partition metadata has invalid geometry
magic signature“ erschien erneut. Ihre Ursache ist offen. Der neue Build
startete, O₂ und Vodafone waren im Netz. Der Funkdienst lief als
`android.hardware.radio-service.samsung` in der SELinux-Domain `rild`
bei aktivem Enforcing.

| Zweiter Anschluss | Android-Zuordnung | ril.simslottype2 | Logischer Slot 1 |
|---|---|---|---|
| Interne eSIM | [0, 1] | 1 | Eingebaute eUICC |
| Physische SIM 2 | [0, 2] | 0 | Adapter im Hybridschacht |

Der erste logische Slot blieb bei der 9eSIM V3 in SIM 1. Beide Richtungen
funktionierten über den Android-Aufruf `setSimSlotMapping` auf Port 0
ohne Neustart. Bei beiden Wechseln gab es einen Logeintrag
`Slot mapping failed (38)`. Die aktuelle Zuordnung, die Property und der
Kartenstatus änderten sich trotzdem. Der HAL enthält einen alternativen
Umschaltweg. Der Logauszug allein belegt dessen Ablauf nicht.

OpenEUICC zeigte für beide entnehmbaren Karten je ein eingeschaltetes
O₂-Profil und ein ausgeschaltetes BetterRoaming-Profil. Der Zugriff auf
beide Karten ist belegt. Netzeinbuchung für das alte O₂-Profil,
Datenverkehr auf beiden Leitungen und parallele Gespräche wurden dabei
nicht nachgewiesen. Drei Kartenpositionen teilen sich zwei logische
Modems. Der Test sagt nichts über zwei gleichzeitig aktive Profile auf
derselben Karte aus.

Nach dem Rückwechsel blieben die beiden Profile von SIM 2 ausgegraut
sichtbar. Der Cache `/data/vendor/secradio/hybrid_slots` enthielt nun
auch einen Kartenstatus und eine 20-stellige ICCID. Ein inaktiver Slot
kann daher als PRESENT erscheinen. Vor der ersten Umschaltung kann er
als ABSENT erscheinen, obwohl eine Karte eingelegt ist. Cache und
Telefondatenbank unverändert lassen. Sie enthalten persönliche Kennungen.

## Gerätetest mit Build 1798791369

Das signierte OTA vom 1. Januar hat den SHA-256-Wert
`8a49374cab243e0d4a7ad4c23da092fa740d63f038d552f44e1fcb328b585440`.
Nach der Installation zeigte die SIM-Liste zunächst drei Profile von SIM 1
und der internen eSIM. Nach der Bestätigung von „Physische SIM 2“ waren
je zwei Profile von SIM 1 und SIM 2 sichtbar. Vodafone verschwand aus
der Liste. Die Voreinstellung für Anrufe wechselte auf „Jedes Mal fragen“.
Eine Netzeinbuchung beider Adapter ist damit nicht bestätigt.

Der Untertitel blieb irrtümlich bei „Interne eSIM“. Das verwendete
RestrictedPreference speichert sein Modell, solange die Administratorsperre
unverändert bleibt. Dadurch kann auch das nächste Klickziel veraltet sein.
Bei dieser Version die Seite verlassen und neu öffnen. Nur dann den
Rückwechsel bestätigen, wenn der Dialog „Interne eSIM“ als Ziel zeigt.

Nach einem Neustart war der Eintrag am Testgerät ungefähr 20 Sekunden
ausgegraut und wurde dann selbständig bedienbar. Das ist eine einzelne
Beobachtung. Welche Startbedingung zuletzt erfüllt war, wurde nicht gemessen.

Nach dem Wechsel zur physischen SIM 2 und erneutem Öffnen der Einstellungen
blieb der Eintrag einmal über zwei Minuten gesperrt. Später zeigte er ohne
Installation eines Updates die richtige Belegung an. Der genaue Zeitpunkt
der Freigabe ist unbekannt.

## Gerätetest mit Build 1798793689

Das signierte OTA vom 1. Januar mit SHA-256
`633bb93a4c61704c29a275560c6ac38cc940665bd00d0a3be421cd11f5d1604a`
wurde erfolgreich installiert. Die physische SIM 2 blieb ausgewählt.
Beim ersten Öffnen direkt nach dem Neustart war keine Sperre erkennbar.

| Wechsel in den Einstellungen | Beobachtung am Testgerät |
|---|---|
| Physische SIM 2 → Interne eSIM | Etwa 4–5 Sekunden. Der Untertitel wechselte auf „Interne eSIM“. Vodafone und O₂ waren im Netz. |
| Interne eSIM → Physische SIM 2 | Etwa 2–3 Sekunden. Der Untertitel wechselte auf „Physische SIM 2“. |
| Physische SIM 2 → Interne eSIM | Erneut etwa 4–5 Sekunden. |

Der Menüpunkt blieb nach den Wechseln bedienbar. Auch beim Neustart mit
ausgewählter interner eSIM war er beim ersten Öffnen sofort nutzbar.
Der anschließende Wechsel auf die physische SIM 2 gelang ebenfalls.
Die Zeiten sind Schätzungen für die Umschaltung. Die Zeit bis zur
Netzeinbuchung wurde nicht separat gemessen. Die lange Sperre aus
Build 1798791369 trat in diesem Durchlauf nicht auf.

### Letztes aktives Profil auf der 9eSIM V3

Mit Vodafone auf der internen eSIM wurde O₂ auf SIM 1 ausgeschaltet.
BetterRoaming war bereits aus. Android zeigte daraufhin auf SIM 1
vorübergehend einen eingeschalteten Eintrag namens `GSMA_TEST` mit
dem Symbol einer physischen SIM. Beide Nutzerprofile blieben sichtbar.
O₂ ließ sich direkt in den SIM-Einstellungen wieder einschalten.
Dabei verschwand `GSMA_TEST` ohne weiteren Eingriff. OpenEUICC und
ein Neustart waren für diesen Wechsel nicht erforderlich.

Im zweiten Durchlauf blieben beide Nutzerprofile der 9eSIM V3 beim
Neustart ausgeschaltet. Danach ließ sich O₂ in den Android-Einstellungen
wieder aktivieren. `GSMA_TEST` verschwand sofort. Die frühere Sperre
nach dem Neustart trat auf Build `1798793689` in diesem Test nicht auf.
Die Herkunft von `GSMA_TEST` und der intern verwendete Aktivierungspfad
lassen sich aus der Anzeige allein nicht ableiten.

## Bedienung und Verhalten

Bei noch unbekannter Modemzuordnung steht dort „SIM-Zuordnung wird geprüft…“.
Bei bekannter Zuordnung und fehlender Telefoniefreigabe erscheint zusätzlich
„Wechsel derzeit gesperrt“. Es gibt keine feste Wartefrist nach dem Start.
Untertitel und Freigabe lesen den aktuellen Compose-Zustand. Die Klickaktion
ermittelt das Ziel beim Antippen erneut. Der Bestätigungsdialog und die
Prüfung der Modemzuordnung bleiben erhalten.

Unter **Einstellungen → Netzwerk und Internet → SIM-Karten** erscheint
im Compose-Bildschirm der Eintrag **Zweiter SIM-Anschluss**. Er zeigt die
aktuelle Belegung. Antippen bietet die jeweils andere Belegung zur
Bestätigung an. SIM 1 bleibt dem ersten Modem zugeordnet. Ein Wechsel
unterbricht die zweite Leitung und kann beide Verbindungen kurz trennen.
Während eines Anrufs, im Flugmodus oder bei einer unklaren Zuordnung ist
der Wechsel gesperrt. Die Administrator- und Geräteeinschränkungen gelten
weiterhin. Eine leere SIM 2 kann die zweite Leitung ohne Dienst lassen.

Die Liste verwendet Karten-ID und physische Slotnummer für die Herkunft.
Bei zwei eindeutig identifizierten, zugeordneten Karten blendet sie
inaktive eSIM-Profile anderer Karten aus. Ausgeschaltete Profile der
erreichbaren Karten bleiben sichtbar. Bei unvollständiger Identifikation
bleiben Einträge vorsorglich sichtbar. Es werden keine Profile gelöscht.
Die Filterung der Oberfläche muss die Ausgabe von `dumpsys isub` nicht ändern.

Für eine entnehmbare eUICC mit einem aktiven, eindeutig zugeordneten
Port ohne aktive Subscription fordert Settings die Aktivierung direkt
über die Karten-ID auf Port 0 an. Damit kann eine alte ICCID die Aktivierung
nicht allein blockieren. Falls Android nach Deaktivierung die Karte oder
den Port gar nicht mehr meldet, greift dieser Pfad nicht. In diesem Fall
war OpenEUICC der bisherige Rückweg. Der genaue Fehler beim Abschalten
des letzten Profils ist noch nicht durch ein Laufzeitprotokoll geklärt.

## Bauen und prüfen

Die [bisherige Integration](build.md) und die [Quellstände](../revisions.txt)
bleiben die Grundlage. Zuerst müssen die ursprünglichen Änderungen aus
`patches/` im Baum vorhanden sein, einschließlich OpenEUICC und der
zugehörigen Abhängigkeiten. Der neue Lauf erwartet diesen Stand vor
Anwendung der Radio-Laborpatches. Er prüft einzelne Eingabe- und
Ausgabedateien per SHA-256. Die zusätzlichen Patches liegen unter
[tools/hybrid](../tools/hybrid/). Sie werden in privaten Kopien angewendet
und in Docker einzeln über den schreibgeschützten Quellbaum gelegt.
Nicht zusätzlich von Hand anwenden.

Erforderlich sind Linux, Python ab 3.11, Git, g++, Docker, das lokale
Builder-Image `lineageos-build:24.0`, die Samsung-Vendor-Dateien, ein
vorbereiteter Android-Baum mit out-Verzeichnis und ausreichend freier
Platz für die Android-Ausgabe. Der Hardwarestand von hardware/samsung
wird anhand der betroffenen Dateien geprüft. Eine vollständige
Reproduzierbarkeit aus einem leeren Checkout ist nicht belegt.

```sh
python3 tools/hybrid /data/github/lineageos
python3 tools/hybrid /data/github/lineageos --full --fresh --jobs 8
```

Der erste Aufruf testet die Quellkopien und simulierte HAL-Zustände.
Der zweite erstellt erstmals einen separaten Build mit target_files,
Vendor-Image und VINTF-Prüfung. Bei einem vorhandenen Laborbuild
`--fresh` weglassen. Bei mehreren Treffern mit `--resume` den Ordner
angeben, der das Unterverzeichnis `build/` enthält. Ein inkrementeller
Lauf aktualisiert diesen Output. Die vorherige signierte Version separat
aufbewahren. Optional mit Kotlin-Compiler und Java die Filterlogik prüfen.

```sh
python3 tools/hybrid/tests/run.py
```

### Private Signierung des Referenzgeräts

`--ota` kombiniert den vollständigen Build mit der privaten Signierung.
Erforderlich sind die eigenen bisherigen Schlüssel, die lokalen Wrapper
`sign.sh` und `ota.sh` in `/projects/lineageos/keys`, OpenSSL,
Android-Hostwerkzeuge und das vorherige signierte target_files-Archiv
neben dem Referenz-OTA unter `/software/lineageos/releases`.
Die privaten Wrapper sind kein Bestandteil dieses Projekts.
`--keys`, `--firmware` und `--reference` erlauben andere Pfade.
Der erwartete SHA-256-Wert des OTA vom 31.12.2026 lautet
`701cf9f0b658ea73e072f58aabe675dda796fad6d073e48251aa22703eebe56c`.

```sh
python3 tools/hybrid --ota --jobs 8
```

Das zusätzliche Signier-Image benötigt beim ersten Erstellen Zugang
zu Ubuntu-Paketquellen. Die Signierung selbst läuft ohne Netzwerk.
Die Schlüssel werden schreibgeschützt eingehängt, die öffentliche
Zertifikatskopie separat beschreibbar. Nachprüfungen umfassen das
Plattformzertifikat von OpenEUICC, Paketintegrität, OTA-Zertifikat,
Gesamtsignatur, Zielgerät, Buildnummer, Zeitstempel und Wipe-Markierung.
Bei einem Signierfehler lässt sich mit `--retry-sign` und der ausgegebenen
privaten `build.json` das bereits gebaute Archiv erneut verifizieren und
signieren. Ausschließlich selbst erzeugte Laufdaten verwenden.
Der Vorgang flasht kein Gerät und veröffentlicht keine Dateien.

## Testplan für den nächsten Build

1. Bisheriges OTA und Wiederherstellungsweg bereithalten. Nur auf dem
   Testgerät installieren. Bei Signaturfehler oder Aufforderung zum
   Löschen abbrechen. Bei einem regulären Update keine Daten formatieren.
2. Mit interner eSIM und SIM 1 starten. Herkunft und Einbuchung beider
   Leitungen prüfen. Das inaktive BetterRoaming-Profil der 9eSIM muss
   wählbar bleiben. Die Profile von SIM 2 sollen verschwinden.
3. Wechsel abbrechen und Zuordnung kontrollieren. Danach bestätigen.
   Auf [0, 2] prüfen. OpenEUICC muss beide Adapter zeigen. Keine
   Erreichbarkeit aus einem eingeschalteten Profil allein ableiten.
4. Zurück auf [0, 1] wechseln. Vodafone, O₂, Anrufe, SMS, mobile Daten
   und Standardleitung prüfen. Nach Neustart erneut kontrollieren.
5. Nur mit einem entbehrlichen Testprofil die letzte aktive Subscription
   der 9eSIM deaktivieren und über Settings reaktivieren. Keine Profile
   löschen. Bei Fehler OpenEUICC verwenden und die andere Leitung prüfen.
6. Auch bei entfernter SIM 2, mit microSD und nach Kartenwechsel testen.
   Gerätekennungen, Telefonnummern, EID, ICCID und QR-Codes vor dem
   Weitergeben von Protokollen entfernen.

Die neue Funktion ist unabhängig vom [ROM-Generator](rom-de.md) für
Build 1798464222. Dessen Patch darf nicht für diesen Build verwendet werden.
Eine OMAPI-SIM-Schnittstelle für die Hersteller-App ist nicht enthalten.

Der [ADB-Testhelfer](../tools/slot/) dokumentiert den ersten Wechsel auf
Build 1798726561. Sein Build-Schutz ist beabsichtigt. Für das neue OTA
ist der Menüeintrag vorgesehen.
