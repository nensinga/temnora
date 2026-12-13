import subprocess
import sys
import unittest
from pathlib import Path

import recall
import temnora


class EntryPointTest(unittest.TestCase):
    def test_original_api_uses_the_same_types(self):
        for name in temnora.__all__:
            self.assertIs(getattr(temnora, name), getattr(recall, name))

    def test_both_commands_replay_the_same_example(self):
        def run(module):
            return subprocess.check_output(
                [sys.executable, "-m", module, "examples/build.json"],
                cwd=Path(__file__).resolve().parents[1], text=True,
            )

        replay = run("temnora")
        self.assertIn("#builds", replay)
        self.assertEqual(replay, run("recall"))
