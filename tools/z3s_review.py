# SPDX-License-Identifier: Apache-2.0
"""Offline recovery review and verified private boot animation delta. No phone or repo changes."""

import csv
import ctypes
import gzip
import hashlib
import io
import json
import shutil
import stat
import struct
import subprocess as sp
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

import z3s as z
from z3s import need


def listed(device):
    result = set()
    for dev in ("z3s", "universal9830-common"):
        for line in (device / dev / "proprietary-files.txt").read_text().splitlines():
            item = line.split("#")[0].strip().lstrip("-").split("|")[0].split(";")[0]
            for p in item.split(":"):
                if p:
                    result.add(p.strip().lstrip("/"))
    return result


def classify(raw):
    # Mark only validated outer ZIP regions. Leave gaps and unrecognized structures separate.
    regions = []
    with zipfile.ZipFile(io.BytesIO(raw)) as pkg:
        cd = pkg.start_dir
        end = raw.rfind(b"PK\x05\x06")
        need(
            cd <= end
            and end + 22 + struct.unpack_from("<H", raw, end + 20)[0] == len(raw),
            "ZIP-Ende",
        )
        need(struct.unpack_from("<I", raw, end + 16)[0] == cd, "ZIP-Offset")
        regions.extend([(cd, end, "ZIP-Verzeichnis"), (end, len(raw), "ZIP-Ende")])
        if cd >= 32 and raw[cd - 16 : cd] == b"APK Sig Block 42":
            size = struct.unpack_from("<Q", raw, cd - 24)[0]
            lo = cd - size - 8
            need(
                size >= 24 and lo >= 0 and struct.unpack_from("<Q", raw, lo)[0] == size,
                "APK-Block",
            )
            regions.append((lo, cd, "APK-Signaturblock"))
        for info in pkg.infolist():
            off = info.header_offset
            need(raw[off : off + 4] == b"PK\x03\x04", "ZIP-Kopf")
            start = off + 30 + sum(struct.unpack_from("<HH", raw, off + 26))
            regions.append((off, start, "ZIP-Kopf"))
            name = info.filename
            tag = "Nutzdaten"
            up = name.upper()
            if up == "META-INF/MANIFEST.MF":
                tag = "JAR-Manifest"
            elif up.startswith("META-INF/") and up.endswith(
                (".RSA", ".DSA", ".EC", ".SF")
            ):
                tag = "JAR-Signaturdateien"
            elif up.startswith("META-INF/"):
                tag = "sonstige META-INF"
            elif name.lower().endswith((".png", ".webp", ".jpg", ".jpeg")):
                tag = "Bilddaten"
            elif name == "desc.txt":
                tag = "desc.txt"
            elif name.endswith(".dex"):
                tag = "DEX"
            elif name.endswith(".so"):
                tag = "native Bibliothek"
            elif name == "AndroidManifest.xml":
                tag = "Manifest"
            elif name == "resources.arsc" or name.startswith("res/"):
                tag = "Ressourcen"
            if info.compress_size:
                regions.append((start, start + info.compress_size, tag))
    pos = 0
    for a, b, k in sorted(regions):
        need(pos <= a <= b <= len(raw), "ZIP-Überlappung")
        if a > pos:
            yield pos, a, "Lücke/Deskriptor"
        yield a, b, k
        pos = b


def masks_for_product(f, base, folder):
    magic, bh, th, _ = z.HEAD.unpack(z.read(f, z.HEAD.size))
    need(
        magic == z.COMPACT and bh.hex() == z.BASE_HASH and th.hex() == z.TARGET_HASH,
        "Patchkopf",
    )
    lists = z.Transfers(f)
    rec = z.REC.unpack(z.read(f, z.REC.size))
    boot, _ = z.readboot(f)
    pos = 0
    for seq in range(9):
        tag, n, stored = z.SEG.unpack(z.read(f, z.SEG.size))
        if not tag:
            size = sum(length for _, length, _ in z.spans(pos, n, (rec, boot)))
        elif tag == z.PARTS.index("product") + 1:
            raw = folder / "product.dat"
            begin = f.tell()
            masks = z.decode(base, f, raw, n, None, set())
            image = folder / "product.img"
            # AVB tree placeholders are outside file contents. Each file is verified separately.
            order = z.materialize(lists, raw, image, "product")
            raw.unlink()
            return masks, order, image, begin, n
        else:
            size = n
        while size:
            length, packed = z.PAIR.unpack(z.read(f, z.PAIR.size))
            need(0 < packed <= 2 * z.FRAME, "Frame")
            f.seek(packed, 1)
            size -= length if not tag else min(size, z.FRAME)
            need(size >= 0, "Rahmenlänge")
        pos += stored
    raise ValueError("product fehlt")


def offsets(ext, raw, img, order, masks):
    end = 0
    view = memoryview(raw)
    with img.open("rb") as f:
        for logical, lo, size in sorted(ext):
            hi = lo + size
            need(
                end <= logical and 0 < size and logical + size <= len(raw),
                "Ungültige logische Grenzen",
            )
            need(not any(view[end:logical]), "Nichtleere Lücke vor " + str(logical))
            f.seek(lo)
            for i in range(0, size, z.FRAME):
                n = min(size - i, z.FRAME)
                need(
                    f.read(n) == view[logical + i : logical + i + n],
                    "Dateidaten ab Offset " + str(logical + i),
                )
            for block, left, r in z.block_slices(lo, hi):
                mask = masks.get(order.get(block), 0) & z.bits(left, r)
                while mask:
                    a = (mask & -mask).bit_length() - 1
                    b = (mask ^ (mask + (1 << a))).bit_length() - 1
                    start = logical + block * z.B - lo
                    yield start + a, start + b
                    mask &= ~z.bits(a, b)
            end = logical + size
    need(not any(view[end:]), "Nichtleere Lücke am Ende")


def count(raw, intervals):
    ranges = list(classify(raw))
    result = Counter()
    i = 0
    for a, b in intervals:
        while a < b:
            while ranges[i][1] <= a:
                i += 1
            left, r, k = ranges[i]
            need(left <= a < r, "Bereich")
            result[k] += min(b, r) - a
            a = min(b, r)
    return dict(result)


ANIM = "media/bootanimation.zip"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack_rd(data):
    if data.startswith(b"07070"):
        return data
    if data.startswith(b"\x1f\x8b"):
        return gzip.decompress(data)
    if data.startswith(bytes.fromhex("02214c18")):
        lib = ctypes.CDLL("liblz4.so.1")
        fn = lib.LZ4_decompress_safe
        fn.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        buf = ctypes.create_string_buffer(8 << 20)
        pos = 4
        raw = bytearray()
        while pos < len(data):
            size = struct.unpack_from("<I", data, pos)[0]
            pos += 4
            if pos == len(data) and size in (0, len(raw)):
                break
            need(0 < size <= len(data) - pos, "LZ4-Block")
            n = fn(bytes(data[pos : pos + size]), buf, size, len(buf))
            need(n > 0 and len(raw) + n <= 512 << 20, "LZ4-Ausgabe")
            raw.extend(buf.raw[:n])
            pos += size
        return bytes(raw)
    if data.startswith(bytes.fromhex("04224d18")):
        return sp.run(["lz4", "-dc"], input=data, stdout=sp.PIPE, check=True).stdout
    raise ValueError("Ramdisk-Format " + data[:4].hex())


def cpio(raw, picked=None):
    pos = 0
    files = {}
    closed = False
    while pos < len(raw):
        if closed:
            while pos < len(raw) and not raw[pos]:
                pos += 1
            if pos == len(raw):
                break
        closed = False
        need(
            raw[pos : pos + 6] in (b"070701", b"070702") and pos + 110 <= len(raw),
            "CPIO-Kopf",
        )
        fields = [int(raw[pos + i : pos + i + 8], 16) for i in range(6, 110, 8)]
        mode, size, ns = fields[1], fields[6], fields[11]
        pos += 110
        need(ns > 0 and pos + ns <= len(raw) and raw[pos + ns - 1] == 0, "CPIO-Name")
        name = (
            raw[pos : pos + ns - 1]
            .decode(errors="replace")
            .removeprefix("./")
            .lstrip("/")
        )
        pos = (pos + ns + 3) & ~3
        need(pos + size <= len(raw), "CPIO-Datei")
        data = raw[pos : pos + size]
        pos = (pos + size + 3) & ~3
        if name == "TRAILER!!!":
            closed = True
            continue
        if stat.S_ISREG(mode) and size:
            need(name not in files, "Doppelter CPIO-Pfad")
            files[name] = (size, sha(data))
            if picked is not None:
                picked[name] = data
    need(closed and files, "Ramdisk unvollständig")
    return files


def recovery(image, picked=None):
    need(
        image[:8] == b"ANDROID!" and struct.unpack_from("<I", image, 40)[0] == 2,
        "Bootformat",
    )

    def u(i):
        return struct.unpack_from("<I", image, i)[0]

    page = u(36)
    need(page in (2048, 4096, 8192), "Page")

    def align(n):
        return ((n + page - 1) // page) * page

    off = page + align(u(8))
    dtbo = struct.unpack_from("<Q", image, 1636)[0]
    if not u(1632):
        dtbo = off + align(u(16)) + align(u(24))
    dtb = dtbo + align(u(1632))
    parts = {}
    for name, p, n in [
        ("Kernel", page, u(8)),
        ("Ramdisk", off, u(16)),
        ("Second", off + align(u(16)), u(24)),
        ("DTBO", dtbo, u(1632)),
        ("DTB", dtb, u(1648)),
    ]:
        if n:
            need(p + n <= len(image), "Bildgrenzen")
            parts[name] = (n, sha(image[p : p + n]))
    return parts, cpio(unpack_rd(image[off : off + u(16)]), picked)


def sections(raw):
    need(raw.startswith(b"\x89PNG\r\n\x1a\n"), "kein PNG")
    yield 0, 8, "PNG-Signatur"
    pos = 8
    while pos < len(raw):
        size = struct.unpack_from(">I", raw, pos)[0]
        typ = raw[pos + 4 : pos + 8]
        end = pos + 8 + size
        need(
            end + 4 <= len(raw)
            and zlib.crc32(raw[pos + 4 : end]) == struct.unpack_from(">I", raw, end)[0],
            "PNG-CRC",
        )
        tag = typ.decode("ascii")
        yield pos, pos + 8, tag + " Kopf"
        if size:
            yield pos + 8, end, tag + " Inhalt"
        yield end, end + 4, tag + " CRC"
        pos = end + 4
        if typ == b"IEND":
            break
    need(pos == len(raw) and typ == b"IEND", "PNG-Ende")


def compare_recovery(old, new, tf, out, log):
    import ssl

    cert = "system/etc/security/otacerts.zip"
    keep = {"prop.default", cert, "vendor_file_contexts", "vendor_property_contexts"}

    def read(zipfile_obj):
        picked = {}
        _, hashes = recovery(zipfile_obj.read("recovery.img"), picked)
        need(keep <= picked.keys(), "Recovery-Einträge fehlen")
        return hashes, picked

    before, a = read(old)
    after, b = read(new)
    changed = {k for k in after if before.get(k) != after[k]}
    log(
        "Ramdisk geändert",
        sorted(changed),
        "nur Nightly",
        len(set(before) - set(after)),
    )
    log(
        "Weitere Ramdisk-Änderungen prüfen",
        sorted((changed - keep) | (before.keys() - after.keys())),
    )
    for k in keep:
        need(
            tf.read("RECOVERY/RAMDISK/" + k) == b[k], "Ramdisk/target_files abweichend"
        )

    def der(buf):
        if b"-----BEGIN CERTIFICATE-----" in buf:
            return ssl.PEM_cert_to_DER_cert(buf.decode().strip())
        return buf

    with zipfile.ZipFile(io.BytesIO(b[cert])) as c:
        certs = [der(c.read(i)) for i in c.infolist() if not i.is_dir()]
    need(
        der(new.read("META-INF/com/android/otacert")) in certs,
        "OTA-Zertifikat fehlt in Recovery",
    )
    log(
        "Recovery-Zertifikate",
        len(certs),
        "OTA-Zertifikat enthalten",
        der(new.read("META-INF/com/android/otacert")) in certs,
    )

    def props(data):
        return {
            x.split(b"=", 1)[0]: x.split(b"=", 1)[1]
            for x in data.splitlines()
            if b"=" in x and not x.startswith(b"#")
        }

    left, right = props(a["prop.default"]), props(b["prop.default"])
    log(
        "Geänderte Property-Namen",
        sorted(
            k.decode(errors="replace")
            for k in left.keys() | right.keys()
            if left.get(k) != right.get(k)
        ),
    )
    for k in ["vendor_file_contexts", "vendor_property_contexts"]:
        x, y = set(a[k].splitlines()), set(b[k].splitlines())
        log(
            k,
            "Zeilen neu",
            len(y - x),
            "entfallen",
            len(x - y),
            "davon neu mit radio/ril/hybrid",
            sum(
                any(t in left.lower() for t in (b"radio", b"ril", b"hybrid"))
                for left in y - x
            ),
        )
        (out / (k + ".diff.txt")).write_bytes(
            b"\n".join(
                [b"- " + left for left in sorted(x - y)]
                + [b"+ " + left for left in sorted(y - x)]
            )
        )


def differences(old, data):
    need(len(old) == len(data), "PNG-Länge")
    spans = list(sections(data))
    need(spans == list(sections(old)), "PNG-Struktur abweichend")
    result = Counter()
    for lo, hi, k in spans:
        if data[lo:hi] == old[lo:hi]:
            continue
        need(
            k in ("tIME Inhalt", "tIME CRC", "tEXt Inhalt", "tEXt CRC"),
            "Abweichung " + k,
        )
        if k == "tEXt Inhalt":
            key = data[lo:hi].split(b"\0", 1)[0]
            need(
                old[lo:hi].split(b"\0", 1)[0] == key == b"date:create",
                "tEXt-Schlüssel abweichend",
            )
            k += " " + key.decode("latin1")
        result[k] += sum(x != y for x, y in zip(old[lo:hi], data[lo:hi]))
    return result


def analyze(oldzip, raw, intervals, loc, loc0, log):
    a = pictures(oldzip)
    b = pictures(raw)
    need(a.keys() == b.keys() and a, "Bildsatz")
    plan = defaultdict(list)
    counts = Counter()
    delta = Counter()
    for name, (offset, data, digest) in b.items():
        other, source, h = a[name]
        need(sha(data) == digest and sha(source) == h, "ZIP-Methode")
        delta.update(differences(source, data))
        for lo, hi in intervals:
            left = max(offset, lo) - offset
            r = min(offset + len(data), hi) - offset
            if r <= left:
                continue
            counts["Literal"] += r - left
            while left < r:
                if source[left] != data[left]:
                    counts["abweichend"] += 1
                    left += 1
                    continue
                end = left + 1
                while end < r and source[end] == data[end]:
                    end += 1
                record(plan, offset + left, other + left, end - left, loc, loc0)
                counts["identisch"] += end - left
                left = end
    log("PNG-Differenzen", dict(delta), "| Literalbereiche", dict(counts))
    need(
        counts["Literal"] == counts["abweichend"] + counts["identisch"],
        "Metadaten abweichend",
    )
    need(
        sum(r - left for parts in plan.values() for left, r, _ in parts)
        == counts["identisch"],
        "Lücke in Zuordnung",
    )
    return plan


def pictures(raw):
    result = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as f:
        for i in f.infolist():
            if not i.filename.lower().endswith((".png", ".webp", ".jpg", ".jpeg")):
                continue
            a = i.header_offset
            start = a + 30 + sum(struct.unpack_from("<HH", raw, a + 26))
            payload = raw[start : start + i.compress_size]
            need(i.filename not in result, "Bildname doppelt")
            result[i.filename] = (start, payload, sha(f.read(i)))
    need(result, "Keine Bilder")
    return result


def linkmap(ext, order, size):
    loc = [None] * ((size + 4095) // 4096)
    for logical, physical, n in ext:
        need(logical % 4096 == physical % 4096 == 0, "Blockformat")
        for at in range(0, n, 4096):
            loc[(logical + at) // 4096] = order.get((physical + at) // 4096)
    return loc


def record(plan, dst, src, n, target, base):
    while n:
        step = min(n, 4096 - dst % 4096, 4096 - src % 4096)
        ti = target[dst // 4096]
        bi = base[src // 4096]
        if ti is not None and bi is not None:
            plan[ti].append((dst % 4096, dst % 4096 + step, bi * 4096 + src % 4096))
        dst += step
        src += step
        n -= step


def replace_frame(raw, block, amount, plan, b):
    i = 0
    packed = bytearray()
    used = 0
    for j in range(0, amount, 4096):
        idx = block + j // 4096
        start = i
        code = struct.unpack_from("<I", raw, i)[0]
        i += 4
        refs = []
        if code == z.SPECIAL:
            data = io.BytesIO()
            i, refs = z.restore_partial(raw, i, b, 4096, data, None)
            payload = data.getvalue()
        elif code == 0:
            payload = raw[i : i + 4096]
            i += 4096
        else:
            need(idx not in plan, "Quellblock bereits referenziert")
        if idx in plan:
            for lo, hi, at in plan[idx]:
                need(payload[lo:hi] == b[at : at + hi - lo], "Abweichende Bildreferenz")
                refs.append((lo, hi, at))
                used += hi - lo
            refs.sort()
            end = 0
            for lo, hi, _ in refs:
                need(end <= lo < hi <= 4096, "Überlappende Referenz")
                end = hi
            z.partial(packed, payload, refs)
        else:
            packed.extend(raw[start:i])
    need(i == len(raw), "Frameende")
    return packed, used


def rewrite(patch, candidate, begin, n, plan, base):
    need(n % 4096 == 0, "Blockgröße")
    with patch.open("rb") as f, candidate.open("xb") as out, z.mapped(base) as b:
        for pos in range(0, begin, z.FRAME):
            out.write(z.read(f, min(z.FRAME, begin - pos)))
        used = 0
        for pos in range(0, n, z.FRAME):
            raw = z.frame(f, 2 * z.FRAME)
            data, num = replace_frame(raw, pos // 4096, min(n - pos, z.FRAME), plan, b)
            z.append_frame(out, data)
            used += num
        shutil.copyfileobj(f, out)
        need(
            used == sum(r - left for parts in plan.values() for left, r, _ in parts),
            "Bildanteil unvollständig",
        )


def animation(old, tf, tmp, patch, candidate, log, br, device, out):
    dbg = shutil.which("debugfs") or next(
        (
            str(x)
            for x in (
                Path("/usr/sbin/debugfs"),
                Path("/sbin/debugfs"),
                z.BIN / "debugfs",
            )
            if x.is_file()
        ),
        None,
    )
    need(dbg, "debugfs fehlt")
    base = z.unpack(br, old, "product", tmp, "base")
    img0 = tmp / "old.img"
    order0 = z.materialize(old, base, img0, "product")
    need(z.identify(img0) == ("ext", 4096), "Nightly product-Format")
    oldzip = sp.run(
        [dbg, "-R", "cat /" + ANIM, str(img0)], capture_output=True, check=True
    ).stdout
    ext0, h = z.extmap(
        dbg,
        img0,
        ANIM,
        4096,
        SimpleNamespace(file_size=len(oldzip), CRC=zlib.crc32(oldzip)),
        logical_ranges=True,
    )
    need(ext0 and h == sha(oldzip), "Nightly-Bootanimation")
    loc0 = linkmap(ext0, order0, len(oldzip))
    img0.unlink()
    with patch.open("rb") as f:
        masks, order, img, begin, n = masks_for_product(f, base, tmp)
    info = tf.getinfo("PRODUCT/" + ANIM)
    raw = tf.read(info)
    need(z.identify(img) == ("ext", 4096), "Ziel product-Format")
    ext, h = z.extmap(dbg, img, ANIM, 4096, info, logical_ranges=True)
    need(ext and h == sha(raw), "Ziel-Bootanimation")
    loc = linkmap(ext, order, len(raw))
    intervals = list(offsets(ext, raw, img, order, masks))
    plan = analyze(oldzip, raw, intervals, loc, loc0, log)
    if plan:
        rewrite(patch, candidate, begin, n, plan, base)
    else:
        shutil.copyfile(patch, candidate)
    with candidate.open("rb") as f:
        m2, o2, img2, _, _ = masks_for_product(f, base, tmp)
    remaining = list(offsets(ext, raw, img2, o2, m2))
    result = count(raw, remaining)
    need(
        o2 == order and sum(result.values()) == sum(r - left for left, r in remaining),
        "Restprüfung fehlgeschlagen",
    )
    need(
        not analyze(oldzip, raw, remaining, loc, loc0, log),
        "Unerwartete identische Bytes",
    )
    log(
        "PNG-Rest ausschließlich tIME/tEXt einschließlich CRC. ZIP-Bereiche separat:",
        result,
    )
    paths = listed(device)
    with (out / "product-apk.tsv").open("x") as table:
        writer = csv.writer(table, delimiter="\t")
        writer.writerow(["Pfad", "proprietary-files", "Literalbytes", "Bereiche"])
        idx, texts = notices(tf.read("PRODUCT/etc/NOTICE.xml.gz"))
        for info in tf.infolist():
            if not info.filename.startswith("PRODUCT/") or not info.filename.endswith(
                ".apk"
            ):
                continue
            name = info.filename[8:]
            hit = "product/" + name in paths
            if not hit and any(texts.get(i) for i in lookup(idx, "product", name)):
                continue
            ext, h = z.extmap(dbg, img2, name, 4096, info, logical_ranges=True)
            data = tf.read(info)
            need(ext and h == sha(data), "APK-Zuordnung " + name)
            intervals = list(offsets(ext, data, img2, o2, m2))
            if not intervals:
                continue
            parts = count(data, intervals)
            if parts:
                writer.writerow(
                    [name, hit, sum(parts.values()), json.dumps(parts, sort_keys=True)]
                )
                if hit:
                    log("Proprietärer Pfad", name, parts)


A = "SYSTEM_EXT/priv-app/OpenEUICC/OpenEUICC.apk"
L = "SYSTEM_EXT/lib64/liblpac-jni.so"
RAD = "VENDOR/bin/hw/android.hardware.radio-service.samsung"
SET = "SYSTEM_EXT/priv-app/Settings/Settings.apk"


def notices(raw):
    data = gzip.decompress(raw).replace(b"\x0c", b"\n")
    root = ET.fromstring(data)
    texts = {
        x.get("contentId"): "".join(x.itertext()).strip()
        for x in root.iter("file-content")
    }
    index = {}
    for x in root.iter("file-name"):
        path = (x.text or "").strip()
        index.setdefault(path, set()).add(x.get("contentId"))
    return index, texts


def lookup(idx, part, name):
    options = {
        name,
        "/" + name,
        "/" + part + "/" + name,
        "/" + part.upper() + "/" + name,
    }
    return set().union(*(idx.get(k, set()) for k in options))


def summarize(out, tf, log, device):
    paths = listed(device)
    tables = {}
    for part in z.PARTS:
        try:
            raw = tf.read(part.upper() + "/etc/NOTICE.xml.gz")
            index, texts = notices(raw)
            tables[part] = index, texts
            (out / (part + ".NOTICE.xml.gz")).write_bytes(raw)
            missing = {v for vs in index.values() for v in vs if not texts.get(v)}
            need(index and texts and not missing, "NOTICE unvollständig " + part)
            log(part, "NOTICE Pfade", len(index), "fehlende Text-IDs", len(missing))
        except (KeyError, ValueError, OSError, ET.ParseError) as e:
            raise ValueError("NOTICE unlesbar " + part) from e
    counts = {p: [0, 0, 0, 0] for p in z.PARTS}
    with (out / "anteile.tsv").open() as f, (out / "pruefliste.tsv").open("w") as dst:
        table = csv.writer(dst, delimiter="\t")
        table.writerow(
            [
                "Partition",
                "Datei",
                "Literalbytes physisch",
                "NOTICE-IDs",
                "SHA256 target_files",
                "proprietary-files",
            ]
        )
        for p, name, n, hit in csv.reader(f, delimiter="\t"):
            z.need(n.isdecimal() and hit in ("ja", "nein"), "Unvollständige Zuordnung")
            c = counts[p]
            c[0] += 1
            if hit == "ja":
                c[1] += 1
                z.need(int(n) == 0, "Extraktion überschneidet Literale")
            if not int(n):
                continue
            c[2] += 1
            idx, txt = tables.get(p, ({}, {}))
            ids = lookup(idx, p, name)
            if not any(txt.get(i) for i in ids):
                c[3] += 1
            path = p.upper() + "/" + name
            table.writerow(
                [
                    p,
                    name,
                    n,
                    ",".join(sorted(str(i) for i in ids)),
                    sha(tf.read(path)),
                    p + "/" + name in paths,
                ]
            )
            if path in (
                A,
                L,
                RAD,
                SET,
                "VENDOR/etc/recovery.img",
                "SYSTEM_EXT/app/SamsungDoze/SamsungDoze.apk",
            ):
                text = " ".join(txt.get(i, "") for i in ids).lower()
                text = " ".join(text.split())
                terms = [
                    s
                    for s in [
                        "apache license",
                        "gnu general public license",
                        "gnu lesser general public license",
                        "gnu affero",
                        "dave gamble",
                        "lpac",
                        "lineageos",
                    ]
                    if s in text
                ]
                log(name.split("/")[-1], n, "Bytes | Textsignale", terms or "keine")
    for p, (total, hits, n, missing) in counts.items():
        log(
            p,
            "Dateien",
            total,
            "Extraktion",
            hits,
            "mit Literalen",
            n,
            "davon ohne direkten NOTICE-Text",
            missing,
        )
    need(all(v[0] for v in counts.values()), "Inventar unvollständig")
    if z.TARGET_HASH == z.HYBRID_HASH:
        z.need(
            {p: v[:2] for p, v in counts.items()}
            == dict(
                product=[481, 0],
                system=[2815, 0],
                system_ext=[4107, 2],
                vendor=[1086, 271],
            ),
            "Inventar weicht von Referenz ab",
        )
    log(
        "Direkte Pfadtreffer sind Indizien. Sammelhinweise und andere Pfadformen separat prüfen."
    )
