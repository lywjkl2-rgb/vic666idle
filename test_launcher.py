import os
import tempfile
import unittest
from pathlib import Path
from launcher import choose_log


class LogSelection(unittest.TestCase):
    def test_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            game = Path(temp) / "Documents" / "My Games" / "Civ"
            local = Path(temp) / "Local"
            old = game / "Logs" / "Lua.log"
            new = local / "Firaxis Games" / game.name / "Logs" / "Lua.log"
            self.assertEqual(choose_log(game, local), new)
            old.parent.mkdir(parents=True)
            old.touch()
            self.assertEqual(choose_log(game, local), old)
            new.parent.mkdir(parents=True)
            new.touch()
            for a, b, expected in [(10,20,new),(20,10,old),(20,20,new)]:
                os.utime(old, (a,a))
                os.utime(new, (b,b))
                self.assertEqual(choose_log(game, local), expected)
                self.assertEqual(choose_log(game, local / "sandbox", local), expected)
