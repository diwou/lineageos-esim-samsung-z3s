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


if __name__ == "__main__":
    unittest.main()
