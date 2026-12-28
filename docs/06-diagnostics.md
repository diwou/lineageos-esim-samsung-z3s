# 6. Field guide for a second handset or a regression

[Guide](index.md) · [Previous](05-switching.md) · [Next](07-maintenance.md)

Start with read-only checks. Use a disposable profile for operations that might consume a carrier activation or interrupt service. Keep a working connection and a recovery route independent of the line being tested. Never delete a working profile just to see whether its QR code can be reused.

## Establish a baseline

Use an authorized ADB connection to the intended phone. The reference device ran a userdebug build. Access to service dumps varies with build type. If the status helper is empty, check ADB access and the dump format before concluding that there are no profiles.

```bash
adb shell getprop ro.product.device
adb shell getprop ro.build.version.incremental
adb shell getprop persist.radio.multisim.config
adb shell cmd overlay lookup android android:array/non_removable_euicc_slots
bash tools/status.sh
```

Record the active profile on each card and the default lines for calls, messages and data. A user choice in the onboarding dialog can change these defaults independently of activation. Confirm the [runtime card classification](03-integration.md) before applying the slot numbers used below.

## Follow one switch without collecting a full radio log

Run the following on the Linux host in one terminal. The expression selects routing and result events. The final filter is a precaution. Review even filtered output before sharing it.

```bash
adb logcat -b all -T 1 -v time |
  grep --line-buffered -E 'MultiSlot:|onEuiccSimSwitchingCallback|eSIM target cardId=|current mapping |Mark the deleted sub|Found slotId=' |
  sed -u -E 's/[0-9]{10,}/[redacted]/g'
```

Run `bash tools/status.sh` in a second terminal before the action and again after the mapping settles. A dump can contain multiple sections for the same record. The helper sorts unique lines. If two rows for one ID disagree, repeat after the refresh and check the live mapping. The numeric IDs below are examples from the test handset.

## Exercise both occupied and empty ports

1. Start with one active profile per card. Add a disposable profile through Settings. In OpenEUICC verify the destination before scanning the QR code. Decline immediate activation if offered. Expect two stored profiles on the removable eUICC.
2. Select the new profile in Settings while the previous external profile is still active. If the UI proposes replacing the internal line, cancel. Expect a direct activation for the external card and a single change of occupant. Switch back.
3. Disable the active external profile. On this adapter a China Mobile record appeared. On another adapter the port may stay unoccupied. Check that the two downloaded profiles remain visible and embedded.
4. Reactivate the original external profile. Confirm the occupant changes on the external card while the internal mapping stays stable.
5. Disable and reactivate the internal profile. Validate the external mapping during both steps. Reboot and repeat the baseline checks.

## Interpret the failure before changing the build

| Symptom | First check | Reason |
| --- | --- | --- |
| Add-SIM entry missing | Feature, service candidate and package path | The device needs the complete product integration |
| Internal profile works, removable one absent | Compare physical slot flags with the LPA filter | The original filter hid removable cards when an internal card existed |
| A profile alternates between embedded and ordinary | Correlate card query and cleanup times | A partial inventory may have cleared a different card's flag |
| Settings reports a conflicting replacement | Compare target, occupant and proposed removal IDs | The direct path stopped before switching |
| Callback succeeds but the old profile is still shown | Wait for the mapping and repeat the status command | Callback and database updates can arrive in either order |
| Other line disappears | Stop switching and inspect slot, card and mapping | A disable may have reached the default card |
| Correct profile active but no network | Check plan validity, network registration and defaults separately | A successful switch alone does not establish service |

If a line was disabled accidentally, inspect the stored profiles in OpenEUICC. On the reference handset, selecting the intended card and enabling its existing profile restored the line. Do not start a fresh download until you have established that the profile is actually missing.

## Reporting a result

Include device variant, build number, card type, action, callback, final mapping and whether the other line stayed active. Raw logs may contain full ICCIDs, EIDs, IMSIs, SIP addresses, phone numbers, activation data and Wi-Fi identifiers. Keep those out of the repository. A useful report can be as short as the following.

> SM-G988B, build 1798464222. External card 1, port 0. Selected subscription 4 while 2 was active. Callback 0. Slot 0 changed to 4 after the callback. Slot 1 stayed on 1. Both external profiles remained embedded.
