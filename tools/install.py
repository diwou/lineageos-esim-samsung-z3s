#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check or install the z3s patch set in an existing LineageOS tree."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
APP = "vendor/custom/openeuicc-source"
DEPS = "vendor/custom/openeuicc-deps"
DEVICE = "device/samsung/z3s"
PROJECTS = {"openeuicc": APP, "settings": "packages/apps/Settings",
            "telephony": "frameworks/opt/telephony", "z3s": DEVICE}
URLS = {APP: "https://github.com/estkme-group/openeuicc.git",
        DEPS: "https://gitea.angry.im/PeterCxy/android_prebuilts_openeuicc-deps.git"}
HOOK = "$(call inherit-product, vendor/custom/config/z3s.mk)"


def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args])


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def config_words(contents):
    return re.sub(r"#.*", "", contents).replace(chr(92)+"\n", " ").split()


def inspect(project, patch):
    # Reconstruct only the changed files, using their exact bytes at HEAD.
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        git(base, "init", "-q")
        rows = git(project, "apply", "--numstat", "-z", str(patch)).split(b"\0")
        names = [row.split(b"\t", 2)[2].decode() for row in rows if row]
        require(names and len(set(names)) == len(names), f"Invalid paths in {patch}")
        before = {}
        for name in names:
            require(re.fullmatch(r"[a-zA-Z0-9_./-]+", name) and
                    not Path(name).is_absolute() and ".." not in Path(name).parts,
                    f"Unsafe path {name}")
            path = project / name
            require(path.resolve() == path, f"Unexpected symlink at {path}")
            before[name] = None
            if git(project, "ls-tree", "HEAD", "--", name):
                before[name] = git(project, "show", "HEAD:"+name)
                (base/name).parent.mkdir(exist_ok=True, parents=True)
                (base/name).write_bytes(before[name])
        git(base, "apply", str(patch))
        current = {n: (project/n).read_bytes() if (project/n).exists() else None
                   for n in names}
        if current == {n: (base/n).read_bytes() for n in names}:
            return False
        require(current == before, f"{patch.name}: mixed or modified files. Check git status.")
        git(project, "apply", "--check", str(patch))
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="install after preflight")
    mode.add_argument("--verify", action="store_true", help="require installed state")
    parser.add_argument("--fetch", action="store_true", help="clone missing OpenEUICC projects with --apply")
    args = parser.parse_args()
    require(not args.fetch or args.apply, "--fetch requires --apply")
    tree = args.tree.resolve()
    pins = dict(line.split() for line in (ROOT/"revisions.txt").read_text().splitlines() if line.strip())
    checks = (ROOT/"patches/SHA256SUMS").read_text().splitlines()
    expected = {hashlib.sha256((ROOT/f"patches/{key}.patch").read_bytes()).hexdigest()
                + "  patches/"+key+".patch" for key in PROJECTS}
    require(len(checks) == len(expected) and set(checks) == expected, "Patch checksum mismatch")
    print("SHA-256 OK")
    require((tree/DEVICE/"lineage_z3s.mk").is_file(), "Missing z3s product tree")
    require(not (tree/"vendor/custom/openeuicc/Android.bp").exists(), "Legacy OpenEUICC import enabled")
    for rel, sha in pins.items():
        path = tree/rel
        if args.fetch and rel in URLS and not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            git(path.parent, "clone", "--no-checkout", URLS[rel], path.name)
            git(path, "checkout", "--detach", sha)
            if rel == APP:
                git(path, "submodule", "update", "--init", "--recursive")
        require(path.is_dir() and git(path,"rev-parse","HEAD").decode().strip() == sha,
                f"Missing project or revision mismatch: {rel} (expected {sha})")
    print(f"Verified {len(pins)} revisions")
    todo = []
    for key, rel in PROJECTS.items():
        patch = ROOT/f"patches/{key}.patch"
        pending = inspect(tree/rel, patch)
        print(key, "ready to apply" if pending else "installed")
        if pending:
            todo.append((tree/rel, patch))
    cfg = tree/"vendor/custom/config/z3s.mk"
    mk = tree/DEVICE/"lineage_z3s.mk"
    require(not cfg.is_symlink() and not mk.is_symlink(), "Unexpected product symlink")
    source = (ROOT/"config/z3s.mk").read_text()
    missing = not cfg.exists()
    require(missing or config_words(cfg.read_text()) == config_words(source),
            "Review existing product configuration")
    hooks = [line.strip() for line in mk.read_text().splitlines()
             if "vendor/custom/config/z3s.mk" in line.split("#")[0]]
    require(hooks in ([], [HOOK]), "Review existing product hook")
    print("config", "missing" if missing else "installed", "| hook", "missing" if not hooks else "installed")
    if not todo and not missing and hooks:
        print("Verified installed patch set and product wiring")
        return
    require(not args.verify, "Incomplete installation")
    if not args.apply:
        print("Preflight passed. No changes made.")
        return
    for project, patch in todo:
        git(project, "apply", str(patch))
    if missing:
        cfg.parent.mkdir(parents=True, exist_ok=True)
        with cfg.open("x") as out:
            out.write(source)
    if not hooks:
        with mk.open("a") as out:
            out.write("\n"+HOOK+"\n")
    subprocess.run([sys.executable, __file__, str(tree), "--verify"], check=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
