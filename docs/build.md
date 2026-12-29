# Rebuilding the reference configuration

To reconstruct the pinned signed OTA from a nightly and a trusted delta, follow [the ROM guide](rom.md). This chapter covers compiling Android from source.

Start with a working LineageOS 24.0 build tree for z3s, including its device, kernel and vendor dependencies. The recorded project revisions are a partial source lock. The embedded manifest was recovered from the signed target-files package. An independent clean build remains outstanding.

## Prepare a fresh tree

Use the commits in [revisions.txt](../revisions.txt). The additional projects are [OpenEUICC](https://github.com/estkme-group/openeuicc) in vendor/custom/openeuicc-source and [its AOSP dependencies](https://gitea.angry.im/PeterCxy/android_prebuilts_openeuicc-deps) in vendor/custom/openeuicc-deps. Initialize OpenEUICC submodules recursively after selecting the revision. Exclude the earlier APK import in vendor/custom/openeuicc to avoid a duplicate privileged permission module.

Run these commands from this patch repository. Use a separate working tree for a fresh installation. The existing builder only needs the verification command.

```bash
python3 tools/install.py /src --verify
```

For a fresh, otherwise complete z3s source tree, run the following command. Omit --fetch if both pinned external projects and their submodules are already present.

```bash
python3 tools/install.py /src --apply --fetch
```

Without flags, the script checks an existing checkout and reports pending changes without writing to that checkout. It reconstructs the expected contents in temporary repositories. It rejects mixed changes within a patch and checks the product configuration separately. The --fetch option creates missing source directories before the remaining checks. Installation is sequential and does not roll back earlier steps after an I/O failure. Rerun verification after an interruption. This check covers the selected files, revisions and product wiring only. Review unrelated changes separately.

## Build and sign

```bash
cd /src
source build/envsetup.sh
lunch lineage_z3s-cp2a-userdebug
m OpenEUICC Settings telephony-common FrameworkResOverlayDevice
export BUILD_NUMBER="$(date +%s)"
m target-files-package
```

Increment the build number for each release. An incremental module rebuild previously left old build properties in place. Check the packaged version and signing certificate. The tested APK was im.angry.openeuicc, version code 1797095331, version v1.7.2-31-ga7287a3-multislot.1, signed with the builder's platform key.

The reference builder used private wrappers /keys/sign.sh and /keys/ota.sh with the release name 20261228-euicc-switching. These wrappers and keys are external dependencies. Use your own release process and verify key continuity before updating an existing installation. The tested block OTA had pre-device z3s, post-build-incremental 1798464222 and post-timestamp 1798464223. ZIP integrity, whole-package signature, recovery AVB verification and release checksums passed. These checks cover the reference release only.

The build reported disabled nsjail sandboxing, an R8 API 37 warning and missing AppFunctions classes. Module compilation succeeded. The effect on unrelated features has not been evaluated.
