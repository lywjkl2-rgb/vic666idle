"""C07.1/C07.2: launcher upgrades of installed C06.1 Scout and C07 Journal, and v1 log repair."""
import subprocess
import tempfile
import unittest
from pathlib import Path

import journal_extract
import launcher

ROOT = Path(__file__).resolve().parent


def committed(ref, path):
    return subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT, capture_output=True,
                          check=True).stdout


class Upgrade(unittest.TestCase):
    def install_old(self, game, mod, ref):
        for p in launcher.FILES:
            p = p.replace(launcher.MOD, mod)
            dst = game / "Mods" / mod / p
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(committed(ref, f"mod/{mod}/{p}"))

    def check_upgrade(self, mod, ref, old, new):
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp)
            self.install_old(game, mod, ref)
            self.assertEqual(launcher.install(game, mod), f"{old} 백업 완료 · {new} 업데이트 완료")
            src = ROOT / "mod" / mod / "UI" / f"{mod}.lua"
            self.assertEqual((game / "Mods" / mod / "UI" / f"{mod}.lua").read_bytes(), src.read_bytes())
            self.assertTrue((game / "VIC666-backups" / old / "UI" / f"{mod}.lua").is_file())
            self.assertEqual(launcher.install(game, mod), "기존 모드 일치")

    def test_journal_c07_to_current(self):
        self.check_upgrade("VIC666Journal", "b6e5bf7", "C07", "C07.5")

    def test_journal_c071_to_c072(self):
        self.check_upgrade("VIC666Journal", "8075489", "C07.1", "C07.5")

    def test_journal_c072_to_c073(self):
        self.check_upgrade("VIC666Journal", "556adfe", "C07.2", "C07.5")

    def test_journal_c073_to_c074(self):
        self.check_upgrade("VIC666Journal", "6be6164", "C07.3", "C07.5")

    def test_journal_c074_to_c075(self):
        self.check_upgrade("VIC666Journal", "40cacc0", "C07.4", "C07.5")

    def test_scout_c061_to_current(self):
        self.check_upgrade("VIC666Scout", "b6e5bf7", "C06.1", "C06.3")

    def test_scout_c062_to_c063(self):
        self.check_upgrade("VIC666Scout", "8075489", "C06.2", "C06.3")

    def test_unknown_files_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp)
            self.install_old(game, "VIC666Journal", "b6e5bf7")
            lua = game / "Mods" / "VIC666Journal" / "UI" / "VIC666Journal.lua"
            lua.write_bytes(lua.read_bytes() + b"-- edited\n")
            with self.assertRaises(FileExistsError):
                launcher.install(game, "VIC666Journal")


class Repair(unittest.TestCase):
    def test_v1_line_restored(self):
        good = '{"v":1,"turn":14,"my_turn":true,"kind":"combat","defender":"투석병사 난마돌 청동"}'.encode()
        broken = b"".join(b"\\u%04x" % b if 0x80 <= b <= 0x9F or b == 0xAD else bytes([b]) for b in good)
        self.assertRaises(UnicodeDecodeError, broken.decode, "utf-8")
        self.assertEqual(journal_extract.repair(broken), good)
        self.assertEqual(journal_extract.repair(good), good)

    def test_escaped_text_in_valid_line_kept(self):
        line = '{"name":"a\\u009db"}'.encode()
        self.assertEqual(journal_extract.repair(line), line)


if __name__ == "__main__":
    unittest.main()
