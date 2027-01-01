# SPDX-License-Identifier: Apache-2.0
"""One private, offline review run per signed z3s pair."""

import csv
import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

import z3s as z
import z3s_review as review
import z3s_sources as sources

JAN_TF = "712f47cb17105b60e736e7a4e2f2ee039ee5e8ef5bfd7a3f2164dc84da2e6793"
JAN_PROFILE = "5953b2cc2b1c2f4438c117a27e7836a361a3e23e3d5edaf92c549e905986926c"
JAN_PATCH = "2ab47ea9747b9f6f19a65cd60fc0ce938283da8ce38c6960dbac493bc9db98f6"


def options(p):
    p.add_argument("--base", type=Path, default=z.BASE)
    p.add_argument("--target", type=Path)
    p.add_argument("--tree", type=Path, default=Path("/data/github/lineageos"))
    p.add_argument("--kernel-obj", type=Path)
    p.add_argument("--out", type=Path, default=Path.home())
    p.add_argument("--archives", type=Path, default=Path.home())
    p.add_argument(
        "--previous",
        type=Path,
        default=z.TARGET.with_name("lineage_z3s-signed-target_files.zip"),
    )
    p.add_argument(
        "--support",
        type=Path,
        default=Path.home() / "z3s-source-support-1798464222.tar.gz",
    )
    p.add_argument("--maven", type=Path)
    p.add_argument(
        "--existing", type=Path, help="Directory containing a previously verified pair"
    )
    for s in ("base", "target", "tf", "profile"):
        p.add_argument("--" + s + "-sha256")


def reuse(args):
    folder = args.existing
    jan = z.TARGET_HASH == z.HYBRID_HASH
    expected = args.profile_sha256 or (JAN_PROFILE if jan else None)
    z.need(expected, "--profile-sha256 fehlt")
    profile = z.read_profile(folder / "pair.json", expected)
    path = folder / ("z3s-" + z.BUILD_ID + ".z3s")
    z.need(
        profile == dict(args.profile_data, patch=z.digest(path)),
        "Delta, Profil oder Paar abweichend",
    )
    if expected == JAN_PROFILE:
        z.need(profile["patch"] == JAN_PATCH, "Januar-Delta abweichend")
    return path


def finish(out, patch, profile, issues):
    state = "Quellprüfung offen" if issues else "Quellpakete zusammengestellt"
    text = f"""# Privater Prüfstand für SM-G988B (z3s) · {z.BUILD_ID}

{state}. Das rekonstruierte OTA stimmt bytegenau mit dem vorgegebenen Ziel überein.

| Datei | SHA-256 |
| --- | --- |
| Basis | `{z.BASE_HASH}` |
| {z.DST} | `{z.TARGET_HASH}` |
| {patch.name} | `{z.digest(patch)}` |
| pair.json | `{z.digest(profile)}` |

## Prüfung

Die Datei `kurzbericht.txt` fasst den Lauf zusammen. `details.txt` enthält die physische
Zuordnung einschließlich nicht zugeordneter Bereiche. `pruefliste.tsv` nennt direkte
NOTICE-Treffer und Pfade aus den Extraktionslisten. `product-apk.tsv` ordnet die
Literalbytes ausgewählter APKs nach ZIP-Bereich zu. Mehrfachbelegung ist möglich.

## Vor einer Weitergabe offen

- Herkunft eingebetteter Komponenten, übrige ZIP-Daten und Weitergaberechte prüfen.
- Lokale Arbeitsstände, Integrationsdateien und Patches gegen den tatsächlichen Bau prüfen.
- Vollständigkeit, sauberen Neubau und Austausch der verlinkten Bibliotheken prüfen.
- Private Daten und generierte Dateien vor jeder Weitergabe sichten.

Die Zuordnung ersetzt keine Lizenzfreigabe. Die Dateien in `sources/` sind Prüfkandidaten.
Archivnamen mit älterer Buildnummer bezeichnen unverändert übernommene Referenzen.
Die Kernel-Konfiguration liegt im Begleitarchiv. Das Delta ist kein Installationspaket.
"""
    (out / "README.md").write_text(text)
    files = sorted(p for p in out.rglob("*") if p.is_file())
    (out / "SHA256SUMS").write_text(
        "".join(f"{z.digest(p)}  {p.relative_to(out)}\n" for p in files)
    )


def run(args):
    parent = args.out.resolve()
    z.need(
        parent.is_dir() and shutil.disk_usage(parent).free >= 12 << 30,
        "12 GiB freier Platz im Zielordner erforderlich",
    )
    z.need(
        not parent.is_relative_to(sources.ROOT),
        "Privates Ergebnis außerhalb des Repos ablegen",
    )
    args.operation = "pair"
    args.no_avb = False
    args.vendor = z.VENDOR = args.tree / "vendor/samsung"
    z.configure(args)
    tfpath = args.target.with_name("lineage_z3s-signed-target_files.zip")
    tfhash = JAN_TF if z.TARGET_HASH == z.HYBRID_HASH else args.tf_sha256
    z.need(
        tfhash
        and (not args.tf_sha256 or tfhash == args.tf_sha256)
        and z.digest(tfpath) == z.check_hash(tfhash),
        "target_files SHA-256 fehlt oder abweichend",
    )
    br = z.resolve()
    z.app_check(args, z.say)
    with tempfile.TemporaryDirectory(dir=parent, prefix=".z3s-release-") as td:
        tmp = Path(td)
        args.out = tmp
        args.staging = tmp / "baseline"
        if args.existing:
            source = reuse(args)
            z.say("Geprüftes Paar übernommen")
        else:
            z.need(not args.profile_sha256, "--profile-sha256 benötigt --existing")
            z.build(args, br)
            source = args.staging / ("z3s-" + z.BUILD_ID + ".z3s")
        out = tmp / "review"
        out.mkdir()
        patch = out / source.name
        profile = out / "pair.json"
        with (
            (out / "kurzbericht.txt").open("x") as summary,
            (out / "details.txt").open("x") as details,
            zipfile.ZipFile(args.base) as old,
            zipfile.ZipFile(args.target) as ota,
            zipfile.ZipFile(tfpath) as tf,
        ):

            def log(*a):
                print(*a, file=summary, flush=True)
                z.say(*a)

            def detail(*a):
                print(*a, file=details)

            log("Build", z.BUILD_ID, "target_files", tfhash)
            device = args.tree / "device/samsung"
            review.compare_recovery(old, ota, tf, out, log)
            with tempfile.TemporaryDirectory(dir=tmp) as d:
                review.animation(old, tf, Path(d), source, patch, log, br, device, out)
            hashes = z.inventory()
            z.boot_check(ota, tf, hashes, detail)
            with (
                tempfile.TemporaryDirectory(dir=tmp) as d,
                (out / "anteile.tsv").open("x", newline="") as stream,
            ):
                ctx = (
                    ota,
                    tf,
                    hashes,
                    z.tool("dump.erofs"),
                    detail,
                    csv.writer(stream, delimiter="\t"),
                    None,
                )
                rebuilt = z.replay(br, args.base, patch, Path(d), args.target, ctx)
                z.need(z.digest(rebuilt) == z.TARGET_HASH, "OTA abweichend")
            log("OTA bytegleich", z.TARGET_HASH)
            review.summarize(out, tf, log, device)
            profile.write_text(
                json.dumps(
                    dict(args.profile_data, patch=z.digest(patch)),
                    indent=2,
                    sort_keys=True,
                )
                + "\n"
            )
            log("Delta", z.digest(patch), "pair.json", z.digest(profile))
            issues = sources.collect(args, tf, out / "sources", tmp, z, log)
            log(
                "Keine Lizenzfreigabe. Eingebettete Bestandteile und Quellabdeckung separat prüfen."
            )
        z.need(
            z.digest(args.base) == z.BASE_HASH
            and z.digest(args.target) == z.TARGET_HASH
            and z.digest(tfpath) == tfhash,
            "Eingaben verändert",
        )
        finish(out, patch, profile, issues)
        dest = parent / ("z3s-review-" + z.BUILD_ID + "-" + os.urandom(6).hex())
        out.rename(dest)
        z.say("Privater Prüfstand:", dest)
        if issues:
            raise SystemExit(
                "Quellprüfung offen. Details in kurzbericht.txt. Keine Veröffentlichung."
            )
