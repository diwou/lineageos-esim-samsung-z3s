# SM-G988B · Protokoll der Neuinstallation / Clean installation record

**Status: offen / pending** · Build 1798464222 · [DE](rom-de.md) · [EN](rom.md)

Keep a private copy. Record pass, fail or skipped for each row. Omit phone numbers, EID, ICCID, QR codes, activation secrets and raw radio logs. Use card A for the built-in eUICC and B for the removable one.

| Prüfschritt / Check | Erwartung / Expected | Ergebnis / Result |
| --- | --- | --- |
| Datum, Modell, Firmware, Recovery | SM-G988B, unlocked, matching recovery recorded | — |
| Ausgangszustand / Baseline | A and B recorded separately, backup readable, recovery plan ready | — |
| Patch, SHA-256, OTA | Trusted patch, all checksums match | — |
| Format data | Recovery reports success, no manual profile deletion | — |
| Sideload | Recovery accepts signature and reports success | — |
| Erster Start / First boot | Setup opens before any restore, record elapsed time | — |
| check-device | Device, build, feature, privileged app, LPA present | — |
| Karten / Cards | Record existing profiles on A and B before downloading anything | — |
| Testprofil / Download | Disposable profile on chosen card, other card unchanged | — |
| A aktiv, B wechseln | Switch B1 → B2 → B1, A stays registered | — |
| B aktiv, A schalten | Disable and enable A, B stays registered | — |
| Telefonie, SMS, Daten | Test each provisioned line independently, record defaults | — |
| Neustart / Reboot | Active profiles and defaults persist | — |
| Rückweg / Recovery | Record deviations and recovery steps if needed | — |

A previous successful switch on a configured handset is separate evidence. A profile still stored on a card does not prove that downloading a new profile works. See [field checks](06-diagnostics.md).
