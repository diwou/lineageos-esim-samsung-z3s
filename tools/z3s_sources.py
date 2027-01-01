# SPDX-License-Identifier: Apache-2.0
"""Local evidence for source review. No signing keys, uploads or Maven downloads."""

import csv
import gzip
import hashlib
import os
import re
import shutil
import subprocess
import tarfile
import xml.etree.ElementTree as ET
from pathlib import Path

import source_release as legacy
from z3s import digest, need

ROOT = legacy.ROOT
KERNEL = "kernel/samsung/universal9830"
APP = "vendor/custom/openeuicc-source"


def git(root, *cmd):
    return subprocess.check_output(["git", "-C", root, *cmd])


def index(tf):
    result = {}
    for e in ET.fromstring(tf.read("PRODUCT/etc/build-manifest.xml")).iter("project"):
        name = e.get("path") or e.get("name", "")
        rev = e.get("revision", "")
        if re.fullmatch("[a-zA-Z0-9_./+-]+", name) and re.fullmatch(
            "[a-f0-9]{40,64}", rev
        ):
            need(name not in result, "Doppeltes Projekt " + name)
            result[name] = rev
    need(KERNEL in result, "Kernelrevision fehlt")
    return result


def cache_maven(path, dst):
    rows = csv.DictReader(
        (ROOT / "docs/maven.tsv").read_text().splitlines(), delimiter="\t"
    )
    wanted = {r["path"]: r["sha256"] for r in rows if r["kind"] != "binary"}
    with tarfile.open(path, "r|gz") as old:
        for entry in old:
            rel = entry.name.partition("/maven/")[2]
            if rel not in wanted:
                continue
            need(
                entry.isfile()
                and entry.size <= 64 << 20
                and ".." not in Path(rel).parts
                and not Path(rel).is_absolute(),
                "Maven-Pfad",
            )
            data = old.extractfile(entry).read()
            need(
                hashlib.sha256(data).hexdigest() == wanted.pop(rel),
                "Maven-Prüfsumme " + rel,
            )
            dest = dst / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
    need(not wanted, "Maven-Quellen fehlen")


def verified_copy(path, dest, expected):
    need(
        path.is_file() and not path.is_symlink() and digest(path) == expected,
        "Quellarchiv fehlt oder weicht ab",
    )
    shutil.copyfile(path, dest)
    need(digest(dest) == expected, "Kopie fehlerhaft")


def archive(out, name, write):
    dest = out / (name + ".tar.gz")
    tmp = out / (name + ".partial")
    try:
        with (
            tmp.open("xb") as f,
            gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as g,
            tarfile.open(fileobj=g, mode="w|") as t,
        ):
            write(t)
        with gzip.open(tmp) as g:
            while g.read(1 << 20):
                pass
        tmp.rename(dest)
    finally:
        tmp.unlink(missing_ok=True)


def tracked(t, root, prefix, revision, submodules=()):
    need(
        Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve()
        == root.resolve(),
        "Git-Wurzel abweichend",
    )
    need(
        git(root, "rev-parse", "HEAD").decode().strip() == revision,
        "HEAD abweichend " + prefix,
    )
    entries = git(root, "ls-files", "--stage", "-z").split(b"\0")[:-1]
    need(entries, "Keine Git-Dateien")
    for item in entries:
        meta, raw = item.split(b"\t", 1)
        mode, oid, stage = meta.split()
        name = os.fsdecode(raw)
        need(
            stage == b"0"
            and not Path(name).is_absolute()
            and ".." not in Path(name).parts,
            "Index prüfen",
        )
        if mode == b"160000":
            need(name in submodules, "Ungeprüftes Untermodul " + name)
            continue
        path = root / name
        need(
            path.parent.resolve().is_relative_to(root.resolve())
            and path.suffix.lower()
            not in {".pk8", ".p12", ".jks", ".keystore", ".key"},
            "Pfad prüfen " + name,
        )
        if path.is_symlink():
            need(
                not os.path.isabs(os.readlink(path))
                and path.resolve().is_relative_to(root.resolve()),
                "Externer Link " + name,
            )
        else:
            need(path.is_file(), "Fehlende Datei " + name)
            if path.suffix in (".pem", ".der"):
                legacy.checked(path)
        info = t.gettarinfo(str(path), prefix + "/" + name)
        need(
            info and (info.isfile() or info.issym() or info.islnk()),
            "Sonderdatei " + name,
        )
        info.uid = info.gid = info.mtime = 0
        info.uname = info.gname = ""
        if info.isfile():
            with path.open("rb") as f:
                t.addfile(info, f)
        else:
            t.addfile(info)


def collect(args, tf, out, tmp, z, log):
    out.mkdir()
    issues = []
    rev = index(tf)
    pins = dict(
        line.split()
        for line in (ROOT / "revisions.txt").read_text().splitlines()
        if line.strip()
    )
    build = z.BUILD_ID
    manifest = "".join(f"{k}\t{v}\n" for k, v in sorted(rev.items())).encode()
    (out / "projects.tsv").write_bytes(manifest)
    log("Manifest", len(rev), "Projekte, Kernel", rev[KERNEL])
    for key, val in pins.items():
        if not key.startswith("vendor/custom/") and rev.get(key) != val:
            issues.append("Patchbasis prüfen " + key)
    for key in ("hardware/samsung", APP):
        log(key, rev.get(key, "im Manifest nicht festgelegt"))

    def attempt(label, fn):
        try:
            fn()
        except (
            ValueError,
            OSError,
            KeyError,
            subprocess.CalledProcessError,
            tarfile.TarError,
        ) as e:
            issues.append(label + " offen: " + str(e))

    def kernel(t):
        obj = args.kernel_obj
        need(
            obj and digest(obj / "arch/arm64/boot/Image") == z.KERNEL,
            "Kernel-Objekt passt nicht zum OTA",
        )
        for src, dst in [
            (".config", "kernel.config"),
            ("include/config/kernel.release", "kernel.release"),
        ]:
            data = legacy.checked(obj / src)
            need(data, "Leere Kernel-Eingabe")
            legacy.put(t, "build/" + dst, data)
        name = "kernel-z3s-1798464222.tar.gz"
        if (
            build == z.HYBRID
            and rev[KERNEL] == legacy.KERNEL
            and (args.archives / name).is_file()
        ):
            path = args.archives / name
            need(digest(path) == legacy.ORIGINALS[name], "Altes Kernelarchiv verändert")
            with tarfile.open(path) as old:
                for a, b in [
                    (".config", "kernel.config"),
                    ("include/config/kernel.release", "kernel.release"),
                ]:
                    need(
                        old.extractfile("kernel-z3s-1798464222/build/" + b).read()
                        == (obj / a).read_bytes(),
                        "Kernelkonfiguration abweichend",
                    )
            verified_copy(path, out / name, legacy.ORIGINALS[name])
            log(
                "Kernel-Referenzarchiv übernommen, Image, Revision und Konfiguration geprüft"
            )
        else:
            archive(
                out,
                "kernel-z3s-" + build,
                lambda tar: tracked(
                    tar,
                    args.tree / KERNEL,
                    "kernel-z3s-" + build + "/source",
                    rev[KERNEL],
                ),
            )

    def app():
        name = "openeuicc-z3s-1798464222.tar.gz"
        if (
            build == z.HYBRID
            and (args.archives / name).is_file()
            and args.previous.is_file()
        ):
            import zipfile

            with zipfile.ZipFile(args.previous) as old:
                for part in (
                    "SYSTEM_EXT/priv-app/OpenEUICC/OpenEUICC.apk",
                    "SYSTEM_EXT/lib64/liblpac-jni.so",
                ):
                    need(old.read(part) == tf.read(part), "OpenEUICC abweichend")
            with tarfile.open(args.archives / name) as old:
                need(
                    old.extractfile("openeuicc-z3s-1798464222/openeuicc.patch").read()
                    == legacy.checked(ROOT / "patches/openeuicc.patch"),
                    "OpenEUICC-Patch abweichend",
                )
            verified_copy(args.archives / name, out / name, legacy.ORIGINALS[name])
            log(
                "OpenEUICC-Referenzarchiv übernommen, APK und JNI wie im lokalen Dezemberarchiv"
            )
        else:

            def write(t):
                modules = {
                    key[len(APP) + 1 :]: v
                    for key, v in pins.items()
                    if key.startswith(APP + "/")
                }
                prefix = "openeuicc-z3s-" + build + "/source"
                tracked(t, args.tree / APP, prefix, rev.get(APP, pins[APP]), modules)
                for rel, v in modules.items():
                    tracked(t, args.tree / APP / rel, prefix + "/" + rel, v)

            archive(out, "openeuicc-z3s-" + build, write)

    def support(t):
        legacy.put(t, "projects.tsv", manifest)
        for rel in (
            git(
                ROOT,
                "ls-files",
                "-z",
                "tools",
                "patches",
                "docs",
                "config",
                "LICENSES",
                "LICENSE",
                "NOTICE",
                "README.md",
                "THIRD_PARTY_LICENSES.md",
                "revisions.txt",
            )
            .decode()
            .split("\0")
        ):
            if not rel:
                continue
            path = ROOT / rel
            if path.suffix in (".pk8", ".pem", ".key", ".jks", ".zip", ".img", ".z3s"):
                raise ValueError(rel)
            data = legacy.checked(path)
            legacy.put(t, "project/" + rel, data, bool(path.stat().st_mode & 0o111))
        for part in z.PARTS:
            legacy.put(
                t,
                "notices/" + part + ".xml.gz",
                tf.read(part.upper() + "/etc/NOTICE.xml.gz"),
            )
        attempt("Kernel", lambda: kernel(t))
        attempt("Integration", lambda: legacy.integration(args.tree, t, issues))

        def maven():
            if not args.maven:
                args.maven = tmp / "maven"
                cache_maven(args.support, args.maven)
            legacy.maven(args, t, issues)

        attempt("Maven", maven)

    attempt("OpenEUICC", app)
    legacy.BUILD = build
    attempt(
        "Begleitarchiv", lambda: archive(out, "z3s-source-support-" + build, support)
    )
    for item in issues:
        log(item)
    return issues
