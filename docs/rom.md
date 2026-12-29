# Reconstruct and test the signed z3s OTA

[Deutsch](rom-de.md) · [Test record](clean-install.md) · [Source build](build.md)

**SM-G988B only.** This is an independently signed LineageOS 24.0 test build with privileged OpenEUICC. Build 1798464222 passed a byte comparison with the signed OTA. On 29 December 2026 the reference handset accepted the OTA reconstructed from the 150.90 MiB patch after formatting user data. All three profiles were visible. Vodafone and O₂ registered again after switching and reboot. A fresh QR download remains untested in this run. Do not treat this build as an official incremental update.

## Reconstruct on Linux

Use Python 3.11+, Brotli (reference 1.1.0), erofs-utils with `dump.erofs --cat` and 6 GiB free. The reference used zlib 1.4. An incompatible encoder can change compressed bytes and cause verification to fail. The checkout contains neither ROM nor binary delta. Proceed only with a trusted patch and the exact signed nightly from 27 December 2026.

```bash
python3 tools/z3s.py apply ~/Downloads/lineage-24.0-20261227-nightly-z3s-signed.zip ~/Downloads/z3s-1798464222.v6delta
```

The known V6 digest is built in. For a fresh delta or compact `.z3s` patch, substitute its path and add `--sha256` followed by the independently confirmed digest. No keys, Docker, root or phone are required. If the builder already produced a test directory, use it directly.

| Input or output | SHA-256 |
| --- | --- |
| Nightly | `a407b0fa06d2c59b1a49e9bbfdeae85341d2ab91c3d588ccaf05a493170a372e` |
| Signed OTA | `688b9f1dbf7d08b657d61ed948b56756f6e9bcdfd5e190af4caabb4c2c094334` |
| Recovery | `1d808320d7067d5b3be5d67ecbfe47642ea4239fd253f83f437e41381b36759d` |
| vbmeta | `205c51e9f1154de05f84abaeacb46cf431e2ba80215b7441b3f16c1f7fbc83d7` |

Run `sha256sum -c SHA256SUMS` inside the new test directory. Compare the OTA digest with the table. Stop on any mismatch. Only the signed OTA ZIP is the sideload package. Keep it zipped. Do not flash a patch, source archive or tool bundle. Recovery and vbmeta are provided for comparison.

## Manual clean installation test

The same build was already installed before formatting. Recovery reported the recurring logical partition geometry warning and finished with status 0. Its cause is unresolved. Stop on a failed installation or signature warning.

1. Use only the already unlocked test handset with the matching custom recovery and a known return path. Stock firmware, switching keys with data retained and other models are outside this procedure. Record firmware, recovery and both cards in the [test record](clean-install.md).
2. Verify an off-device backup, alternative access to accounts and a way to reactivate both profiles with the carrier. Do not delete any profile. Formatting user data does not establish a blank eUICC. Charge the phone, test USB and boot the matching recovery. Stop on unexpected screens.
3. **Destructive manual step.** Only after completing the previous checks, select “Factory reset” and “Format data/factory reset” in recovery. This clears user data including internal storage. Leave EFS, bootloader, modem and the partition table alone.
4. Select “Apply update” and “Apply from ADB”. In the output directory confirm that `adb devices` shows only the intended handset in sideload mode. Run `adb sideload lineage-24.0-20261228-UNOFFICIAL-z3s-signed.zip`. Require success on the phone. Stop on any signature warning or installation error. Reboot without add-ons.
5. Complete setup before restoring any apps or data. Enable USB debugging, authorize the computer and run `python3 tools/z3s.py check-device` from the checkout. This read-only check covers device, build, feature, app path and LPA. Test downloads, both cards, switching, calls, SMS, data and reboot separately. Cancel any unexpected replacement of the other line.

## Maintainers

Run `python3 tools/z3s.py build` or add `--reuse PATH` for the pinned V6 patch. See `build --help` for path overrides. Provide 9 GiB free, the existing signed target ZIP, adjacent signed target_files, the nightly, extracted Samsung tree, e2fsprogs and a C compiler for fresh generation. The tool builds a delta from existing binaries. Source compilation is covered separately.

The baseline audit checks the 276 expected extraction matches and compares the complete OTA. The optional compact encoding replaces eligible literal hash-tree blocks only after exact regeneration. A second full comparison is mandatory for the compact result. Failure or no size benefit keeps V6. Use `--no-avb` to skip this optimization. FEC, signatures and vbmeta remain unchanged. No device verification settings are changed.

Keep the output private. The V6 reports describe physical overlaps before compression. They cannot rule out embedded or modified third-party components. Review [notices](../THIRD_PARTY_LICENSES.md) and [corresponding source](source-release.md) separately.
