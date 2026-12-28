#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -eo pipefail
adb shell dumpsys isub | awk '/SubscriptionInfoInternal: id=/ {
 for(i=1;i<=NF;i++) if($i~/^(id|simSlotIndex|portIndex|isEmbedded|isRemovableEmbedded|cardId|areUiccApplicationsEnabled)=-?[0-9]+$/) printf "%s ",$i
 print ""
}' | sort -u
