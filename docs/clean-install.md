# SM-G988B · Protokoll der Neuinstallation / Clean installation record

**29.12.2026 · Profilwechsel und Neustart bestanden / switching and reboot passed** · Build 1798464222 · [DE](rom-de.md) · [EN](rom.md)

Das SM-G988B lief vor dem Formatieren bereits mit Build 1798464222 und passender Recovery. Die eSIM-Profile wurden nicht manuell gelöscht. Die Prüfung erfolgte vor einer Rücksicherung und ohne erneute DSDS-Konfiguration per ADB. Der Test belegt keine Erstinstallation ausgehend von Samsung-Firmware und keine Garantie für den Profilerhalt auf anderen Geräten.

The starting point was the same custom build with matching recovery. The user tested existing profiles without restoring a backup or manually setting DSDS again. Stock firmware migration and a fresh eUICC were outside this test.

| Prüfschritt / Check | Ergebnis / Result |
| --- | --- |
| Gerät / Device | SM-G988B · G988BXXSNHYB1 · recovery matched byte for byte |
| Rekonstruktion / Reconstruction | 150.90 MiB compact patch · OTA byte comparison and all five checksum checks passed |
| Recovery | Format data, then ADB sideload · status 0 · recurring logical partition geometry warning, cause unresolved |
| Erster Start / First boot | OpenEUICC visible and functional, three SIM entries, Vodafone and O₂ registered |
| OpenEUICC | All stored profiles visible |
| O₂ → BetterRoaming → O₂ | Vodafone stayed active on the built-in eUICC |
| Vodafone aus/ein / off/on | O₂ stayed active on the removable eUICC |
| Neustart / Reboot | Vodafone and O₂ both registered again |
| Noch offen / Pending | Fresh QR download, calls, SMS, data per line and separate ADB check on this installation |

The earlier QR download on the configured handset is recorded in [tests](tests.md). See [field checks](06-diagnostics.md) for repeat runs. Keep subscriber identifiers and raw logs private.
