# SPDX-License-Identifier: Apache-2.0
import gzip
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import z3s as z
import z3s_release as release
import z3s_review as review
import z3s_sources as sources


def png(value=b"2027", payload=b"abc", key=b"date:create"):
    def block(k, v):
        return struct.pack(">I", len(v)) + k + v + struct.pack(">I", zlib.crc32(k + v))

    return (
        b"\x89PNG\r\n\x1a\n"
        + block(b"tEXt", key + b"\0" + value)
        + block(b"IDAT", payload)
        + block(b"IEND", b"")
    )


def anim(data):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("a.png", data)
    return buf.getvalue()


class Review(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def test_only_dates(self):
        self.assertTrue(review.differences(png(), png(b"2028")))
        for other in [
            png(payload=b"xyz"),
            png()[:-1] + b"x",
            png(b"2026", key=b"date:author"),
        ]:
            with self.assertRaises(ValueError):
                review.differences(png(), other)
        with self.assertRaises(ValueError):
            review.differences(png(key=b"author"), png(b"2028", key=b"author"))

    def test_cleanup_is_idempotent(self):
        a, b = anim(png()), anim(png(b"2028"))
        start, raw, _ = review.pictures(b)["a.png"]

        def plan(intervals):
            return review.analyze(a, b, intervals, [0], [0], lambda *a: None)

        self.assertTrue(plan([(start, start + len(raw))]))
        self.assertFalse(
            plan([(i, i + 1) for i in range(start, start + len(raw)) if a[i] != b[i]])
        )

    def test_frame(self):
        base = self.root / "base"
        base.write_bytes(b"a" * 8192)
        plan = {0: [(0, 123, 340)]}
        data = bytearray()
        z.partial(data, b"a" * 4096, [(3500, 4096, 0)])
        with z.mapped(base) as b:
            result, n = review.replace_frame(data, 0, 4096, plan, b)
            self.assertEqual(n, 123)
            out = io.BytesIO()
            _, refs = z.restore_partial(result, 4, b, 4096, out, None)
            self.assertEqual(out.getvalue(), b"a" * 4096)
            self.assertEqual(len(refs), 2)
            with self.assertRaises(ValueError):
                review.replace_frame(data, 0, 4096, {0: [(3499, 3501, 0)]}, b)

    def test_sparse(self):
        img = self.root / "img"
        img.write_bytes(b"a" * 4096)
        ex = [(4096, 0, 4096)]
        self.assertEqual(
            list(
                review.offsets(ex, bytes(4096) + img.read_bytes(), img, {0: 0}, {0: 7})
            ),
            [(4096, 4099)],
        )
        with self.assertRaises(ValueError):
            list(review.offsets(ex, b"b" * 8192, img, {}, {}))

    def test_notice(self):
        idx, texts = review.notices(
            gzip.compress(
                b'<licenses><file-name contentId="c">/vendor/bin/x</file-name><file-content contentId="c">Apache\x0cLicense</file-content></licenses>'
            )
        )
        self.assertEqual(review.lookup(idx, "vendor", "bin/x"), {"c"})
        self.assertEqual(texts["c"], "Apache\nLicense")

    def test_archive_failure(self):
        with self.assertRaises(ValueError):
            sources.archive(self.root, "trial", lambda t: z.need(False, "stop"))
        self.assertFalse(list(self.root.iterdir()))

    def test_pair_binding(self):
        p = self.root / ("z3s-" + z.BUILD_ID + ".z3s")
        p.write_bytes(b"patch")
        d = {
            "format": "z3s-private-1",
            "name": z.HYBRID_NAME,
            "build": z.HYBRID,
            "target": z.HYBRID_HASH,
            "base": z.BASE_HASH,
            "kernel": z.KERNEL,
            "recovery": z.REC_HASH,
            "vbmeta": z.VB_HASH,
        }
        f = self.root / "pair.json"
        f.write_text(json.dumps(dict(d, patch=z.digest(p))))
        args = SimpleNamespace(
            profile_data=d, existing=self.root, profile_sha256=z.digest(f)
        )
        self.assertEqual(release.reuse(args), p)
        p.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            release.reuse(args)

    def test_sums(self):
        p = self.root / "test.z3s"
        p.write_bytes(b"x")
        profile = self.root / "pair.json"
        profile.write_bytes(b"y")
        release.finish(self.root, p, profile, [])
        self.assertIn(z.digest(profile), (self.root / "SHA256SUMS").read_text())
