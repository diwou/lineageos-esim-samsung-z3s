# 7. Maintaining the patch set

[Guide](index.md) · [Previous](06-diagnostics.md)

The reference is the tested device state from 28 December 2026. A later branch can retain the same class names while moving an activation path to another component. Treat behaviour on the handset as the acceptance criterion.

## What is reproducible today?

| Evidence | What it establishes | Remaining uncertainty |
| --- | --- | --- |
| SHA-256 checksums in patches/SHA256SUMS | Local patch bytes agree with the recorded list | The list must itself come from a trusted checkout |
| Eight revision checks | The selected six repositories and two submodules match the recorded commits | The recovered LineageOS manifest and vendor environment are outside this lock |
| Installer verification on the original builder | Reconstructing the selected files from HEAD plus the patches reproduced the installed source edits and product wiring | This does not rebuild the ROM |
| Signed OTA and runtime checks | The reference package passed its recorded checks and the handset booted build 1798464222 | Another device, key set or firmware revision is a separate test |

The patch repository uses Git SHA-256. The pinned upstream commits retain the original identifiers of their own repositories. Changing the object format of the documentation repository does not change those upstream identities.

## Verify the existing builder

Run these commands from the patch repository on the Docker host. They copy the verifier and its inputs into a new temporary directory inside the container. They do not apply changes to the source tree.

```bash
(
set -eu
builder=lineageos-builder
dest=$(docker exec -u ubuntu "$builder" mktemp -d)
printf 'Verification files are in %s\n' "$dest"
for item in tools config patches revisions.txt; do
    docker cp "$item" "$builder:$dest/"
done
docker exec -u ubuntu "$builder" python3 "$dest/tools/install.py" /src --verify
)
```

The account must be able to read the copied files and access the Git projects. A successful run checks all four patch groups and the inclusion of the product configuration. See the [build guide](build.md) for a separate, fresh source tree.

## Porting checklist

1. Save a clean baseline for the target device. Determine whether it already advertises the feature, supplies an LPA and correctly distinguishes removable slots. Inspect the active overlay. Never copy the z3s slot number on the strength of the model name alone.
2. Compare the upstream revisions with the [recorded pins](../revisions.txt). Review the changed methods at the new revision. Search for all switchToSubscription calls reached by enable, disable and replacement flows. A clean patch application cannot prove that a new UI still invokes those methods.
3. Review the LPA's slot policy and how it reports unavailable, empty and disabled inventories. Review the framework's cleanup scope. Drop a local change only after verifying that upstream covers the original regression.
4. Build the components, then produce a full image with a distinct build number. Confirm the installed package version, service, effective overlay and active mapping. Preserve signing continuity for upgrades.
5. Exercise the [field tests](06-diagnostics.md) and record results against the actual incremental number. Include negative cases such as a conflicting replacement and an unavailable card on a test setup that can recover from loss of service.
6. Regenerate consolidated patches from the reviewed source state in a separate checkout. The exporter expects the recorded pins and refuses to replace an existing patches directory. Update the pins deliberately for a new baseline. Check that the exporter still covers every modified file.

## What should stay outside the patch repository?

Keep private keys, signed images, vendor blobs, activation codes, SIM identifiers and unfiltered logs outside Git. Document external build prerequisites and signing expectations without publishing account-specific details. A clean checkout still needs an appropriate device tree, vendor inputs and its own release process.

## Open questions

The original adapter exposed an unexpected non-embedded identity after its last enabled profile was disabled. The logs show the transition but cannot identify its firmware mechanism. A second adapter is the most useful comparison. Testing with an ordinary physical SIM is equally important because that changes the number of detected eUICCs and can bypass the direct activation branch.

The [device record](tests.md) also leaves renaming, deletion, physical removal, reinsertion and end-to-end voice, SMS and data after switching open. Record each result separately. Avoid inferring network service from the profile callback alone.
