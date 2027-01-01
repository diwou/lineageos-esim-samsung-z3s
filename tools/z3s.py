#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Local SM-G988B OTA builder and verifier for pinned OTA pairs. Never writes to a phone."""

import csv, json
import argparse, hashlib, mmap, os, shutil, struct, sys, tempfile, zipfile
from pathlib import Path
import subprocess, zlib
from contextlib import contextmanager

SRC = "lineage-24.0-20261227-nightly-z3s-signed.zip"
DST = "lineage-24.0-20261228-UNOFFICIAL-z3s-signed.zip"
BASE = Path("/software/lineageos/original") / SRC
TARGET = Path("/software/lineageos/releases/20261228-euicc-switching") / DST
BASE_HASH = "a407b0fa06d2c59b1a49e9bbfdeae85341d2ab91c3d588ccaf05a493170a372e"
TARGET_HASH = "688b9f1dbf7d08b657d61ed948b56756f6e9bcdfd5e190af4caabb4c2c094334"
PARTS = ("vendor", "system_ext", "system", "product")
TOOL = Path("/projects/lineageos/out/host/linux-x86/bin/brotli")
BLOCK = 4096
FRAME = 256 * BLOCK
MAX = 4 * 1024**3
HEAD = struct.Struct("<8s32s32sQ")
SEG = struct.Struct("<BQQ")
PAIR = struct.Struct("<II")
MAGIC = b"Z3SBR006"


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(FRAME), b""):
            h.update(b)
    return h.hexdigest()


def say(*s):
    print(*s, flush=True)


def mib(n):
    return f"{n/1048576:.2f} MiB"


def read(f, n):
    b = f.read(n)
    need(len(b) == n, "Unerwartetes Dateiende")
    return b


BROTLI_ARCHIVE = Path(__file__).resolve().parent / "third_party/brotli/brotli-1.1.0.tar.gz"
BROTLI_SHA256 = "e720a6ca29428b803f4ad165371771f5398faba397edf6778837a18599ea13ff"


def compile_encoder(tmp):
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    need(cc, "C-Compiler fehlt (Manjaro: gcc)")
    import io, tarfile
    data = BROTLI_ARCHIVE.read_bytes()
    need(hashlib.sha256(data).hexdigest() == BROTLI_SHA256, "Brotli-Quellarchiv beschädigt")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
        for member in t:
            if not member.isfile() or not member.name.startswith("brotli-1.1.0/c/"):
                continue
            path = Path(member.name)
            need(".." not in path.parts, "Ungültiger Archivpfad")
            dst = tmp / path
            dst.parent.mkdir(exist_ok=True, parents=True)
            with t.extractfile(member) as f, dst.open("xb") as out:
                shutil.copyfileobj(f, out)
    src = tmp/"brotli-1.1.0"/"c"
    exe = tmp/"brotli"
    files = [str(p) for d in ("common","dec","enc") for p in sorted((src/d).glob("*.c"))]
    say("Baue Brotli 1.1.0 aus geprüftem Quellarchiv mit",cc,"…")
    sp.run([cc,"-O2","-I"+str(src/"include"),*files,str(src/"tools/brotli.c"),"-lm","-o",str(exe)],check=True)
    v = sp.check_output([str(exe),"--version"],text=True).strip()
    need(v=="brotli 1.1.0","Falscher Encoder")
    say("Encoder:",v,"| zlib:",zlib.ZLIB_RUNTIME_VERSION)
    return str(exe)


def resolve():
    paths = [os.environ.get("Z3S_BROTLI"), str(TOOL), shutil.which("brotli")]
    for path in filter(None, paths):
        try:
            v = subprocess.run([path, "--version"], capture_output=True, timeout=10)
            if not v.returncode:
                say("Brotli:", path, (v.stdout + v.stderr).decode(errors="replace").strip())
                return path
        except (OSError, subprocess.TimeoutExpired):
            pass
    raise ValueError("Brotli fehlt. Z3S_BROTLI auf den Pfad zur ausführbaren Build-Version setzen.")


def codec(tool, inp, out, decode):
    if isinstance(tool, tuple):
        decoder, encoder = tool
        tool = decoder if decode else encoder
    subprocess.run(
        [tool, "--decompress" if decode else "--quality=6", "--output=" + str(out), str(inp)],
        check=True,
    )


def unpack(tool, z, part, folder, stem):
    blob = folder / (stem + ".br")
    dst = folder / (stem + ".dat")
    with z.open(part + ".new.dat.br") as inp, blob.open("xb") as f:
        shutil.copyfileobj(inp, f, FRAME)
    codec(tool, blob, dst, True)
    blob.unlink()
    need(0 < dst.stat().st_size <= MAX, "Unerwartete Größe: " + part)
    return dst


def layout(target):
    entries = []
    with zipfile.ZipFile(target) as z, target.open("rb") as f:
        for part in PARTS:
            info = z.getinfo(part + ".new.dat.br")
            need(
                info.compress_type == zipfile.ZIP_STORED,
                "Zusätzliche ZIP-Kompression bei " + part + " – Layout prüfen",
            )
            f.seek(info.header_offset)
            head = read(f, 30)
            need(head[:4] == b"PK\x03\x04", "ZIP-Kopf ungültig")
            n, x = struct.unpack_from("<HH", head, 26)
            entries.append((f.tell() + n + x, info.compress_size, part))
    return sorted(entries)


def append_frame(f, data):
    packed = zlib.compress(data, 3)
    f.write(PAIR.pack(len(data), len(packed)))
    f.write(packed)


def frame(f, limit):
    n, c = PAIR.unpack(read(f, PAIR.size))
    need(0 < n <= limit and 0 < c <= 2 * FRAME, "Framegröße ungültig")
    d = zlib.decompressobj()
    raw = d.decompress(read(f, c), n + 1)
    need(d.eof and len(raw) == n and not d.unused_data, "Defekter Frame")
    return raw


REC = struct.Struct("<QQBB32s")


def pack_image(image, level, mem, match=None):
    if not level:
        return image
    c = zlib.compressobj(level, zlib.DEFLATED, -15, mem)
    prefix = c.compress(image[:FRAME])
    if match is not None and not match.startswith(prefix):
        return None
    return prefix + c.compress(image[FRAME:]) + c.flush()


def boot_plan(z, raw, log):
    info = z.getinfo("boot.img")
    raw.seek(info.header_offset)
    head = read(raw, 30)
    need(head[:4] == b"PK\x03\x04", "Boot-ZIP-Kopf ungültig")
    start = raw.tell() + sum(struct.unpack_from("<HH", head, 26))
    raw.seek(start)
    original = read(raw, info.compress_size)
    image = z.read(info)
    log("Boot-ZIP-Methode", info.compress_type, "| zlib", zlib.ZLIB_RUNTIME_VERSION)
    need(info.compress_type in (0, 8), "Unbekannte Boot-Kompression")
    choices = (
        [(0, 0)]
        if not info.compress_type
        else [
            (level, mem)
            for mem in (8, 9, 7, 6, 5, 4, 3, 2, 1)
            for level in (6, 9, 1, 7, 8, 5, 4, 3, 2)
        ]
    )
    for level, mem in choices:
        if pack_image(image, level, mem, original) == original:
            log(
                "Boot-ZIP exakt reproduzierbar | Level",
                level,
                "| memLevel",
                mem,
                "| ausgelassen",
                mib(len(original)),
            )
            return start, len(original), level, mem, hashlib.sha256(image).digest()
    raise ValueError(
        "Boot-DEFLATE weicht ab. Kein V6-Patch. Bitte zlib-Version und ZIP-Methode melden."
    )


def finish_recovery(out, folder, rec):
    start, size, level, mem, sha = rec
    img = folder / "vendor.img"
    with zipfile.ZipFile(out) as z:
        materialize(z, folder / "vendor.dat", img)
    image = sp.run(
        [tool("dump.erofs"), "--cat", "--path=/etc/recovery.img", str(img)],
        check=True,
        stdout=sp.PIPE,
    ).stdout
    need(hashlib.sha256(image).digest() == sha, "Vendor-Recovery weicht vom OTA-Eintrag ab")
    payload = pack_image(image, level, mem)
    need(len(payload) == size, "Recovery-Kompressionslänge abweichend")
    with out.open("r+b") as dst:
        dst.seek(start)
        dst.write(payload)
    say("Recovery aus rekonstruiertem Vendor-Image übernommen:", mib(size))

    return image


KERNEL = "d978cb226719bc5027e86a101d5981367ad1163fc500bf2fb993c61d380a08b5"
LENS = struct.Struct("<II")


def kernel(image, verify=True):
    need(len(image) >= 48 and image[:8] == b"ANDROID!", "Bootkopf fehlt")
    n = struct.unpack_from("<I", image, 8)[0]
    v = struct.unpack_from("<I", image, 40)[0]
    page = 4096 if v in (3, 4) else struct.unpack_from("<I", image, 36)[0]
    need(
        page in (2048, 4096, 8192, 16384, 32768, 65536) and 0 < n <= len(image) - page,
        "Kernelbereich ungültig",
    )
    k = image[page : page + n]
    if verify:
        need(hashlib.sha256(k).hexdigest() == KERNEL, "Abweichender Kernel")
    return image[:page], k, image[page + n :]


def writeboot(f, z, raw, log):
    boot = boot_plan(z, raw, log)
    prefix, k, tail = kernel(z.read("boot.img"))
    need(k == kernel(z.read("recovery.img"))[1], "Kernel nicht identisch")
    mark = f.tell()
    f.write(REC.pack(*boot))
    f.write(LENS.pack(len(prefix), len(tail)))
    for data in (prefix, tail):
        for i in range(0, len(data), FRAME):
            append_frame(f, data[i : i + FRAME])
    log("Gemeinsamer Kernel:", len(k), "Bytes | Boot-Zusatzdaten im Patch:", mib(f.tell() - mark))
    return boot


def readboot(f):
    import io

    boot = REC.unpack(read(f, REC.size))
    pieces = []
    for size in LENS.unpack(read(f, LENS.size)):
        need(size <= 128 * 1024**2, "Boot-Daten zu groß")
        buf = io.BytesIO()
        readframes(f, buf, size)
        pieces.append(buf.getvalue())
    return boot, pieces


def finish_boot(out, boot, pieces, recovery):
    start, size, level, mem, sha = boot
    image = pieces[0] + kernel(recovery)[1] + pieces[1]
    need(hashlib.sha256(image).digest() == sha, "Rekonstruiertes boot.img weicht ab")
    payload = pack_image(image, level, mem)
    need(len(payload) == size, "Abweichende Boot-Kompression")
    with out.open("r+b") as dst:
        dst.seek(start)
        dst.write(payload)
    say("boot.img aus Recovery-Kernel und Boot-Zusatzdaten rekonstruiert.")


def spans(pos, n, holes):
    end = pos + n
    for start, size, *_ in sorted(holes):
        if start + size <= pos or start >= end:
            continue
        need(pos <= start and start + size <= end, "Überlappende ZIP-Bereiche")
        yield pos, start - pos, size
        pos = start + size
    yield pos, end - pos, 0


def writeraw(f, target, pos, n, holes):
    f.write(SEG.pack(0, n, n))
    for off, count, gap in spans(pos, n, holes):
        writeframes(f, target, off, count)


def readframes(f, dest, n):
    while n:
        data = frame(f, min(FRAME, n))
        dest.write(data)
        n -= len(data)


def writeframes(f, target, pos, n):
    target.seek(pos)
    while n:
        chunk = read(target, min(FRAME, n))
        append_frame(f, chunk)
        n -= len(chunk)


@contextmanager
def mapped(p):
    with p.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        yield m


import re, stat
import subprocess as sp
from collections import defaultdict

VENDOR = Path("/data/github/lineageos/vendor/samsung")
BIN = TOOL.parent
B = BLOCK
EXPECTED_MATCHES = {"vendor": 274, "system_ext": 2, "system": 0, "product": 0}
EXPECTED_FILES = 274
EXPECTED_TOUCHED = 31
EXPECTED_SHARED = 23
SPECIAL = 0xFFFFFFFF
SPAN = struct.Struct("<HHI")


SYSTEM_ONLY = False


def tool(name):
    paths = ("/usr/bin/" + name,) if SYSTEM_ONLY else (shutil.which(name), str(BIN / name))
    for p in paths:
        if p and os.access(p, os.X_OK):
            try:
                r = sp.run([p, "--help"], capture_output=True, timeout=10)
                if name == "brotli" or b"--cat" in r.stdout + r.stderr:
                    return p
            except (OSError, sp.TimeoutExpired):
                pass
    raise ValueError(
        "Benötigt: " + name + (" mit --cat (erofs-utils)" if name == "dump.erofs" else "")
    )


def ranges(spec):
    v = list(map(int, spec.split(",")))
    need(v[0] == len(v) - 1 and v[0] % 2 == 0, "Ungültige Blockliste")
    for a, b in zip(v[1::2], v[2::2]):
        need(
            0 <= a < b <= (1 << 34) // B,
            f"Unplausibler Blockbereich [{a},{b}) (16-GiB-Schutzgrenze)",
        )
        yield a, b


def cat(dump, img, rel):
    r = sp.run([dump, "--cat", "--path=/" + rel, str(img)], capture_output=True)
    if r.returncode:
        return None
    return hashlib.sha256(r.stdout).hexdigest()


def extents(dump, img, rel):
    r = sp.run([dump, "-e", "--path=/" + rel, str(img)], capture_output=True)
    if r.returncode:
        return None
    s = r.stdout.decode(errors="replace")
    pairs = re.findall(r"(?m)^\s*\d+:.*?\|\s*\d+\s*:\s*(\d+)\.\.\s*(\d+)\s*\|", s)
    n = re.search(r":\s*(\d+) extents? found", s)
    if not pairs or (n and len(pairs) != int(n[1])):
        return None
    return [(int(a), int(b)) for a, b in pairs]


def materialize(z, data, img, part="vendor"):
    lines = z.read(part + ".transfer.list").decode("ascii").splitlines()
    need(lines[0] in ("2", "3", "4"), "Vendor-Transferformat prüfen")
    order = {}
    with data.open("rb") as raw, img.open("w+b") as out:
        for line in lines[4:]:
            if not line.strip():
                continue
            cmd, spec = line.split(maxsplit=1)
            need(cmd in ("new", "zero", "erase"), "Nur Full-OTA unterstützt")
            for lo, hi in ranges(spec):
                if cmd == "new":
                    out.seek(lo * B)
                    for b in range(lo, hi):
                        need(b not in order, "Doppelte Blockzuordnung")
                        order[b] = len(order)
                    for i in range(lo, hi, 256):
                        out.write(read(raw, min(hi - i, 256) * B))
                else:
                    # Full OTA starts with a new sparse file. No need to write zero blocks.
                    need(
                        not any(k in order for k in range(lo, hi)), "Überlappende Transferbereiche"
                    )
                    if out.seek(0, 2) < hi * B:
                        out.truncate(hi * B)
        need(not raw.read(1), "Transferliste unvollständig")
    return order


def block_slices(start, stop):
    """Split [start,stop) into nonempty, block-local half-open ranges."""
    need(0 <= start < stop, "Leerer oder ungültiger Dateibereich")
    while start < stop:
        block, lo = divmod(start, B)
        end = min(stop, (block + 1) * B)
        hi = end - block * B
        need(0 <= lo < hi <= B, "Ungültiger Teilblock")
        yield block, lo, hi
        start = end


FULL = (1 << B) - 1


def bits(l, r):
    return (1 << r) - (1 << l)


def collect():
    files = {}
    for dev in ("z3s", "universal9830-common"):
        d = VENDOR / dev / "proprietary"
        need(d.is_dir(), "Extraktionspfad fehlt: " + str(d))
        for p in d.rglob("*"):
            if p.is_symlink() or not p.is_file():
                continue
            rel = p.relative_to(d).as_posix().removeprefix("vendor/").removeprefix("VENDOR/")
            if not rel.startswith(("system/", "system_ext/", "product/", "odm/")):
                files.setdefault(rel, []).append(p)
    return files


def recovery_plan(z, raw, log):
    info = z.getinfo("recovery.img")
    raw.seek(info.header_offset)
    head = read(raw, 30)
    need(head[:4] == b"PK\x03\x04", "Recovery-ZIP-Kopf ungültig")
    start = raw.tell() + sum(struct.unpack_from("<HH", head, 26))
    raw.seek(start)
    original = read(raw, info.compress_size)
    image = z.read(info)
    log("Recovery-ZIP-Methode", info.compress_type, "| zlib", zlib.ZLIB_RUNTIME_VERSION)
    need(info.compress_type in (0, 8), "Unbekannte Recovery-Kompression")
    choices = (
        [(0, 0)]
        if not info.compress_type
        else [
            (level, mem)
            for mem in (8, 9, 7, 6, 5, 4, 3, 2, 1)
            for level in (6, 9, 1, 7, 8, 5, 4, 3, 2)
        ]
    )
    for level, mem in choices:
        if pack_image(image, level, mem, original) == original:
            log(
                "Recovery-ZIP exakt reproduzierbar | Level",
                level,
                "| memLevel",
                mem,
                "| ausgelassen",
                mib(len(original)),
            )
            return start, len(original), level, mem, hashlib.sha256(image).digest()
    raise ValueError(
        "Recovery-DEFLATE weicht ab. Kein Patch. Bitte zlib-Version und ZIP-Methode melden."
    )


def vendor_plan(base, target, zb, zt, ota, log, rec_sha):
    # Map physical extents back to new.dat offsets even for reordered ranges.
    dump = tool("dump.erofs")
    old = base.with_suffix(".img")
    new = target.with_suffix(".img")
    materialize(zb, base, old)
    order = materialize(zt, target, new)
    extracted = collect()
    mask = defaultdict(list)
    files = touched = unknown = 0
    recovery_hash = cat(dump, new, "etc/recovery.img")
    need(recovery_hash == rec_sha, "Recovery in Vendor abweichend")
    if recovery_hash:
        log("SHA-256 vendor/etc/recovery.img:", recovery_hash)
        rec = ota.with_name("recovery.img")
        if rec.is_file():
            log("Identisch mit separater recovery.img:", digest(rec) == recovery_hash)
        for f in zt.namelist():
            if f.rsplit("/", 1)[-1] == "recovery.img":
                log(
                    "Identisch mit OTA-Eintrag",
                    f,
                    ":",
                    hashlib.sha256(zt.read(f)).hexdigest() == recovery_hash,
                )
    with mapped(base) as b, mapped(target) as t:
        index = {}
        for i in range(0, len(b), B):
            index.setdefault(hash(b[i : i + B]), i)
        fresh = set()
        for i in range(0, len(t), B):
            o = index.get(hash(t[i : i + B]))
            if o is None or t[i : i + B] != b[o : o + B]:
                fresh.add(i // B)
        with zipfile.ZipFile(ota.with_name("lineage_z3s-signed-target_files.zip")) as tf:
            for info in tf.infolist():
                if not info.filename.startswith("VENDOR/") or info.is_dir():
                    continue
                rel = info.filename[7:]
                if rel not in extracted or stat.S_ISLNK(info.external_attr >> 16):
                    continue
                h = hashlib.sha256(tf.read(info)).hexdigest()
                if not any(digest(p) == h for p in extracted[rel]):
                    continue
                files += 1
                if not info.file_size:
                    continue
                ex = extents(dump, new, rel)
                if not ex:
                    unknown += 1
                    log("Extent nicht lesbar:", rel)
                    continue
                hit = False
                for l, r in ex:
                    need(0 <= l < r <= new.stat().st_size, "Extent ungültig: " + rel)
                    for block, lo, hi in block_slices(l, r):
                        off = order.get(block)
                        if off not in fresh:
                            continue
                        hit = True
                        mask[off].append((lo, hi))
                if hit:
                    touched += 1
                    need(
                        cat(dump, new, rel) == h == cat(dump, old, rel),
                        "Abweichender Dateinhalt: " + rel,
                    )
        log(
            "Extraktionstreffer:",
            files,
            "| berührt:",
            touched,
            "| Mischblöcke:",
            len(mask),
            "| ungeklärt:",
            unknown,
        )
        vendor_counts(files, touched, len(mask), unknown)
        plan = {}
        for idx, parts in sorted(mask.items()):
            # Merge only overlapping regions. Adjacent files can move independently.
            merged = []
            for l, r in sorted(parts):
                if merged and l < merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(r, merged[-1][1]))
                else:
                    merged.append((l, r))
            refs = []
            for l, r in merged:
                chunk = t[idx * B + l : idx * B + r]
                at = b.find(chunk)
                need(
                    at >= 0,
                    "Keine direkte Bytequelle für Vendor-Datenblock "
                    + str(idx)
                    + ", Bereich "
                    + str((l, r))
                    + ". Kein Rückfall auf Rohdaten.",
                )
                refs.append((l, r, at))
            plan[idx] = refs
    log(
        "Aus Nightly referenzierte Teilbereiche:",
        sum(len(v) for v in plan.values()),
        "| Bytes:",
        sum(r - l for spans in plan.values() for l, r, _ in spans),
    )
    return plan


def partial(packed, data, refs):
    packed.extend(struct.pack("<IH", SPECIAL, len(refs)))
    pos = 0
    for l, r, at in refs:
        packed.extend(SPAN.pack(l, r, at))
        packed.extend(data[pos:l])
        pos = r
    packed.extend(data[pos:])


import ctypes as ct

MATCHER = r"""
#include <stdint.h>
#include <string.h>
#include <stddef.h>

static uint32_t slot(const unsigned char *p, unsigned shift) {
    uint64_t word;
    memcpy(&word,p,8);
    word ^= word >> 29;
    return (uint32_t)((word * UINT64_C(11400714819323198485)) >> shift);
}
void build(const unsigned char *b, size_t n, uint32_t *table, unsigned shift) {
    for(size_t i=0;i+8<=n;i+=32)
        table[slot(b+i,shift)]=(uint32_t)i+1;
}
// Each match must include at least 32 bytes after the anchor.
// Extend backwards up to the end of the preceding match.
unsigned find_runs(const unsigned char *b, size_t n, const uint32_t *table,
                   unsigned shift, const unsigned char *d, unsigned len,
                   uint32_t *out) {
    unsigned used=0, end=0;
    for(unsigned i=0;i+32<=len;) {
        uint32_t key=table[slot(d+i,shift)];
        if(!key) { ++i; continue; }
        size_t at=key-1;
        if(at+32>n || memcmp(b+at,d+i,32)) { ++i; continue; }
        unsigned j=i+32;
        while(j<len && at+(j-i)<n && b[at+(j-i)]==d[j]) ++j;
        while(i>end && at && b[at-1]==d[i-1]) { --at; --i; }
        out[used++]=i;
        out[used++]=j;
        out[used++]=(uint32_t)at;
        end=i=j;
    }
    return used;
}
"""


def matcher(folder):
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    need(cc, "Für den Neuaufbau wird ein C-Compiler benötigt (cc, gcc oder clang)")
    so = folder / "matches.so"
    sp.run(
        [cc, "-O3", "-std=c99", "-shared", "-fPIC", "-o", str(so), "-x", "c", "-"],
        input=MATCHER.encode(),
        check=True,
    )
    lib = ct.CDLL(str(so.resolve()))
    lib.build.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_uint]
    lib.build.restype = None
    lib.find_runs.argtypes = lib.build.argtypes + [ct.c_char_p, ct.c_uint, ct.c_void_p]
    lib.find_runs.restype = ct.c_uint
    return lib


class Matches:
    def __init__(self, lib, b):
        need(0 < len(b) <= MAX, "Nightly-Partition zu groß")
        self.base = b
        self.lib = lib
        bits = min(26, max(12, (len(b) - 1).bit_length() - 4))
        self.table = (ct.c_uint32 * (1 << bits))()
        self.args = (ct.addressof(ct.c_char.from_buffer(b)), len(b), self.table, 64 - bits)
        self.out = (ct.c_uint32 * (3 * (BLOCK // 32)))()
        lib.build(*self.args)

    def spans(self, data):
        n = self.lib.find_runs(*self.args, data, len(data), self.out)
        refs = []
        for i in range(0, n, 3):
            l, r, at = self.out[i : i + 3]
            need(data[l:r] == self.base[at : at + r - l], "Ungültiger Teiltreffer")
            refs.append((l, r, at))
        return refs


def encode(base, target, f, plan, lib, log):
    index = {}
    with base.open("rb") as src, mmap.mmap(
        src.fileno(), 0, access=mmap.ACCESS_COPY
    ) as b, target.open("rb") as t:
        for off in range(0, len(b), BLOCK):
            data = b[off : off + BLOCK]
            index.setdefault(hash(data), off)
        search = Matches(lib, b) if lib else None
        copied = extra = saved = hits = 0
        for batch in iter(lambda: t.read(FRAME), b""):
            packed = bytearray()
            finer = bytearray()
            bonus = 0
            origin = t.tell() - len(batch)
            for i in range(0, len(batch), BLOCK):
                begin = len(packed)
                data = batch[i : i + BLOCK]
                off = index.get(hash(data))
                idx = (origin + i) // BLOCK
                if idx in plan:
                    partial(packed, data, plan[idx])
                    copied += sum(r - l for l, r, _ in plan[idx])
                elif off is not None and b[off : off + len(data)] == data:
                    packed.extend(struct.pack("<I", off // BLOCK + 1))
                    copied += len(data)
                else:
                    packed.extend(bytes(4))
                    packed.extend(data)
                    if search:
                        refs = search.spans(data)
                        if refs:
                            partial(finer, data, refs)
                            bonus += sum(r - l for l, r, _ in refs)
                            continue
                if search:
                    finer.extend(packed[begin:])
            if not bonus:
                append_frame(f, packed)
                continue
            original = zlib.compress(packed, 3)
            candidate = zlib.compress(finer, 3)
            if len(candidate) < len(original):
                saved += len(original) - len(candidate)
                extra += bonus
                hits += 1
                f.write(PAIR.pack(len(finer), len(candidate)))
                f.write(candidate)
            else:
                f.write(PAIR.pack(len(packed), len(original)))
                f.write(original)
    if search:
        log(
            "  Kleinere Abschnitte:",
            hits,
            "| zusätzlich referenziert:",
            mib(extra),
            "| gespart gegenüber V4:",
            mib(saved),
        )
    return copied + extra, saved


def inventory():
    hashes = defaultdict(set)
    for dev in ("z3s", "universal9830-common"):
        d = VENDOR / dev / "proprietary"
        need(d.is_dir(), "Extraktionspfad fehlt: " + str(d))
        for p in d.rglob("*"):
            if not p.is_symlink() and p.is_file() and p.stat().st_size:
                hashes[p.stat().st_size].add(digest(p))
    need(hashes, "Extraktionsverzeichnis leer")
    return hashes


def weight(mask):
    return B if mask == FULL else bin(mask).count("1")


def identify(img):
    with img.open("rb") as f:
        f.seek(1024)
        sb = read(f, 1024)
    if sb[:4] == bytes.fromhex("e2e1f5e0"):
        return "EROFS", B
    if sb[56:58] == bytes.fromhex("53ef"):
        power = struct.unpack_from("<I", sb, 24)[0]
        need(power <= 6, "Ungültige ext-Blockgröße")
        return "ext", 1024 << power
    raise ValueError(f"Unbekanntes Format: +1024={sb[:8].hex()}, +1080={sb[56:58].hex()}")


def extmap(debug, img, path, bs, info, *, logical_ranges=False):
    # debugfs defaults to read-only. Never pass arbitrary commands or mount an image.
    if any(c in path for c in '"\\\r\n\0'):
        return None, None
    proc = sp.run([debug, "-R", 'dump_extents -l "/' + path + '"', str(img)], capture_output=True)
    if proc.returncode:
        return None, None
    ext = []
    for line in proc.stdout.decode(errors="replace").splitlines():
        if not line.strip() or line.strip().startswith("Level"):
            continue
        row = re.fullmatch(
            r"\s*\d+/\s*\d+\s+\d+/\s*\d+\s+(\d+)\s*-\s*(\d+)\s+(\d+)\s*-\s*(\d+)\s+(\d+)\s*", line
        )
        if not row:
            return None, None
        first, last, a, b, num = map(int, row.groups())
        if not num or last - first + 1 != num or b - a + 1 != num:
            return None, None
        size = min(num * bs, info.file_size - first * bs)
        if size <= 0 or a * bs + size > img.stat().st_size:
            return None, None
        ext.append((first * bs, a * bs, size))
    if not ext:
        return None, None
    # Verify each mapping against the target_files payload CRC, excluding EOF padding.
    sha = hashlib.sha256()
    crc = pos = 0
    with img.open("rb") as f:
        for logical, physical, size in sorted(ext):
            if logical < pos:
                return None, None
            while pos < logical:
                zero = bytes(min(FRAME, logical - pos))
                crc = zlib.crc32(zero, crc)
                sha.update(zero)
                pos += len(zero)
            f.seek(physical)
            pos += size
            while size:
                buf = read(f, min(FRAME, size))
                crc = zlib.crc32(buf, crc)
                sha.update(buf)
                size -= len(buf)
        while pos < info.file_size:
            zero = bytes(min(FRAME, info.file_size - pos))
            sha.update(zero)
            crc = zlib.crc32(zero, crc)
            pos += len(zero)
    if crc != info.CRC:
        return None, None
    if logical_ranges:
        return sorted(ext), sha.hexdigest()
    return [(a, a + n) for _, a, n in ext], sha.hexdigest()


def avb_ranges(raw, part, recipes=None):
    end = len(raw)
    need(end >= 64 and raw[-64:-60] == b"AVBf", "kein AVB-Footer am Abbildende")
    orig, off, size = struct.unpack_from(">QQQ", raw, end - 52)
    need(
        orig <= off and 256 <= size <= end - 64 - off and raw[off : off + 4] == b"AVB0",
        "AVB-Kopf ungültig",
    )
    auth, aux = struct.unpack_from(">QQ", raw, off + 12)
    start, length = struct.unpack_from(">QQ", raw, off + 96)
    need(
        256 + auth + aux <= size and start + length <= aux, "AVB-Deskriptoren außerhalb des Kopfes"
    )
    cursor = off + 256 + auth + start
    stop = cursor + length
    spans = [("AVB-vbmeta", off, off + size), ("AVB-Footer", end - 64, end)]
    while cursor < stop:
        need(stop - cursor >= 16, "AVB-Deskriptor verkürzt")
        tag, n = struct.unpack_from(">QQ", raw, cursor)
        need(cursor + 16 + n <= stop, "AVB-Deskriptor zu lang")
        if tag == 1:
            need(n >= 164, "AVB-Baumdeskriptor verkürzt")
            image, tree, ts = struct.unpack_from(">QQQ", raw, cursor + 20)
            fec, fs = struct.unpack_from(">QQ", raw, cursor + 56)
            plen = struct.unpack_from(">I", raw, cursor + 104)[0]
            need(180 + plen <= 16 + n, "AVB-Name zu lang")
            name = raw[cursor + 180 : cursor + 180 + plen]
            if name == part.encode():
                if recipes is not None:
                    db, hb = struct.unpack_from(">II", raw, cursor + 44)
                    alg = raw[cursor + 72 : cursor + 104].split(bytes(1))[0].decode("ascii")
                    slen = struct.unpack_from(">I", raw, cursor + 108)[0]
                    need(180 + plen + slen <= 16 + n, "Saltlänge ungültig")
                    begin = cursor + 180 + plen
                    recipes.append((image, tree, ts, db, hb, alg, raw[begin : begin + slen]))
                for label, a, s in [("AVB-Hashbaum", tree, ts), ("AVB-Fehlerkorrektur", fec, fs)]:
                    if s:
                        need(image <= a < a + s <= off, "AVB-Bereich ungültig")
                        spans.append((label, a, a + s))
        cursor += 16 + n
    return spans


def ext_regions(img, sb, bs, debug):
    tool = shutil.which("dumpe2fs") or str(Path(debug).with_name("dumpe2fs"))
    if os.access(tool, os.X_OK):
        proc = sp.run([tool, "-g", str(img)], capture_output=True)
        if not proc.returncode:
            ni = struct.unpack_from("<I", sb, 40)[0]
            inode = struct.unpack_from("<H", sb, 88)[0] or 128
            for line in proc.stdout.decode(errors="replace").splitlines():
                cols = line.split(":")
                if len(cols) != 7 or not cols[0].isdigit():
                    continue
                for field, label in zip(
                    cols[2:],
                    [
                        "Superblock",
                        "Gruppendeskriptoren",
                        "Blockbitmap",
                        "Inodebitmap",
                        "Inodetabelle",
                    ],
                ):
                    mat = re.fullmatch(r"(\d+)(?:-(\d+))?", field)
                    if not mat:
                        continue
                    a = int(mat[1]) * bs
                    hi = (
                        a + ni * inode
                        if label == "Inodetabelle"
                        else (int(mat[2] or mat[1]) + 1) * bs
                    )
                    yield label, a, hi
    journal = struct.unpack_from("<I", sb, 224)[0]
    if journal:
        proc = sp.run([debug, "-R", f"dump_extents -l <{journal}>", str(img)], capture_output=True)
        if not proc.returncode:
            for line in proc.stdout.decode(errors="replace").splitlines():
                m = re.fullmatch(
                    r"\s*\d+/\s*\d+\s+\d+/\s*\d+\s+\d+\s*-\s*\d+\s+(\d+)\s*-\s*(\d+)\s+\d+\s*", line
                )
                if m:
                    yield "Journal", int(m[1]) * bs, (int(m[2]) + 1) * bs


def residual(part, img, order, masks, used, unknown, fs, bs, debug, log):
    pending = {k: m & ~used.get(k, 0) for k, m in masks.items() if m & ~used.get(k, 0)}
    totals = defaultdict(int)

    def take(name, a, b):
        if not 0 <= a < b <= limit:
            return
        for block, l, r in block_slices(a, b):
            k = order.get(block)
            if k not in pending:
                continue
            hit = pending[k] & bits(l, r)
            if hit:
                totals[name] += weight(hit)
                pending[k] ^= hit
                if not pending[k]:
                    del pending[k]

    with mapped(img) as raw:
        limit = len(raw)
        sb = raw[1024:2048]
        try:
            spans = avb_ranges(raw, part)
        except (ValueError, struct.error) as error:
            log("  AVB-Zuordnung:", error)
        else:
            for region in spans:
                take(*region)
        if fs == "ext":
            blocks = struct.unpack_from("<I", sb, 4)[0]
            if struct.unpack_from("<I", sb, 96)[0] & 128:
                blocks += struct.unpack_from("<I", sb, 336)[0] << 32
            boundary = blocks * bs
            for region in ext_regions(img, sb, bs, debug):
                take(*region)
        else:
            boundary = struct.unpack_from("<I", sb, 36)[0] << sb[12]
        for block, k in order.items():
            if k not in pending:
                continue
            a = block * B
            count = weight(pending[k])
            area = "im Dateisystem" if a < boundary else "außerhalb des Dateisystems"
            if not 0 < boundary <= limit:
                area = "Grenze unbekannt"
            if raw[a : a + B] == bytes(B):
                area = "Nullblock " + area
            else:
                area = "Rest " + area
            totals[area] += count
    need(sum(totals.values()) == unknown, "Restbilanz fehlerhaft")
    log("  Aufteilung der zuvor nicht zugeordneten Bytes:")
    for label, count in sorted(totals.items(), key=lambda x: -x[1]):
        log("   ", label, count)


def boot_check(z, tf, hashes, log):
    kernels = []
    for part in ("boot", "recovery"):
        data = z.read(part + ".img")
        if data[:8] == b"ANDROID!" and len(data) >= 48:
            size = struct.unpack_from("<I", data, 8)[0]
            version = struct.unpack_from("<I", data, 40)[0]
            page = 4096 if version in (3, 4) else struct.unpack_from("<I", data, 36)[0]
            if page in (2048, 4096, 8192, 16384, 32768, 65536) and 0 < size <= len(data) - page:
                kernel = data[page : page + size]
                kernels.append(kernel)
                log(part, "Kernel", size, "Bytes | SHA256", hashlib.sha256(kernel).hexdigest())
            else:
                log(part, "Kernelbereich unbekannt")
        else:
            log(part, "kein erkannter Android-Bootkopf")
        count = hits = 0
        for info in tf.infolist():
            if (
                not info.filename.startswith(part.upper() + "/")
                or not info.file_size
                or stat.S_ISLNK(info.external_attr >> 16)
            ):
                continue
            count += 1
            if (
                info.file_size in hashes
                and hashlib.sha256(tf.read(info)).hexdigest() in hashes[info.file_size]
            ):
                hits += 1
                log("  Extraktionstreffer", info.filename)
        log(part, "target_files-Einträge", count, "| Extraktionstreffer", hits)
        need(count and not hits, "Boot-/Recovery-Befund prüfen")
    need(len(kernels) == 2 and kernels[0] == kernels[1], "Kernelvergleich fehlgeschlagen")
    log("Nur ganze Dateien im Build-Archiv verglichen. Eingebettete Bestandteile bleiben offen.")


def audit(part, data, masks, ctx, locations):
    z, tf, hashes, dump, log, table, edits = ctx
    img = data.with_suffix(".img")
    total = sum(map(weight, masks.values()))
    log(part, "| Literalbytes", total)
    try:
        order = materialize(z, data, img, part)
        log("  Logische Größe", mib(img.stat().st_size), "| new-Blöcke", len(order))
        fs, bs = identify(img)
        log("  Dateisystem", fs, "| Blockgröße", bs)
        if fs == "ext":
            debug = shutil.which("debugfs") or next(
                (
                    str(p)
                    for p in (Path("/usr/sbin/debugfs"), Path("/sbin/debugfs"), BIN / "debugfs")
                    if os.access(p, os.X_OK)
                ),
                None,
            )
            need(debug, "debugfs aus e2fsprogs fehlt")
    except ValueError as exc:
        raise ValueError(part + " – Zuordnung fehlgeschlagen: " + str(exc)) from exc
    used = {}
    shared = {}
    rows = []
    prefix = part.upper() + "/"
    limit = img.stat().st_size
    for info in tf.infolist():
        if (
            not info.filename.startswith(prefix)
            or not info.file_size
            or stat.S_ISLNK(info.external_attr >> 16)
        ):
            continue
        rel = info.filename[len(prefix) :]
        if ".." in rel.split("/") or not rel:
            continue
        h = None
        if info.file_size in hashes:
            with tf.open(info) as inp:
                sha = hashlib.sha256()
                for chunk in iter(lambda: inp.read(FRAME), b""):
                    sha.update(chunk)
                if sha.hexdigest() in hashes[info.file_size]:
                    h = sha.hexdigest()
        paths = [rel]
        if part == "system":
            paths = ["system/" + rel, rel]
        ex = None
        for path in paths:
            if fs == "ext":
                ex, actual = extmap(debug, img, path, bs, info)
            else:
                ex = extents(dump, img, path)
                actual = cat(dump, img, path) if h and ex else None
            if ex:
                break
        match = "nein"
        if h:
            match = "ja" if ex and actual == h else "unklar"
        if not ex or any(not 0 <= l < r <= limit for l, r in ex):
            rows.append((None, rel, match))
            continue
        local = {}
        for l, r in ex:
            for block, lo, hi in block_slices(l, r):
                idx = order.get(block)
                mask = masks.get(idx, 0)
                if mask:
                    hit = mask if lo == 0 and hi == B else mask & bits(lo, hi)
                    if hit:
                        local[idx] = local.get(idx, 0) | hit
        for k, m in local.items():
            prior = used.get(k, 0)
            if prior & m:
                shared[k] = shared.get(k, 0) | (prior & m)
            used[k] = prior | m
        rows.append((sum(map(weight, local.values())), rel, match))
    unknown = total - sum(map(weight, used.values()))
    rows.sort(key=lambda row: -(row[0] or 0))
    for n, rel, match in rows:
        table.writerow((part, rel, "?" if n is None else n, match))
    log(
        "  Zugeordnet",
        total - unknown,
        "| davon mehrfach",
        sum(map(weight, shared.values())),
        "| ohne Zuordnung",
        unknown,
        "| Dateien ohne Extents",
        sum(n is None for n, _, _ in rows),
    )
    log(
        "  Extraktion bytegleich",
        sum(m == "ja" for _, _, m in rows),
        "| mit Literalüberschneidung",
        sum(m == "ja" and bool(n) for n, _, m in rows),
        "| Treffer ungeklärt",
        sum(m == "unklar" or (m == "ja" and n is None) for n, _, m in rows),
    )
    residual(part, img, order, masks, used, unknown, fs, bs, debug if fs == "ext" else None, log)
    matches = sum(m == "ja" for _, _, m in rows)
    # Hybrid builds replace vendor services. Check every matched file regardless of count.
    if DYNAMIC:
        log("Dateien", part, len(rows), "Extraktionstreffer", matches)
    need(
        (bool(rows) and (part != "vendor" or matches > 0) if DYNAMIC else matches == EXPECTED_MATCHES[part])
        and all(n is not None and (m == "nein" or (m == "ja" and n == 0)) for n, _, m in rows),
        "Extraktionsbefund abweichend oder unvollständig: " + part,
    )
    if edits is not None:
        try:
            blocks = tree_blocks(img, order, part, True)
            indices = blocks.keys() & locations.keys()
            need(not indices.intersection(used), "AVB überlappt Dateibereich")
            for idx in indices:
                pos, at = locations[idx]
                edits[pos].append(at)
            log(part, "AVB-Baum bytegleich, ersetzbare Blöcke", len(indices))
        except (ValueError, struct.error, OSError) as exc:
            log(part, "AVB-Daten beibehalten:", exc)
    for n, rel, m in rows[:6]:
        if n:
            log(" ", str(n) + " Bytes" if n < 1048576 else mib(n), rel, "| Extraktion", m)
    for n, rel, m in rows:
        if m == "unklar" or (m == "ja" and n != 0):
            log("  Prüfen:", rel, n, m)


# Compact format: same records as V6, plus transfer lists after HEAD and a
# reserved code for a complete literal block in the AVB tree. Original vbmeta,
# signatures and error correction are copied without modification.
COMPACT = b"Z3SAVB01"
TREE = SPECIAL - 1
V6_HASH = "bbe98d8a4d30a736d262ff2d7e91a23a852c97765668d420418dce0d1329c27d"
REC_HASH = "1d808320d7067d5b3be5d67ecbfe47642ea4239fd253f83f437e41381b36759d"
VB_HASH = "205c51e9f1154de05f84abaeacb46cf431e2ba80215b7441b3f16c1f7fbc83d7"


def make_tree(data, size, algorithm, salt):
    need(
        algorithm in ("sha1", "sha256", "sha512") and B < size <= len(data) and size % B == 0,
        "AVB-Parameter nicht unterstützt",
    )
    prototype = hashlib.new(algorithm, salt)
    pad = bytes((1 << (prototype.digest_size - 1).bit_length()) - prototype.digest_size)
    levels = []
    while size > B:
        result = bytearray()
        for start in range(0, size, B):
            h = prototype.copy()
            h.update(data[start : start + B])
            result.extend(h.digest() + pad)
        result.extend(bytes(-len(result) % B))
        levels.append(result)
        data, size = result, len(result)
    return b"".join(reversed(levels))


def tree_blocks(img, order, part, verify):
    with mapped(img) as raw:
        recipes = []
        avb_ranges(raw, part, recipes)
        need(len(recipes) == 1, "Kein eindeutiger AVB-Baum")
        image, tree, ts, db, hb, alg, salt = recipes[0]
        need(db == hb == B and tree % B == 0 and ts % B == 0, "Andere AVB-Blockgröße")
        payload = make_tree(raw, image, alg, salt)
        need(len(payload) == ts, "AVB-Baumlänge weicht ab")
        if verify:
            need(raw[tree : tree + ts] == payload, "AVB-Baum weicht ab")
        return {
            order[block]: payload[j : j + B]
            for j in range(0, ts, B)
            if (block := (tree + j) // B) in order
        }


class Transfers:
    def __init__(self, f):
        self.items = {p + ".transfer.list": frame(f, FRAME) for p in PARTS}

    def read(self, name):
        return self.items[name]


def complete_tree(data, part, lists, holes):
    need(lists is not None, "Fehlende Transferlisten")
    img = data.with_suffix(".avb")
    try:
        order = materialize(lists, data, img, part)
        blocks = tree_blocks(img, order, part, False)
        need(holes <= blocks.keys(), "AVB-Verweis außerhalb des Baums")
        with data.open("r+b") as dst:
            for i in sorted(holes):
                dst.seek(i * B)
                dst.write(blocks[i])
    finally:
        img.unlink(missing_ok=True)


def compact(source, dest, edits, ota):
    need(edits, "Keine vollständig ersetzbaren AVB-Blöcke")
    with source.open("rb") as src, dest.open("xb") as f, zipfile.ZipFile(ota) as z:
        f.write(COMPACT + read(src, HEAD.size)[8:])
        for part in PARTS:
            data = z.read(part + ".transfer.list")
            need(0 < len(data) <= FRAME, "Transferliste zu lang")
            append_frame(f, data)
        for pos, starts in sorted(edits.items()):
            need(pos >= src.tell(), "Überlappende Frames")
            while src.tell() < pos:
                f.write(read(src, min(pos - src.tell(), FRAME)))
            original = frame(src, 2 * FRAME)
            cur = 0
            packed = bytearray()
            for at in sorted(starts):
                need(
                    cur <= at and original[at : at + 4] == bytes(4) and at + 4 + B <= len(original),
                    "Kein Literalblock",
                )
                packed.extend(original[cur:at])
                packed.extend(struct.pack("<I", TREE))
                cur = at + 4 + B
            packed.extend(original[cur:])
            append_frame(f, packed)
        shutil.copyfileobj(src, f, FRAME)
    need(dest.stat().st_size < source.stat().st_size, "AVB-Variante spart keinen Platz")


def restore_partial(raw, i, b, count, dest, expected):
    n = struct.unpack_from("<H", raw, i)[0]
    i += 2
    need(0 < n <= count, "Ungültige Anzahl Teilbereiche")
    pos = 0
    audit = []
    for _ in range(n):
        l, r, at = SPAN.unpack_from(raw, i)
        i += SPAN.size
        need(pos <= l < r <= count and at + r - l <= len(b), "Ungültiger Teilverweis")
        dest.write(raw[i : i + l - pos])
        i += l - pos
        dest.write(b[at : at + r - l])
        audit.append((l, r, at))
        pos = r
    if expected is not None:
        need(audit == expected, "Abweichender Kopierplan")
    dest.write(raw[i : i + count - pos])
    return i + count - pos, audit


def decode(base, f, out, n, locations, holes):
    masks = {}
    with mapped(base) as b, out.open("xb") as dest:
        while n:
            length = min(n, FRAME)
            framepos = f.tell()
            raw = frame(f, 2 * FRAME)
            i = 0
            for j in range(0, length, BLOCK):
                count = min(BLOCK, length - j)
                code = struct.unpack_from("<I", raw, i)[0]
                i += 4
                idx = dest.tell() // BLOCK
                expected = None
                if code == SPECIAL:
                    i, refs = restore_partial(raw, i, b, count, dest, expected)
                    mask = bits(0, count)
                    for l, r, _ in refs:
                        mask &= ~bits(l, r)
                    if mask:
                        masks[idx] = mask
                elif code == TREE:
                    need(count == B, "Kurzer AVB-Block")
                    holes.add(idx)
                    dest.write(bytes(B))
                elif code:
                    off = (code - 1) * BLOCK
                    need(off + count <= len(b), "Ungültiger Blockverweis")
                    dest.write(b[off : off + count])
                else:
                    need(i + count <= len(raw), "Unvollständige Nutzdaten")
                    dest.write(raw[i : i + count])
                    if count == B and locations is not None:
                        locations[idx] = (framepos, i - 4)
                    masks[idx] = FULL if count == B else bits(0, count)
                    i += count
            need(i == len(raw), "Ungültiges Frameende")
            n -= length
    return masks


def replay(tool, base, patch, folder, reference=None, ctx=None):
    out = folder / "candidate.zip"
    with patch.open("rb") as f, zipfile.ZipFile(base) as zb, out.open("xb") as dest:
        magic, bh, th, nt = HEAD.unpack(read(f, HEAD.size))
        need(
            magic in (MAGIC, COMPACT)
            and bh.hex() == BASE_HASH
            and th.hex() == TARGET_HASH
            and 0 < nt <= MAX,
            "Falsche Patchversion oder Firmware",
        )
        lists = Transfers(f) if magic == COMPACT else None
        rec = REC.unpack(read(f, REC.size))
        boot, pieces = readboot(f)
        for start, size, level, mem, _ in (rec, boot):
            need(
                0 < size <= nt - start
                and ((level == mem == 0) or (1 <= level <= 9 and 1 <= mem <= 9)),
                "ZIP-Parameter ungültig",
            )
        skipped = 0
        seen = set()
        for seq in range(2 * len(PARTS) + 1):
            tag, n, expected = SEG.unpack(read(f, SEG.size))
            need(dest.tell() + expected <= nt, "ZIP-Länge ungültig")
            if seq % 2 == 0:
                need(tag == 0 and n == expected, "Segment ungültig")
                for off, count, gap in spans(dest.tell(), n, (rec, boot)):
                    readframes(f, dest, count)
                    if gap:
                        dest.seek(gap, 1)
                        skipped += 1
                continue
            need(
                1 <= tag <= len(PARTS) and tag not in seen and 0 < n <= MAX,
                "Partitionsdaten ungültig",
            )
            seen.add(tag)
            name = PARTS[tag - 1]
            say("Rekonstruktion:", name, "…")
            with tempfile.TemporaryDirectory(dir=folder) as td:
                p = Path(td)
                b = unpack(tool, zb, name, p, "old")
                restored = p / (name + ".new.dat")
                locations = {} if ctx else None
                holes = set()
                masks = decode(b, f, restored, n, locations, holes)
                if holes:
                    complete_tree(restored, name, lists, holes)
                b.unlink()
                compressed = p / (name + ".new.dat.br")
                codec(tool, restored, compressed, False)

                say(name, "Brotli-Bytes erwartet", expected, "erzeugt", compressed.stat().st_size)
                need(
                    compressed.stat().st_size == expected,
                    "Brotli-Ausgabe abweichend: " + name + " – Build-Encoder prüfen",
                )
                with compressed.open("rb") as src:
                    if reference:
                        with reference.open("rb") as ref:
                            ref.seek(dest.tell())
                            for data in iter(lambda: src.read(FRAME), b""):
                                need(
                                    read(ref, len(data)) == data, "Brotli-Bytes abweichend: " + name
                                )
                                dest.write(data)
                    else:
                        shutil.copyfileobj(src, dest, FRAME)
                if ctx:
                    audit(name, restored, masks, ctx, locations)
                if name == "vendor":
                    restored.rename(folder / "vendor.dat")
                del masks, locations
        need(skipped == 2 and dest.tell() == nt and not f.read(1), "Falsches Dateiende")
    finish_boot(out, boot, pieces, finish_recovery(out, folder, rec))
    need(digest(out) == TARGET_HASH, "Ziel-SHA-256 stimmt nicht")
    if reference:
        with out.open("rb") as f, reference.open("rb") as ref:
            for data in iter(lambda: f.read(FRAME), b""):
                need(read(ref, len(data)) == data, "Bytevergleich fehlgeschlagen")
            need(not ref.read(1), "Referenz ist länger")
    return out


HYBRID = "1798793689"
HYBRID_HASH = "633bb93a4c61704c29a275560c6ac38cc940665bd00d0a3be421cd11f5d1604a"
HYBRID_NAME = "lineage-24.0-20270101-UNOFFICIAL-z3s-signed.zip"
RELEASES = Path("/software/lineageos/releases")
META = "META-INF/com/android/metadata"
DYNAMIC = False
BUILD_ID = "1798464222"


def check_hash(value):
    need(isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value), "Ungültige SHA-256")
    return value


def metadata(z):
    names = z.namelist()
    need(len(names) == len(set(names)), "Doppelte ZIP-Einträge")
    fields = {}
    for line in z.read(META).decode().splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition("=")
        need(sep and key not in fields, "Ungültige OTA-Metadaten")
        fields[key] = value.strip()
    need(fields.get("pre-device") == "z3s" and fields.get("ota-type") == "BLOCK"
         and not {"ota-wipe", "ota-downgrade", "pre-build", "pre-build-incremental"} & fields.keys(),
         "Nur vollständige z3s-BLOCK-OTAs ohne Wipe oder Downgrade")
    for p in PARTS:
        z.getinfo(p + ".new.dat.br")
        z.getinfo(p + ".transfer.list")
    return fields["post-build-incremental"]


def select_target(root):
    pattern = f"z3s-sign-*/firmware/releases/hybrid-{HYBRID}/{HYBRID_NAME}"
    hits = [p for p in sorted(root.glob(pattern)) if
            p.with_name("lineage_z3s-signed-target_files.zip").is_file() and digest(p) == HYBRID_HASH]
    need(hits, "Geprüftes Hybrid-OTA samt signierten target_files fehlt unter " + str(root))
    return hits[0]


def validate_profile(d):
    need(isinstance(d, dict) and d.get("format") == "z3s-private-1", "Profilformat falsch")
    for key in ("base", "target", "kernel", "recovery", "vbmeta"):
        check_hash(d[key])
    need(isinstance(d["name"], str) and re.fullmatch(
        r"lineage-24\.0-[0-9]{8}-UNOFFICIAL-z3s-signed\.zip", d["name"]), "Zielname falsch")
    need(isinstance(d["build"], str) and re.fullmatch("[0-9]{10}", d["build"])
         and int(d["build"]) >= int(HYBRID), "Buildnummer falsch")
    if d["build"] == HYBRID:
        need(d["target"] == HYBRID_HASH and d["name"] == HYBRID_NAME, "Hybrid-Referenz falsch")
    return d


def create_profile(target, base_hash, target_hash):
    need(digest(target) == check_hash(target_hash), "Abweichendes Ziel-OTA")
    with zipfile.ZipFile(target) as z:
        build_id = metadata(z)
        recovery = z.read("recovery.img")
        k = kernel(recovery, verify=False)[1]
        need(k == kernel(z.read("boot.img"), verify=False)[1], "Kernelvergleich fehlgeschlagen")
        sha = lambda data: hashlib.sha256(data).hexdigest()
        return validate_profile(dict(format="z3s-private-1", name=target.name, build=build_id,
            base=base_hash, target=target_hash, kernel=sha(k), recovery=sha(recovery),
            vbmeta=sha(z.read("vbmeta.img"))))


def read_profile(path, expected):
    raw = path.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == check_hash(expected), "Profil-Prüfsumme falsch")
    d = validate_profile(json.loads(raw))
    check_hash(d["patch"])
    return d


def configure(args):
    # One invocation processes exactly one pair. Legacy commands retain their pinned values.
    global DYNAMIC, BASE_HASH, TARGET_HASH, BUILD_ID, DST, KERNEL, REC_HASH, VB_HASH
    if args.operation == "pair":
        if args.target is None:
            args.target = select_target(RELEASES)
        elif not args.target_sha256:
            need(args.target.name == HYBRID_NAME, "Für neue Ziele --target-sha256 angeben")
        base_hash = check_hash(args.base_sha256 or BASE_HASH)
        need(digest(args.base) == base_hash, "Nightly-Prüfsumme falsch")
        with zipfile.ZipFile(args.base) as z:
            metadata(z)
        d = create_profile(args.target, base_hash, args.target_sha256 or HYBRID_HASH)
        args.profile_data = d
        args.reuse = None
    else:
        d = read_profile(args.profile, args.profile_sha256)
        args.sha256 = d["patch"]
    BASE_HASH, TARGET_HASH, BUILD_ID, DST = d["base"], d["target"], d["build"], d["name"]
    KERNEL, REC_HASH, VB_HASH = d["kernel"], d["recovery"], d["vbmeta"]
    DYNAMIC = True
    say("Privater Lauf für", BUILD_ID, "| Basis", BASE_HASH, "| Ziel", TARGET_HASH)


def vendor_counts(files, touched, shared, unknown):
    if DYNAMIC:
        need(files > 0 and not unknown and 0 <= touched <= files and bool(shared) == bool(touched),
             "Unvollständige Vendor-Zuordnung")
    else:
        need((files, touched, shared, unknown) == (EXPECTED_FILES, EXPECTED_TOUCHED, EXPECTED_SHARED, 0),
             "Vendor-Befund weicht von der geprüften Referenz ab. Keine Ausgabe.")


def app_check(args, log):
    tf = args.target.with_name("lineage_z3s-signed-target_files.zip")
    need(tf.is_file(), "target_files-Archiv fehlt")
    with zipfile.ZipFile(tf) as z:
        need(
            f"ro.build.version.incremental={BUILD_ID}".encode() in z.read("SYSTEM/build.prop").splitlines(),
            "Abweichende target_files-Version",
        )
        if DYNAMIC:
            need(len(z.namelist()) == len(set(z.namelist())), "Doppelte target_files-Einträge")
            for part in PARTS:
                need(any(i.filename.startswith(part.upper()+"/") and i.file_size for i in z.infolist()),
                     "Partition fehlt in target_files: " + part)
            need("VENDOR/bin/hw/android.hardware.radio-service.samsung" in z.namelist()
                 and "VENDOR/bin/hw/rild" not in z.namelist(), "Hybrid-Funkdienst fehlt oder rild vorhanden")
        for path in [
            "SYSTEM_EXT/priv-app/OpenEUICC/OpenEUICC.apk",
            "SYSTEM_EXT/etc/permissions/privapp_whitelist_im.angry.openeuicc.xml",
            "SYSTEM_EXT/lib64/liblpac-jni.so",
            "SYSTEM/etc/permissions/android.hardware.telephony.euicc.xml",
        ]:
            if path not in z.namelist():
                raise ValueError("System-App-Komponente fehlt: " + path)
            else:
                log("target_files:", path, len(z.read(path)), "Bytes")


def fresh(args, tool, root, temp, log):
    entries = layout(args.target)
    total = args.target.stat().st_size
    with tempfile.TemporaryDirectory(dir=root) as vd, temp.open("xb") as f, args.target.open(
        "rb"
    ) as raw, zipfile.ZipFile(args.base) as zb, zipfile.ZipFile(args.target) as zt:
        f.write(HEAD.pack(MAGIC, bytes.fromhex(BASE_HASH), bytes.fromhex(TARGET_HASH), total))
        lib = matcher(Path(vd))
        pos = 0
        rec = recovery_plan(zt, raw, log)
        f.write(REC.pack(*rec))
        boot = writeboot(f, zt, raw, log)
        say("Vorabprüfung der Vendor-Blöcke …")
        vb = unpack(tool, zb, "vendor", Path(vd), "old")
        vt = unpack(tool, zt, "vendor", Path(vd), "new")
        plan = vendor_plan(vb, vt, zb, zt, args.target, log, rec[4].hex())
        for img in (vb, vt):
            img.with_suffix(".img").unlink()
        for off, stored, name in entries:
            need(pos <= off, "Überlappende ZIP-Einträge")
            writeraw(f, raw, pos, off - pos, (rec, boot))
            say("Entpacke und vergleiche:", name, "…")
            with tempfile.TemporaryDirectory(dir=root) as td:
                b = vb if name == "vendor" else unpack(tool, zb, name, Path(td), "old")
                t = vt if name == "vendor" else unpack(tool, zt, name, Path(td), "new")
                n = t.stat().st_size
                start = f.tell()
                f.write(SEG.pack(PARTS.index(name) + 1, n, stored))
                copied, _ = encode(
                    b,
                    t,
                    f,
                    plan if name == "vendor" else {},
                    None if name == "vendor" else lib,
                    log,
                )
                log(
                    name,
                    "| ZIP",
                    mib(stored),
                    "| entpackt",
                    mib(n),
                    "| übernommen",
                    f"{copied/n:.2%}",
                    "| neue Blockbytes",
                    n - copied,
                    "| Patch",
                    mib(f.tell() - start),
                )
            pos = off + stored
        writeraw(f, raw, pos, total - pos, (rec, boot))


def export_files(ota, folder, patch=None):
    need(digest(ota) == TARGET_HASH, "OTA-Prüfsumme falsch")
    with zipfile.ZipFile(ota) as z:
        for name, expected in [("recovery.img", REC_HASH), ("vbmeta.img", VB_HASH)]:
            data = z.read(name)
            need(hashlib.sha256(data).hexdigest() == expected, "Abweichend: " + name)
            (folder / name).write_bytes(data)
        meta = z.read("META-INF/com/android/metadata")
        need(
            b"pre-device=z3s" in meta.splitlines()
            and f"post-build-incremental={BUILD_ID}".encode() in meta.splitlines(),
            "OTA-Metadaten falsch",
        )
        (folder / "ota-metadata.txt").write_bytes(meta)
    ota.rename(folder / DST)
    names = [DST, "recovery.img", "vbmeta.img", "ota-metadata.txt"]
    if patch:
        names.append(patch.name)
        if DYNAMIC:
            names.append("pair.json")
    (folder / "SHA256SUMS").write_text(
        "".join(f"{digest(folder/name)}  {name}\n" for name in names)
    )
    (folder / "TEST.txt").write_text(
        f"SM-G988B / z3s · {BUILD_ID}\nOTA bytegeprüft. Gerätetest offen.\n"
        "Die ZIP ist das Installationspaket. Keine Delta-Datei flashen.\n"
        "Private Prüfung. Keine Freigabe. Keine automatische Geräteaktion.\n"
    )


def build(args, br):
    if not DYNAMIC:
        need(digest(args.target) == TARGET_HASH, "Falsches Ziel-ZIP")
    need(
        shutil.which("debugfs")
        or any(
            os.access(p, os.X_OK)
            for p in (Path("/usr/sbin/debugfs"), Path("/sbin/debugfs"), BIN / "debugfs")
        ),
        "debugfs aus e2fsprogs fehlt",
    )
    tfpath = args.target.with_name("lineage_z3s-signed-target_files.zip")
    need(tfpath.is_file(), "target_files fehlt: " + str(tfpath))
    if args.reuse:
        need(digest(args.reuse) == V6_HASH, "Unbekannter V6-Patch")
    with tempfile.TemporaryDirectory(dir=args.out, prefix=".z3s-work-") as td:
        tmp = Path(td)
        result = tmp / "result"
        result.mkdir()
        with (result / "audit.txt").open("x") as out, (result / "files.tsv").open(
            "x", newline=""
        ) as t:

            def log(*a):
                say(*a)
                print(*a, file=out, flush=True)

            log("[1/4] Referenzen, OpenEUICC und Eingabedateien")
            app_check(args, log)
            baseline = result / f"z3s-{BUILD_ID}.v6delta"
            if args.reuse:
                shutil.copyfile(args.reuse, baseline)
                need(digest(baseline) == V6_HASH, "Patch während des Kopierens verändert")
                log("Geprüfter V6-Patch übernommen")
            else:
                fresh(args, br, tmp, baseline, log)
            log("[2/4] V6-Rekonstruktion und technisches Inventar")
            table = csv.writer(t, delimiter="\t")
            table.writerow(
                ("Partition", "Pfad", "V6-Literalbytes physisch", "Extraktion SHA256 bestätigt")
            )
            edits = None if args.no_avb else defaultdict(list)
            with zipfile.ZipFile(args.target) as z, zipfile.ZipFile(tfpath) as tf:
                hashes = inventory()
                boot_check(z, tf, hashes, log)
                ctx = (z, tf, hashes, tool("dump.erofs"), log, table, edits)
                first = tmp / "baseline"
                first.mkdir()
                ota = replay(br, args.base, baseline, first, args.target, ctx)
            log("V6-Bytevergleich OK", mib(baseline.stat().st_size))
            log("[3/4] AVB-Hashbäume und abschließender Vergleich")
            patch = baseline
            if edits:
                candidate = tmp / f"z3s-{BUILD_ID}.z3s"
                second = tmp / "compact"
                second.mkdir()
                try:
                    compact(baseline, candidate, edits, args.target)
                    checked = replay(br, args.base, candidate, second, args.target)
                except (
                    ValueError,
                    KeyError,
                    struct.error,
                    zlib.error,
                    zipfile.BadZipFile,
                    subprocess.CalledProcessError,
                    OSError,
                ) as exc:
                    log("Optimierung verworfen, geprüfte V6 bleibt erhalten:", exc)
                else:
                    log(
                        "AVB-Variante bytegleich. Ersparnis:",
                        mib(baseline.stat().st_size - candidate.stat().st_size),
                    )
                    patch = result / candidate.name
                    candidate.rename(patch)
                    baseline.unlink()
                    ota = checked
            else:
                log("V6 beibehalten")
            log("[4/4] Testpaket", patch.name, mib(patch.stat().st_size))
            log("Patch-SHA256", digest(patch))
            log("OTA-Bytevergleich OK", TARGET_HASH)
            log(
                "V6-Inventar vor optionaler Baumoptimierung. Eingebettete Bestandteile offen. Keine Lizenzfreigabe."
            )
            if DYNAMIC:
                need(digest(args.base) == BASE_HASH, "Nightly während des Laufs verändert")
                profile = result / "pair.json"
                profile.write_text(json.dumps(dict(args.profile_data, patch=digest(patch)),
                                              indent=2, sort_keys=True) + "\n")
                log("pair.json SHA-256", digest(profile))
            export_files(ota, result, patch)
        if getattr(args, "staging", None):
            result.rename(args.staging)
            return
        deliver(result, args.out)


def deliver(result, parent):
    import uuid

    dst = parent / ("z3s-test-" + uuid.uuid4().hex[:12])
    need(not os.path.lexists(dst), "Ausgabepfad belegt")
    result.rename(dst)
    say("Fertig. Privater Ordner:", dst)
    say("Geprüftes OTA:", dst / DST)
    say("Bestätigte OTA-SHA256:", TARGET_HASH)
    say("Kein Gerät geändert. Keine Veröffentlichung.")


def apply(args, br):
    expected = args.sha256 or V6_HASH
    need(
        re.fullmatch("[a-f0-9]{64}", expected) and digest(args.patch) == expected,
        "Falsche Patch-Prüfsumme. Für einen neuen Patch --sha256 mit unabhängig geprüftem Wert angeben.",
    )
    with tempfile.TemporaryDirectory(dir=args.out, prefix=".z3s-apply-") as td:
        tmp = Path(td)
        dst = tmp / "result"
        dst.mkdir()
        ota = replay(br, args.base, args.patch, tmp)
        export_files(ota, dst)
        deliver(dst, args.out)


def device():
    need(shutil.which("adb"), "adb fehlt")

    def shell(*cmd):
        return sp.check_output(["adb", "shell", *cmd], text=True, timeout=25).strip()

    need(shell("getprop", "ro.product.device") == "z3s", "Gerät ist kein z3s")
    need(shell("getprop", "ro.build.version.incremental") == "1798464222", "Build abweichend")
    need(
        "feature:android.hardware.telephony.euicc" in shell("pm", "list", "features").splitlines(),
        "eUICC-Feature fehlt",
    )
    need(
        any(
            x.startswith("package:/system_ext/priv-app/OpenEUICC/")
            for x in shell("pm", "path", "im.angry.openeuicc").splitlines()
        ),
        "OpenEUICC fehlt als privilegierte System-App",
    )
    need(
        "im.angry.openeuicc/"
        in shell(
            "cmd",
            "package",
            "query-services",
            "--brief",
            "-a",
            "android.service.euicc.EuiccService",
        ),
        "LPA-Dienst fehlt",
    )
    say(
        "z3s, Build, eUICC-Feature, privilegierte App und LPA-Dienst erkannt. Karten und Mobilfunk separat testen."
    )


def main():
    global VENDOR, SYSTEM_ONLY
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    release = sub.add_parser("release", help="Private pair, PNG cleanup, audit and source review")
    if sys.argv[1:2] == ["release"]:
        import z3s_release
        z3s_release.options(release)
    b = sub.add_parser("build", help="Generate and audit the pinned private build")
    b.add_argument("--base", type=Path, default=BASE)
    b.add_argument("--target", type=Path, default=TARGET)
    b.add_argument("--vendor", type=Path, default=VENDOR)
    b.add_argument("--out", type=Path, default=Path.home())
    b.add_argument("--reuse", type=Path, help="Optional audited V6 patch")
    b.add_argument("--no-avb", action="store_true", help="Keep V6 layout and original AVB bytes")
    a = sub.add_parser("apply", help="Reconstruct from the original nightly and a trusted patch")
    a.add_argument("base", type=Path)
    a.add_argument("patch", type=Path)
    a.add_argument("--sha256", type=str.lower)
    a.add_argument("--out", type=Path, default=Path.cwd())
    pair = sub.add_parser("pair", help="Create a private hybrid delta for two verified full OTAs")
    pair.add_argument("--base", type=Path, default=BASE)
    pair.add_argument("--target", type=Path)
    pair.add_argument("--base-sha256")
    pair.add_argument("--target-sha256")
    pair.add_argument("--vendor", type=Path, default=VENDOR)
    pair.add_argument("--out", type=Path, default=Path.home())
    pair.add_argument("--no-avb", action="store_true")
    restore = sub.add_parser("restore", help="Restore using a separately trusted profile hash")
    restore.add_argument("base", type=Path)
    restore.add_argument("patch", type=Path)
    restore.add_argument("profile", type=Path)
    restore.add_argument("--profile-sha256", required=True)
    restore.add_argument("--encoder", choices=("bundled", "host"), default="bundled",
                         help="Compile Brotli 1.1.0 offline or use the existing build encoder")
    restore.add_argument("--out", type=Path, default=Path.cwd())
    sub.add_parser("check-device", help="Read-only ADB check after a manual installation")
    args = parser.parse_args()
    os.umask(0o077)
    os.environ["LC_ALL"] = "C"
    if args.operation == "release":
        return z3s_release.run(args)
    if args.operation == "check-device":
        return device()
    need(args.out.is_dir(), "Ausgabeverzeichnis fehlt")
    need(
        shutil.disk_usage(args.out).free >= (9 if args.operation in ("build", "pair") else 6) * 1024**3,
        "Freien Platz prüfen (Build 9 GiB, Anwendung 6 GiB)",
    )
    if args.operation in ("pair", "restore"):
        configure(args)
    SYSTEM_ONLY = args.operation == "restore" and args.encoder == "bundled"
    if SYSTEM_ONLY:
        os.environ["PATH"] = "/usr/bin:/bin"
        for key in ("CPATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_LIBRARY_PATH",
                    "GCC_EXEC_PREFIX", "COMPILER_PATH", "LD_PRELOAD", "Z3S_BROTLI"):
            os.environ.pop(key, None)
        decoder = "/usr/bin/brotli"
        say("Decoder:", decoder, sp.check_output([decoder, "--version"], text=True).strip())
        say("EROFS:", tool("dump.erofs"))
        need(digest(args.base) == BASE_HASH, "Falsches Nightly")
        with tempfile.TemporaryDirectory(dir=args.out, prefix=".z3s-encoder-") as work:
            return apply(args, (decoder, compile_encoder(Path(work))))
    br = resolve()
    tool("dump.erofs")
    say("Prüfe Nightly", args.base)
    if args.operation != "pair":
        need(digest(args.base) == BASE_HASH, "Falsches Nightly")
    if args.operation in ("build", "pair"):
        VENDOR = args.vendor
        build(args, br)
    else:
        apply(args, br)


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        ValueError,
        KeyError,
        struct.error,
        subprocess.SubprocessError,
        zipfile.BadZipFile,
        zlib.error,
    ) as e:
        sys.exit("Abbruch: " + str(e))
