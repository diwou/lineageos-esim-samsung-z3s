# 1. Why eSIM management can be missing on LineageOS

[Guide](index.md) · [Next chapter](02-architecture.md)

A phone can register on a network using a previously enabled profile while offering no way to download another one. The modem can use the enabled subscription independently of the Android screens and services responsible for changing profiles. That distinction explains why a successful call is a poor test of the profile manager.

## What Android supplies

Android exposes an application interface through `EuiccManager`. The telephony framework processes requests and connects to an implementation of `EuiccService`. The Local Profile Assistant (LPA) provides the device-side profile management functions. Its user interface can handle the QR code and provisioning flow. Its service handles requests from the framework.

[AOSP's implementation guide](https://source.android.com/docs/core/connect/esim-overview) explicitly describes the LPA as a system application that the device integrator must supply and connect to Android. Compiling code that calls the Android API establishes only that the API is present. The running image still needs an eligible service, access to the secure component and an accurate description of the hardware.

A QR scanner alone cannot supply those pieces. Conversely, seeing profiles in a standalone card manager establishes that the manager can talk to the card through some transport. Android Settings may still have an incomplete view of the available profiles.

## What varies between LineageOS devices

LineageOS builds combine shared Android code with product-specific packages, resource overlays, hardware interfaces and vendor components. Two examples illustrate why a blanket statement about all LineageOS builds would be misleading.

- The [Google gs201 product configuration on lineage-23.2](https://github.com/LineageOS/android_device_google_gs201/blob/lineage-23.2/common.mk) includes the eUICC feature declaration and a Pixel overlay.
- The [Motorola fogo extraction list on lineage-23.2](https://github.com/LineageOS/android_device_motorola_fogo/blob/lineage-23.2/proprietary-files.txt) lists a vendor-supplied EuiccGoogle APK and permission configuration.

These are examples of device integration choices in other branches. An entry in a source file alone cannot prove that a particular release works with a particular carrier. Neither example establishes the reasons behind the Samsung maintainers' decisions. We have no evidence of a project-wide ban, a specific licensing decision or a deliberate removal for this model.

## What the z3s investigation actually established

The starting configuration did not deliver the complete workflow tested here. The project added an explicit eUICC feature declaration and built OpenEUICC into the product. That made the service available to the system. The rest of the investigation exposed problems at three different points.

| Observation | What it established | Change |
| --- | --- | --- |
| Both eUICCs were classified as removable | Android lacked the correct distinction for this hardware | Identify physical slot 1 in the device overlay |
| The LPA filtered removable cards when it detected an internal eUICC | Both cards could exist while one was excluded from service operations | Evaluate the requested slot on its own merits |
| A successful query for one card cleared the embedded flag on the other | A partial response was treated as a complete inventory | Limit reconciliation to successfully queried cards |
| Settings selected external slot 0 but the service received slot 1 | Target selection and command routing diverged | Bind the manager to the selected card before switching |

The first two changes interact. Correcting the hardware description makes the original LPA see an internal eUICC. That activates its policy of ignoring removable cards. Testing only the internal card after the overlay change would have missed this regression.

## Why this project uses OpenEUICC

The project needed a service that could be built with the ROM, inspected at the slot-selection boundary and adapted for two eUICCs. [OpenEUICC](https://github.com/estkme-group/openeuicc) met those requirements. The tested path starts in Android Settings and hands provisioning to OpenEUICC. It does not depend on Google's SIM Manager.

The scope is deliberately narrow. This work does not add a radio interface to an unsupported modem, unlock carrier provisioning, or establish that a different Galaxy S20 variant has the same wiring. The [LineageOS z3s device tree](https://github.com/LineageOS/android_device_samsung_z3s) and the [pinned revisions](../revisions.txt) are the starting points for comparing another build.
