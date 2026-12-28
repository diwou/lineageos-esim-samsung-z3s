# Third-party components in the z3s eSIM build

Review record for the unofficial SM-G988B build `1798464222` dated 2026-12-28. This inventory covers the components investigated so far. It is not a licence for the ROM or a substitute for upstream notices, licence texts or corresponding source.

## Sources and local changes

| Component | Source revision | Evidence and licensing |
| --- | --- | --- |
| [Linux kernel](https://github.com/LineageOS/android_kernel_samsung_universal9830) | `1a781d0331ae4bf4dea6d99be05af1df8c333310` | GPL-2.0-only with Linux-syscall-note as described in COPYING. Preserve individual file notices. The embedded manifest matched the checkout. All 72,281 tracked file contents matched that revision. |
| [OpenEUICC](https://github.com/estkme-group/openeuicc) | `a7287a3fb1402e55d07eb16ac23879f7c96f4a5e` | GPL-3.0-only. The manifest, privileged permission list and OpenEuiccService.kt were modified for this build. See `patches/openeuicc.patch`. |
| OpenEUICC AOSP dependencies | `540216793010cabc49782bd01844cd8dd28a4c7c` | Prebuilt dependency inventory and source availability require separate verification. |
| [lpac](https://github.com/estkme-group/lpac) | `50cdf15ab40942b00f8819a1c2ca19997f1a6d34` | See the path-specific terms below. No local content changes. |
| [cJSON](https://github.com/DaveGamble/cJSON) | `6d9f2443ab071f86e5d9b43025a40929ec41c46c` | MIT. Retain the copyright and permission notice in LICENSE. No local content changes. |
| Android Settings, telephony and Samsung device trees | [Pinned revisions](revisions.txt) | See `settings.patch`, `telephony.patch` and `z3s.patch` under `patches/`. Preserve upstream notices and check the headers of each affected file. |

## Native libraries and lpac

The pinned lpac `REUSE.toml` assigns the following terms. Check file-level notices for exceptions.

| Paths | Licence | Object paths found in the local build tree |
| --- | --- | --- |
| `euicc/` | LGPL-2.1-only OR LicenseRef-ESTKME-Commercial | 15 |
| `cjson-ext/` | MIT | 1 |
| `src/`, `driver/`, `utils/`, `tests/` | AGPL-3.0-only | 0 across these four directories |

The Android build rules define two static modules, `liblpac-cjson` and `liblpac-euicc`, and the shared module `liblpac-jni`. The inspected OpenEUICC APK in the signed target-files archive contained no entries ending in `.so`. Check the installed system libraries and final link inputs to establish where the JNI implementation ships and which objects it includes. The object counts alone cannot rule out AGPL code in the binary.

The OpenEUICC source archive includes the full lpac and cJSON submodules, including lpac files outside the observed build paths. It contains lpac's licence texts and the cJSON LICENSE. Inclusion of a commercial licence text does not establish a commercial licence grant.

## Android notices

The following counts come from the reference target-files archive. For XML parsing only, the reviewer replaced form feeds with newlines in memory. The original compressed files were preserved.

| Partition | Form feeds | Distinct file paths | Text IDs | Referenced IDs with missing or empty text |
| --- | ---: | ---: | ---: | ---: |
| SYSTEM | 65 | 2,908 | 333 | 0 |
| VENDOR | 14 | 1,077 | 74 | 0 |
| SYSTEM_EXT | 0 | 182 | 43 | 0 |
| PRODUCT | 0 | 380 | 39 | 0 |

All references in the parsed notices resolved to nonempty text. This checks internal consistency only. The text associated with OpenEUICC.apk matched the GPL and LGPL titles. Searches for “Dave Gamble” and “lpac” in that text returned no matches. Check the notices for separately installed libraries and ensure the distributed materials include applicable copyright and permission notices.

## Vendor provenance

The Samsung vendor trees were generated from `lineage-24.0-20261227-nightly-z3s-signed.zip` (SHA-256 `a407b0fa06d2c59b1a49e9bbfdeae85341d2ab91c3d588ccaf05a493170a372e`). Of 1,302 files under VENDOR, 274 matched the extraction tree by direct path. All 274 matched byte for byte. The check did not establish the origin of the remaining files or redistribution rights for proprietary components.

## Source archive checksums

These hashes identify the private review copies. Regenerate checksums if the packages change.

```text
8453067434458a9ca3dc06b1fde00e7905b077dea42197c7161fe1941aa8758f  kernel-z3s-1798464222.tar.gz
971f2746f3d1c9515722bb87854a9f5f7ad58dec56729edc4887a4ea18b1f67c  openeuicc-z3s-1798464222.tar.gz
```

## Remaining distribution checks

- Check the kernel configuration captured after the build and include the applicable external build and installation scripts.
- Verify OpenEUICC dependencies, source availability, build instructions and materials needed to relink the native code.
- Confirm redistribution rights for proprietary components and provide the applicable licence texts, notices and corresponding source alongside downloads.

## OpenEUICC prebuilt dependencies

The pinned Android.bp imports six artifacts. The [checksum index](docs/maven.tsv)
lists their Maven Central paths, the corresponding source JARs and POMs.
The POMs or their parent POMs declare Apache-2.0. Compare all six local
binaries against the recorded hashes when preparing the distribution.

| Artifact | Version |
| --- | --- |
| com.google.errorprone:error_prone_annotations | 2.15.0 |
| com.google.guava:listenablefuture | 1.0 |
| com.google.zxing:core | 3.4.1 |
| com.journeyapps:zxing-android-embedded | 4.3.0 |
| com.squareup.okio:okio-jvm | 3.9.1 |
| org.jspecify:jspecify | 1.0.0 |

See [source distribution and relinking](docs/source-release.md) and
[licensing by file](LICENSE). The reference texts in LICENSES/ supplement
the component notices in the original source archives.
