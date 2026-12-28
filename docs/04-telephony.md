# 4. How refreshing one card hid profiles on the other

[Guide](index.md) · [Previous](03-integration.md) · [Next](05-switching.md)

The most misleading symptom was an active line that suddenly looked like an ordinary SIM. The modem still had a subscription. Android had changed how it classified that subscription. The evidence came from comparing the LPA's successful inventories with the subsequent database updates.

## Reconstructing the failure

The reference phone initially had one profile on each card. Subscription 1 belonged to the internal card 0. Subscription 2 belonged to removable card 1. The following times come from the failing build's local log. Subscriber identifiers have been omitted.

| Time | Framework event | Consequence |
| --- | --- | --- |
| 11:38:49.127 | Successful profile query for card 1 | The external profile is present |
| 11:38:49.128 | Mark subscription 1 as non-embedded | The internal profile loses its embedded flag |
| 11:38:49.437 | Successful profile query for card 0 | The internal profile is present again |
| 11:38:49.439 | Mark subscription 2 as non-embedded | The external profile loses its embedded flag |

The log described a deleted subscription. The code at that point called setEmbedded with false. No corresponding profile deletion command to the eUICC was demonstrated. A refresh in the opposite order could make the other card appear broken.

## The scope error

In the pinned SubscriptionManagerService.java, updateEmbeddedSubscriptions collects subscription IDs found during a refresh. Its cleanup pass visits embedded database records missing from that set. A refresh can cover a subset of cards, and a request that visits both cards can obtain a usable response from only one.

Consider a refresh of card 1 alone. Its result contains subscription 2. A global comparison against the database set {1, 2} finds subscription 1 missing. But the query never established anything about card 0. It is unsafe to draw a deletion conclusion about that card.

## The revised rule

The [telephony patch](../patches/telephony.patch) retains the set of observed subscription IDs and adds successfulCardIds. A supported, non-negative ID enters this second set only after the response passed the existing success checks and returned a non-null profile list. The code also checks the controller's default eUICC ID against UNSUPPORTED_CARD_ID.

The following pseudocode describes the cleanup decision.

```text
for each database record:
    if the record is embedded
       and its card ID belongs to successfulCardIds
       and its subscription ID is absent from embeddedSubs:
        clear the record's embedded flag
```

An inactive profile can still be present in the inventory. No slot assignment is required for it to survive this comparison.

| Response for a card | Eligible for missing-profile cleanup? |
| --- | --- |
| Card omitted from this refresh | No |
| Null result, error or null profile list | No |
| Unsupported card identification or negative ID | No |
| Successful empty list and supported ID | Yes, for this card |
| Successful list of enabled and disabled profiles | Yes, only for records missing from that list on this card |

An empty list is significant. The implementation records a successful card before testing whether its list is empty. If a third-party LPA incorrectly reports a transient failure as a successful empty inventory, cleanup can still hide records on that card. Conversely, an unidentifiable or absent card can leave stale records until a later authoritative refresh. These are review points for future ports.

## How to verify a fix

The first successful reconciliation build was 1798455401. Both cards retained isEmbedded=1 across alternating refreshes. Later, with two profiles on the external card, the observed counts were two for card 1 and one for card 0. Deactivating O2 gave it slot and port -1 while keeping its embedded flag. This is the intended distinction between a disabled profile and a missing profile.

The strongest regression test would feed the service a successful inventory for one card and a failed inventory for the other, then reverse the order. Include a successful empty list and an inactive profile in separate tests. These are proposed automated cases. The [handset record](tests.md) documents the cases actually exercised.
