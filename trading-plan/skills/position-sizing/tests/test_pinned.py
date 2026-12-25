#!/usr/bin/env python3
"""The sizing result as version 0.11.0 returned it, on invented inputs. Recorded before the reserve
was added, with `reserve: 0` already on the input; never re-record it to fit new code."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, HERE)
import sizing  # noqa: E402
from subset import assert_kept  # noqa: E402

with open(os.path.join(HERE, "pinned_0_11.json")) as f:
    PINNED = json.load(f)


class TestPinnedOutput(unittest.TestCase):

    def test_every_recorded_field_is_unchanged(self):
        for name, c in PINNED["cases"].items():
            with self.subTest(name):
                out = sizing.size(json.loads(json.dumps(c["payload"])), PINNED["config"])
                assert_kept(self, c["expected"], out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
