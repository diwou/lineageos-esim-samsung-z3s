# Device test record · 2026-12-28

The [29 December repeat after formatting user data](clean-install.md) confirmed switching and reboot with existing profiles. The QR download below belongs to the earlier test on the configured handset.

The numbers below describe a single device. Never hard-code subscription or card IDs. The removable eUICC was in physical slot 0 (card 1), the internal eUICC in slot 1 (card 0). Both used port 0. Android retained inactive profiles with slot and port -1.

## Regression history

- Build 1798455401 kept profiles on one card embedded when the other card refreshed. Reactivation through Settings still failed.
- Build 1798461104 reactivated a profile on an idle internal port. A switch on the occupied external port sent both requests to slot 1 and disabled the internal line.
- Build 1798464222 sent a single activation request to the intended card on the tested paths. A success callback sometimes preceded the final slot mapping by several seconds.

## Results on the reference device

| Action in Settings | Observed outcome |
| --- | --- |
| Start installation and choose the removable card instead of the preselected internal one in OpenEUICC | QR download succeeded. The inactive BetterRoaming profile appeared in both apps. |
| Switch O2 to BetterRoaming and back | Slot 0 changed from subscription 2 to 4 and back. Vodafone stayed on slot 1. |
| Disable O2 | Slot 0 showed China Mobile as subscription 3 with isEmbedded=0. Both stored external profiles stayed embedded. |
| Enable O2 again | Subscription 2 replaced 3 on slot 0. Vodafone stayed active. |
| Disable and enable Vodafone | Only slot 1 changed. O2 remained active. |
| Reboot | Vodafone and O2 stayed active. BetterRoaming remained inactive. |

China Mobile was absent from the returned eSIM profile list. Its underlying implementation remains unknown. The switch logic uses card and port identity and does not depend on carrier names.

## Repeat the checks

Use a test device with a recovery plan for the profiles. Run `bash tools/status.sh` before and after each operation and wait for the mapping to settle. If the dialog proposes replacing the other card, cancel. A switch affecting the other slot or a missing embedded flag is a regression. The application-enabled flag alone does not establish profile activity.

Keep raw radio logs local. They can contain full identifiers, phone numbers and network details.

## Pending

- Rename and delete a disposable profile.
- Test an ordinary physical SIM beside the internal eSIM.
- Remove and reinsert the external eUICC.
- Verify voice, SMS and data after switches on provisioned lines.
- Repeat on another removable eUICC and rebuild from a clean source tree.
