# 2. Android's model of two cards

[Guide](index.md) · [Previous](01-lineageos.md) · [Next](03-integration.md)

The most useful fact from the handset was that **both cards used port 0**. A request specifying only port 0 can be perfectly valid and still reach the wrong chip. The card supplies the missing context.

## The identifiers on the reference handset

| Physical slot | Hardware | Public card ID | Port | Logical slot | Enabled profile at baseline |
| --- | --- | --- | --- | --- | --- |
| 0 | Removable eUICC | 1 | 0 | 0 | O2, subscription 2 |
| 1 | Internal eUICC | 0 | 0 | 1 | Vodafone, subscription 1 |

The public card IDs happen to be the reverse of the physical slot numbers. The logical slots happen to match the physical slots here. Neither relationship should be used as a conversion rule.

| Identifier | Meaning | Where it matters |
| --- | --- | --- |
| Physical slot | Hardware position in the device | Device overlay and LPA slot argument |
| Logical slot | Android's current mapping to a phone instance | Checking whether the expected line still occupies a modem slot |
| Card ID | Android's public handle for a card | Selecting a card-specific EuiccManager |
| Port index | Interface on one card | Selecting the port within that manager |
| Subscription ID | Local record for a particular subscription | Choosing the target in Settings |
| EID | Identifier of the eUICC | Provisioning and private troubleshooting |
| ICCID | Identifier of a SIM or profile | Matching the requested profile on the card |

Keep EIDs and ICCIDs private. Use the local numeric handles in reports. After a reset, card replacement or reprovisioning, rediscover the mapping.

## Stored, enabled and registered

After the BetterRoaming download, the external card held both O2 and BetterRoaming. O2 occupied logical slot 0. BetterRoaming was visible with `isEmbedded=1`, `cardId=1`, `simSlotIndex=-1` and `portIndex=-1`. Its database row described a stored profile without a live mapping. The hardware still exposed port 0. This is why the activation path looks up the card's current port rather than passing the inactive record's negative port index.

The following questions require separate observations.

1. Does the LPA return the profile in a successful inventory?
2. Does Android retain an embedded subscription record for it?
3. Is that record currently mapped to a logical slot?
4. Has the modem registered for the desired network services?

The flag `areUiccApplicationsEnabled` stayed at 1 even when Vodafone had no slot. It cannot answer question 3. Similarly, a profile on a trial eSIM can be enabled without an active data package.

## DSDS and MEP

Dual SIM Dual Standby (DSDS) accommodated two active subscriptions in this configuration. Multiple Enabled Profiles (MEP) concerns several profiles enabled on a single eUICC through distinct ports. Each tested card reported MEP support as false. The device could therefore demonstrate two active eSIM subscriptions using two separate cards. On one card, selecting BetterRoaming replaced O2.

See [Android's MEP model](https://source.android.com/docs/core/connect/esim-mep) for the distinction between physical slots, ports and logical mappings. The direct switch described in this guide deliberately excludes MEP configurations.

## Two paths through the stack

**Adding a profile.** The user starts the add-SIM flow in Settings. OpenEUICC displays a target selector and accepts the QR code. The LPA uses the activation information to communicate with a subscription provisioning server (SM-DP+) and install a profile on the selected eUICC. Android subsequently refreshes its inventory. In this test the selector initially pointed at the internal card. The tester changed it to the external card and verified that the external profile count increased to two.

**Selecting a stored profile.** Settings already knows a subscription ID. The patched flow resolves its card and mapped port, obtains a card-specific manager, then requests a switch. Android's telephony service passes the physical slot, port and profile identity to the LPA. The LPA performs the operation. Settings receives an asynchronous result while the radio and subscription database update their views.

A successful download exercises a different path from a switch. The account used for calls, messages and data is another independent choice. In the reference test the user explicitly chose Vodafone for all three defaults.
