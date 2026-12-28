# 3. Integrating the device and the Local Profile Assistant

[Guide](index.md) · [Previous](02-architecture.md) · [Next](04-telephony.md)

The build has three independent jobs. It must advertise the feature, install an eligible LPA and describe the actual slots. A successful APK build checks only part of the second job.

## Product wiring

In the Samsung device project, `lineage_z3s.mk` inherits `vendor/custom/config/z3s.mk`. The [configuration fragment](../config/z3s.mk) adds the OpenEUICC module to PRODUCT_PACKAGES and copies the standard eUICC feature XML into the system permissions directory. The [installer](../tools/install.py) handles this integration separately from the overlay patch. Simply applying the four exported diffs leaves this step outstanding.

The feature declaration lets software discover the capability. It cannot change the hardware reported by the radio. Check that the intended service is installed as well as the feature.

```bash
adb shell pm list features | grep -F 'android.hardware.telephony.euicc'
adb shell cmd package query-services --brief -a android.service.euicc.EuiccService
adb shell pm path im.angry.openeuicc
```

Look for the exact base feature and the expected OpenEUICC service. A list of candidates alone does not establish which service handled an operation. Correlate a request with the service log before diagnosing the card.

## Hardware classification

The resource overlay already shipped as FrameworkResOverlayDevice. The [device patch](../patches/z3s.patch) adds an integer array to its res/values/arrays.xml. Its only entry is the physical slot of the soldered chip.

```xml
<integer-array name="non_removable_euicc_slots">
    <item>1</item>
</integer-array>
```

Check the effective resource and runtime state after boot.

```bash
adb shell cmd overlay lookup android android:array/non_removable_euicc_slots
adb shell dumpsys activity service TelephonyDebugService |
    grep -E 'mUiccSlots\[|mIsEuicc=|mIsRemovable=|mPortIdxToPhoneId'
```

The reference returned 1 for the array. Slot 0 was an eUICC and removable. Slot 1 was an eUICC and non-removable. Port 0 mapped to phone 0 on the first card and phone 1 on the second. These observations establish the expected topology for the switching logic. An empty tray or an ordinary SIM changes the expected result.

## Building the privileged variant

The reference build uses the source tree under vendor/custom/openeuicc-source, the separate dependencies project and the native cJSON and lpac submodules. See [Build notes](build.md) for the corresponding revisions. The old prebuilt APK import defined the same permission XML module. Soong stopped before compiling because both Android.bp files declared that name. Keep only the intended definition active.

The installed build included the following components.

| Relative to system_ext | Purpose |
| --- | --- |
| priv-app/OpenEUICC/OpenEUICC.apk | Privileged application, provisioning UI and EuiccService |
| lib64/liblpac-jni.so | Native interface used by the profile management code |
| etc/permissions/privapp_whitelist_im.angry.openeuicc.xml | Permission allowlist for this package |

The reference manifest requests privileged phone state access, phone state modification, embedded subscription management and privileged secure element operations. The allowlist contains READ_PRIVILEGED_PHONE_STATE, MODIFY_PHONE_STATE, WRITE_EMBEDDED_SUBSCRIPTIONS and SECURE_ELEMENT_PRIVILEGED_OPERATION. The patch removes FOREGROUND_SERVICE and POST_NOTIFICATIONS from this privileged list. That edit alone does not remove a permission request from a merged manifest or determine the user's notification preference.

See [Android privileged permission allowlists](https://source.android.com/docs/core/permissions/perms-allowlist) and the [OpenEUICC build instructions](https://github.com/estkme-group/openeuicc).

## Why the service also needed a change

In the pinned version, OpenEuiccService.kt checked whether any internal eUICC existed. If it found one, shouldIgnoreSlot excluded removable cards. With no internal eUICC it admitted only the first eUICC. This policy explains why correctly identifying the Samsung chip could make the external card disappear from Android's view.

The [OpenEUICC patch](../patches/openeuicc.patch) looks up the requested physical slot and accepts it when the associated card reports isEuicc. Missing card information produces a warning and the request is ignored. A conventional SIM therefore does not qualify simply because it occupies the same tray.

The reference logs also show an OMAPI attempt on slot 0 followed by a successful TelephonyManager connection. An OMAPI warning in isolation is inconclusive. Inspect the next connection attempt and the resulting inventory before changing permissions.

## Confirm the actual binary

The first source build inherited Android version labels. The custom manifest now identifies version code 1797095331 and version name v1.7.2-31-ga7287a3-multislot.1. Compare these with the package reported by the device.

```bash
adb shell getprop ro.build.version.incremental
adb shell dumpsys package im.angry.openeuicc |
    grep -E 'codePath=|versionCode=|versionName='
```

One earlier update showed old package metadata despite matching APK bytes in the signed target archive and on the device. ART also reported a stale dex layout. These observations did not isolate a single cause. Check the incremental number, APK contents, signer and runtime logs independently before attributing a failure to the patch.
