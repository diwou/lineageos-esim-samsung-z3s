# Experimental z3s hybrid build

See [German guide and test record](../../docs/hybrid-de.md).
Run from the project root with Python 3.11 or newer.

```sh
python3 tools/hybrid --help
python3 tools/hybrid /data/github/lineageos
python3 tools/hybrid /data/github/lineageos --full --fresh --jobs 8
```

The first build needs the original eSIM integration, matching Samsung HAL,
vendor files, Docker image and other prerequisites in the guide.
The check uses temporary copies. The build reuses an isolated output directory
when invoked with --resume PATH instead of --fresh. Neither command installs
anything on a phone. Private signing requires external local keys and wrappers.
The patch checksums in manifest.json and hashes.json cover inputs and outputs,
not complete Android source trees. Test on a spare phone.
