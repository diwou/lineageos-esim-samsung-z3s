# LineageOS eSIM support for Samsung Galaxy S20 Ultra 5G (SM-G988B / z3s)

Use the built-in eSIM and a removable eUICC together on the Galaxy S20 Ultra 5G (SM-G988B). Android Settings handles profile selection. OpenEUICC handles QR downloads and card operations. This is an independent development snapshot.

The reference device ran LineageOS 24.0, Android 17 (API 37), userdebug, build **1798464222** on 28 December 2026. Dual SIM dual standby was enabled. Each card exposed one port. Two profiles were active at once, one per card. Multiple enabled profiles on a single card were outside the test scope.

The project uses Git SHA-256 object IDs and SHA-256 checksums for exported patches. The upstream commit IDs in revisions.txt retain the format of their respective source repositories. Run `git rev-parse --show-object-format` in this checkout to verify the local format.

## Reconstruct the signed test ROM

[Deutsche Anleitung](docs/rom-de.md) · [English instructions](docs/rom.md) · [Clean installation record](docs/clean-install.md)

Build **1798464222** targets the SM-G988B only. The 150.90 MiB compact patch reconstructed the signed OTA byte for byte. After formatting user data and sideloading that ZIP, the reference phone switched existing profiles and registered both lines again after reboot. See the [device results](docs/clean-install.md). The binary patch is under private review. This repository contains the tool and documentation. Do not flash a source archive or a delta.

Use `python3 tools/z3s.py --help` to choose between reconstructing a ROM from an exact nightly and a trusted patch, preparing a patch from existing build artifacts, and checking an installed device over ADB. No command formats or flashes a phone.

The [German project article](https://dirkwouters.de/lineageos-24-0-auf-dem-samsung-galaxy-s20-ultra-endlich-mit-esim-unterstuetzung/) describes the dual-eSIM experiment.

## Contents

- [Third-party licences and notices](THIRD_PARTY_LICENSES.md) for build 1798464222.
- [Build notes](docs/build.md) cover source versions, integration and release checks.
- [Device tests](docs/tests.md) record the observed behaviour and outstanding checks.
- [Source revisions](revisions.txt) pin the six relevant projects and two native submodules.
- [Product configuration](config/z3s.mk) enables the Android feature and includes OpenEUICC.
- [Status helper](tools/status.sh) prints numeric subscription fields over ADB.

## Capturing the reference build

Run `python3 tools/export.py` from the host with Docker access to the running builder. The default container is `lineageos-builder`. Set BUILDER to override it. The script checks source revisions and product wiring, then reads ten selected files as diffs against HEAD. It creates four consolidated patches and a checksum list. It refuses to overwrite an existing patches directory. Review the resulting files locally before sharing.

A checkout without `patches/SHA256SUMS` contains documentation and capture tools only. The builder's original numbered patches remain separate. Applying both series to the same tree will cause conflicts.

## How the changes work

| Layer | Change |
| --- | --- |
| Samsung device overlay | Mark physical slot 1 as the built-in eUICC using non_removable_euicc_slots. Verify numbering before porting. |
| OpenEUICC | Accept both identified eUICCs, including the removable one. Set the custom build version and narrow the privileged permission list. |
| Telephony | Reconcile missing profiles only for supported card IDs with a successful, non-null profile list. An empty list is distinct from a failed query. |
| Settings | Resolve the target card and port. Bind the switch request to that card. On the tested dual-eUICC configuration a direct switch avoids disabling the default eUICC first. |

The direct path checks DSDS, more than one eUICC, no MEP, a single active port on the target and consistent occupant information. A conflicting replacement fails the operation. Other configurations can still enter the original switching logic. Do not extrapolate these results to other devices.

No signing material, system images, proprietary vendor files or raw device logs are distributed here. Keep upstream attribution and review the respective project licences before redistribution.

[Hybrid SIM 2 and internal eSIM (DE)](docs/hybrid-de.md) · Hardware switching tested on 1798726561. Settings profile filtering observed on 1798791369. On 1798793689, switching worked in both directions in Settings. The control was ready on first opening after reboot with either selection. With both user profiles on the 9eSIM V3 disabled at boot, O₂ could be reactivated directly in Settings.

[Technical guide to dual eUICC support](docs/index.md)

## Licensing and source packages

Original tools and configuration use Apache-2.0. Original documentation uses
CC BY-SA 4.0. The OpenEUICC patch uses GPL-3.0-only. See [licensing by file](LICENSE),
[third-party notices](THIRD_PARTY_LICENSES.md) and the
[source and relinking guide](docs/source-release.md).
