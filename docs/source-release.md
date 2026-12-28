# Source distribution for z3s build 1798464222

Run `python3 tools/source_release.py --help` for input paths. Python 3.11 or later is required. With no offline cache, the tool downloads pinned source JARs and POMs from Maven Central. It never uploads files. Exit 2 means the output needs additional investigation.

The review set consists of the two source archives listed in
[the component inventory](../THIRD_PARTY_LICENSES.md), a companion archive
and SHA256SUMS. Check the three archives together using `sha256sum -c SHA256SUMS`.
The original kernel and OpenEUICC archives keep their recorded review hashes.
The companion includes a revision index, the patch set, the device configuration,
build integration files, the six Maven source JARs, POMs and licence texts.

## Prepare a separate build tree

Start with the LineageOS 24.0 z3s tree described in [build.md](build.md).
Compare the checkout to the companion's projects.tsv. It lists paths and
revisions from the firmware manifest. It omits remote URLs and local changes.
The patch set's revisions.txt pins additional projects and submodules.
Use a fresh build directory. Keep the original builder untouched.

From the companion's project/ directory, run the following against that tree.

```bash
python3 tools/install.py /src --apply --fetch
python3 tools/install.py /src --verify
```

The installer pins OpenEUICC and its prebuilt dependencies. Compare the
prebuilt hashes with maven.tsv. The matching Maven sources are ZIP-format
JARs under maven/. The integration/ files preserve paths relative to /src.
They are review copies from the configured build tree. Compare them before
using them. Do not copy all files over a different LineageOS revision.

## Kernel

The kernel archive contains source/ and build/kernel.config plus build/kernel.release.
Use the pinned kernel at kernel/samsung/universal9830. Compare the unpacked
source with that checkout. Device fragments, kernel rules and platform
scripts are in the companion under integration/. From /src in Bash:

```bash
source build/envsetup.sh
lunch lineage_z3s-cp2a-userdebug
export OUT_DIR=out SOONG_NINJA=ninja
m bootimage
```

Compare out/target/product/z3s/obj/KERNEL_OBJ/.config and
include/config/kernel.release under the same KERNEL_OBJ directory to the
post-build capture. Investigate differences before claiming equivalence.
The capture alone does not establish a byte-identical rebuild.

## Modify and relink OpenEUICC

The OpenEUICC archive's source/ already contains the three local changes
and both submodules. Compare it with the installed checkout. Do not apply
the included patch twice. After verification, edit the desired C source in
vendor/custom/openeuicc-source/libs/lpac-jni/src/main/jni/lpac/euicc/.
Use a disposable build tree and run from /src with the environment above:

```bash
m liblpac-jni OpenEUICC
m Settings telephony-common FrameworkResOverlayDevice
m target-files-package
```

Soong builds the static libraries from the C sources and links the JNI
shared library according to Android.bp. Inspect the final link inputs and
the SYSTEM_EXT library in the resulting target-files archive. A successful
APK build alone does not verify the JNI relink. Use your own development
signing configuration. The reference builder's private keys are excluded.

## Before distribution

Check the private review report for missing or changed inputs. Verify a
clean build and a modified-library relink, and review external build and
installation scripts, dependency notices and any other covered software.
Compare the original distributor's signing and packaging steps with the
public build instructions. Supply any additional required scripts without
secrets. Review vendor permissions separately.

Offer matching source alongside the binary downloads, retain the checksums
and identify the exact build. Test the links without an account. Publishing
a Git tag or an inventory alone does not provide the source files.
