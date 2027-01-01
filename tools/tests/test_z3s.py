# SPDX-License-Identifier: Apache-2.0
"""Offline regression tests. No device, signed ROM or build directory required."""

import importlib.util
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

# Resolve the sibling file even if another installed package is named tools.
spec = importlib.util.spec_from_file_location("z3s_local", Path(__file__).resolve().parents[1] / "z3s.py")
z = importlib.util.module_from_spec(spec)
spec.loader.exec_module(z)


class TestZ3s(unittest.TestCase):
    def test_hash_order_and_padding(self):
        salt = b"test"
        blocks = [bytes([i]) * 4096 for i in range(129)]
        h = lambda data: hashlib.sha256(salt + data).digest()
        leaves = b"".join(map(h, blocks)).ljust(8192, b"\0")
        top = (h(leaves[:4096]) + h(leaves[4096:])).ljust(4096, b"\0")
        self.assertEqual(z.make_tree(b"".join(blocks), 129 * 4096, "sha256", salt), top + leaves)

    def test_v6_partial_block(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "base"
            data = b"a" * 4096
            base.write_bytes(data)
            buf = bytearray()
            z.partial(buf, data, [(5, 42, 10)])
            stream = io.BytesIO()
            z.append_frame(stream, buf)
            stream.seek(0)
            out = Path(td) / "restored"
            masks = z.decode(base, stream, out, 4096, None, set())
            self.assertEqual(out.read_bytes(), data)
            self.assertEqual(z.weight(masks[0]), 4096 - 37)

    def test_truncated_frame(self):
        buf = io.BytesIO()
        z.append_frame(buf, b"x" * 4096)
        with self.assertRaises(ValueError):
            z.frame(io.BytesIO(buf.getvalue()[:-1]), z.FRAME)

    def test_unrelated_tree_reference(self):
        with tempfile.TemporaryDirectory() as td:
            data = Path(td) / "data"
            data.write_bytes(b"X" * 4096)
            with patch.object(z, "materialize", return_value={}), patch.object(
                z, "tree_blocks", return_value={0: bytes(4096)}
            ):
                with self.assertRaises(ValueError):
                    z.complete_tree(data, "vendor", {}, set([1]))
            self.assertEqual(data.read_bytes(), b"X" * 4096)

    def test_large_sparse_partition(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "data").write_bytes(b"A" * 4096 + b"B" * 4096)
            with zipfile.ZipFile(io.BytesIO(), "w") as archive:
                archive.writestr("system.transfer.list", "4\n2\n0\n0\nnew 4,300000,300001,0,1\n")
                self.assertEqual(
                    z.materialize(archive, d / "data", d / "img", "system"), {300000: 0, 0: 1}
                )
            with (d / "img").open("rb") as f:
                self.assertEqual(f.read(4096), b"B" * 4096)
                f.seek(300000 * 4096)
                self.assertEqual(f.read(4096), b"A" * 4096)

    def test_no_flash_commands(self):
        responses = [
            "z3s",
            "1798464222",
            "feature:android.hardware.telephony.euicc",
            "package:/system_ext/priv-app/OpenEUICC/OpenEUICC.apk",
            "im.angry.openeuicc/.Service",
        ]
        with patch.object(z.shutil, "which", return_value="adb"), patch.object(
            z.sp, "check_output", side_effect=responses
        ) as adb:
            with patch.object(z, "say"):
                z.device()
            self.assertEqual(
                [x.args[0][:3] for x in adb.call_args_list],
                [["adb", "shell", cmd] for cmd in ("getprop", "getprop", "pm", "pm", "cmd")],
            )


class PortableTests(unittest.TestCase):
    def test_pinned_source(self):
        self.assertEqual(z.digest(z.BROTLI_ARCHIVE), z.BROTLI_SHA256)

    def test_encoder_selection(self):
        with patch.object(z.sp, "run") as run:
            for mode in (True, False):
                z.codec(("decode", "encode"), "in", "out", mode)
            self.assertEqual([x.args[0][:2] for x in run.call_args_list],
                             [["decode", "--decompress"], ["encode", "--quality=6"]])

    def test_no_android_fallback(self):
        with patch.object(z, "SYSTEM_ONLY", True), patch.object(z.os, "access", return_value=False) as access:
            with self.assertRaises(ValueError):
                z.tool("dump.erofs")
            access.assert_called_once_with("/usr/bin/dump.erofs", z.os.X_OK)

    def test_bad_source_stops_before_build(self):
        with patch.object(z, "BROTLI_SHA256", "0"*64), patch.object(z.shutil, "which", return_value="cc"), patch.object(z.sp, "run") as run:
            with self.assertRaisesRegex(ValueError, "Quellarchiv"):
                z.compile_encoder(Path("."))
            run.assert_not_called()


class PairTests(unittest.TestCase):
    def setUp(self):
        import struct
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.target = self.root / "lineage-24.0-20270102-UNOFFICIAL-z3s-signed.zip"
        header = bytearray(2048)
        header[:8] = b"ANDROID!"
        struct.pack_into("<I", header, 8, 3)
        struct.pack_into("<I", header, 36, 2048)
        self.image = bytes(header) + b"abc"
        self.write_ota()

    def write_ota(self, extra="", boot=None):
        with zipfile.ZipFile(self.target, "w") as f:
            f.writestr(z.META, "pre-device=z3s\nota-type=BLOCK\npost-build-incremental=1798890000\n"+extra)
            for p in z.PARTS:
                f.writestr(p+".new.dat.br", b"x")
                f.writestr(p+".transfer.list", b"x")
            f.writestr("boot.img", boot or self.image)
            f.writestr("recovery.img", self.image)
            f.writestr("vbmeta.img", b"vbmeta")

    def profile(self):
        return z.create_profile(self.target, "b"*64, z.digest(self.target))

    def test_hash_binding(self):
        import json
        d = self.profile()
        self.assertEqual(d["kernel"], hashlib.sha256(b"abc").hexdigest())
        d["patch"] = "a"*64
        p = self.root/"pair.json"
        p.write_text(json.dumps(d))
        h = z.digest(p)
        self.assertEqual(z.read_profile(p,h), d)
        p.write_text(json.dumps(dict(d, patch="c"*64)))
        with self.assertRaises(ValueError):
            z.read_profile(p,h)
        with self.assertRaises(ValueError):
            z.create_profile(self.target, "a"*64, "c"*64)

    def test_metadata(self):
        for extra in ("ota-wipe=yes", "ota-downgrade=yes", "pre-build=x", "pre-device=other"):
            self.write_ota(extra)
            with self.assertRaises(ValueError):
                self.profile()

    def test_bad_kernel(self):
        self.write_ota(boot=self.image[:-1]+b"z")
        with self.assertRaises(ValueError):
            self.profile()

    def test_pins_and_names(self):
        d = self.profile()
        for change in (dict(name="../file.zip"), dict(build=z.HYBRID, name=z.HYBRID_NAME),
                       dict(build="1798464222"), dict(target="bad")):
            with self.assertRaises(ValueError):
                z.validate_profile(dict(d, **change))

    def test_vendor(self):
        with self.assertRaises(ValueError):
            z.vendor_counts(270, 10, 8, 0)
        with patch.object(z, "DYNAMIC", True):
            z.vendor_counts(270, 10, 8, 0)
            for case in [(0,0,0,0), (270, 10, 8, 1), (270, 10, 0, 0)]:
                with self.assertRaises(ValueError):
                    z.vendor_counts(*case)

    def test_export(self):
        d = self.profile()
        with patch.multiple(z, BUILD_ID=d["build"], TARGET_HASH=d["target"],
                            REC_HASH=d["recovery"], VB_HASH=d["vbmeta"], DST=d["name"]):
            result = self.root/"output"
            result.mkdir()
            z.export_files(self.target, result)
            self.assertEqual(z.digest(result/d["name"]), d["target"])
            self.assertIn(d["build"], (result/"TEST.txt").read_text())


if __name__ == "__main__":
    unittest.main()
