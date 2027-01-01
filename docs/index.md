# Dual eUICC on the Samsung Galaxy S20 Ultra 5G

[SIM 2 und interne eSIM umschalten (DE)](hybrid-de.md)

[ROM erzeugen (DE)](rom-de.md) · [Reconstruct the signed OTA (EN)](rom.md) · [Clean installation record](clean-install.md)

This guide follows one practical question. How can the user switch profiles on a removable eUICC while leaving the built-in Vodafone line connected? On the first attempt the phone turned off Vodafone. On build `1798464222` the same operation changed only the external profile. The chapters explain why.

The reference is the SM-G988B (`z3s`) with LineageOS 24.0, Android 17 and a removable eUICC. The tests cover this particular device and configuration. This is an independent project.

| Start here if you want to… | Chapter |
| --- | --- |
| Understand why a phone with eSIM hardware can lack profile management | [1. What a LineageOS build needs](01-lineageos.md) |
| Follow a QR download and identify the correct card, slot and port | [2. Android's model of two cards](02-architecture.md) |
| Connect the Samsung overlay, product configuration and OpenEUICC | [3. Device and LPA integration](03-integration.md) |
| Understand why a refresh made the other profile disappear | [4. Reconciling subscriptions](04-telephony.md) |
| Trace the wrong-card failure and the fix in Settings | [5. Switching a profile safely](05-switching.md) |
| Repeat the tests or diagnose a regression without sharing subscriber data | [6. Field guide](06-diagnostics.md) |
| Review the evidence and limits before porting or releasing | [7. Maintaining the patch set](07-maintenance.md) |

For commands, see the [build notes](build.md). For the results from the reference handset, see the [test record](tests.md). The [revision list](../revisions.txt) identifies the source versions behind the patches. Upstream documentation describes the platform contract. The observations in this guide describe one implementation of that contract.

**Terminology.** An eUICC is the secure component that stores profiles. A profile holds the subscription credentials. A removable eUICC fits in a physical SIM tray and can still hold downloadable profiles. The word “eSIM” is often used for all three concepts. The distinction matters whenever Android asks which SIM to replace.
