# 5. Why selecting slot 0 turned off slot 1

[Guide](index.md) · [Previous](04-telephony.md) · [Next](06-diagnostics.md)

The most consequential failure happened after Android had already found the right profile. Settings selected BetterRoaming on the removable card, disconnected the internal Vodafone line and then failed to activate BetterRoaming. This chapter separates the three decisions involved in a switch. Which subscription does the user want? Which card contains it? Which card will actually receive the command?

## A failed operation, step by step

On build 1798461104, Vodafone was active on slot 1 and O2 on slot 0. BetterRoaming was stored on the same card as O2. The trace has been shortened to remove subscriber information.

| Local time | Component | Event |
| --- | --- | --- |
| 14:09:47.012 | SimOnboardingVM | Target subscription 4, physical slot 0, port 0 |
| 14:09:47.013 | SimOnboardingVM | Start by disabling an enabled profile |
| 14:09:47.027 | OpenEuiccService | Disable received on slot 1, port 0, null ICCID |
| 14:09:48.962 | SubscriptionManagerService | Only subscription 2 remains mapped |
| 14:09:51.924 | SimOnboardingVM | First operation succeeds, result 0 |
| 14:09:52.211 | OpenEuiccService | Activation received on slot 1, port 0 |
| 14:09:53.815 | SimOnboardingVM | Second operation fails, result 2 |

A successful first callback meant that the requested disable had completed. The mapping proved it had affected the wrong line. The error on the second request could not restore Vodafone. Retrying the same sequence would have repeated an unsafe routing decision.

## Why the idle-port fix was insufficient

The first onboarding change directly activated a profile only when no replacement was specified, no active record occupied the target card or logical slot and the port had an empty ICCID. That worked for the internal card after deactivation. It excluded two common situations on the test handset.

- O2 was active while the user selected BetterRoaming.
- A non-embedded subscription appeared on the removable card after the last enabled profile was disabled.

Both cases could reach the original multi-step flow. Its calls used the default EuiccManager. Resolving a physical slot in a helper did not bind those later calls to its card. The [EuiccManager API](https://developer.android.com/reference/android/telephony/euicc/EuiccManager) provides createForCardId for that purpose.

## Where the Settings patch acts

The [consolidated Settings patch](../patches/settings.patch) covers five files. Begin at the entry point matching the user action.

| Source under src/com/android/settings/network | Review focus |
| --- | --- |
| telephony/ToggleSubscriptionDialogActivity.java | Preserve the selected subscription during the toggle flow |
| SwitchToEuiccSubscriptionSidecar.java | Resolve the intended card and port for explicit operations, including disable |
| SwitchToRemovableSlotSidecar.java | Follow the selected subscription through removable-slot handling |
| UiccSlotUtil.java | Allow matching an internal or removable eUICC by card ID |
| SimOnboardingViewModel.kt | Activate a stored profile on an already mapped single-port card |

The distinction is important when reading logs. A successful disable through the sidecar does not exercise the onboarding activation path.

## Decision procedure on the tested build

The new branch in startEuiccSimSwitching applies to a concrete target outside a slot remapping operation, with multi-SIM enabled, multiple detected eUICCs and no detected eUICC advertising MEP. Within that branch the code does the following.

1. Check that the selected embedded subscription matches the requested ID and has a non-negative card ID. Require one matching eUICC and a valid physical slot.
2. Require exactly one port on that card. It must already be active, have valid logical and port indices and agree with any explicit port request.
3. Collect active subscriptions sharing either the card ID or the logical slot. The broad match exposes contradictory mappings. Accept an idle port only with an empty set and empty ICCID. For an occupied port require exactly one record matching card, logical slot and port. A non-embedded occupant is accepted only on a removable card.
4. If the dialog supplied a subscription to remove, require that its ID match the occupant. Refuse an inconsistent selection before sending a command.
5. Obtain an enabled manager bound to the card. Record the mapping for the ongoing operation, issue one switch and return.

The decisive call pair is shown below in abbreviated Kotlin. The surrounding validation and result handling are part of the implementation.

```kotlin
val manager = euiccManager?.createForCardId(card.cardId)
manager?.switchToSubscription(subId, port.portIndex, callbackIntent)
```

This avoids a separate preliminary disable in the direct path. The framework and LPA still handle the actual replacement on the selected card. The guard does not cover every topology. Devices with MEP, missing cards or a remapping operation can still use other paths. A card removal between lookup and execution also needs separate testing.

## What success looked like

| Target | Previous occupant | Command destination | Result |
| --- | --- | --- | --- |
| BetterRoaming 4 | O2 2 | Card 1, slot 0, port 0 | Vodafone remained mapped |
| O2 2 | BetterRoaming 4 | Card 1, slot 0, port 0 | Vodafone remained mapped |
| O2 2 | China Mobile 3 | Card 1, slot 0, port 0 | Record 3 became inactive |
| Vodafone 1 | None | Card 0, slot 1, port 0 | O2 remained mapped |

For the first switch the callback succeeded at 14:47:34.132. The new mapping appeared at 14:47:37.603, roughly 3.5 seconds later. For the reverse switch the mapping appeared before the callback. Tests should wait for both the outcome and the expected stable mapping instead of assuming an event order.

A later inventory read on the other eUICC is normal. Distinguish an onGetEuiccProfileInfoList request from an onSwitchToSubscriptionWithPort request before reporting a wrong-card operation.
