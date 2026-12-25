#!/usr/bin/env python3
"""The monitor's full output as version 0.11.0 printed it, on invented inputs and a Ledger holding
readings only. Recorded before the reserve was added; never re-record it to fit new code."""
import io, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, HERE)
import risk  # noqa: E402
from subset import assert_kept  # noqa: E402

with open(os.path.join(HERE, "pinned_0_11.json")) as f:
    PINNED = json.load(f)


class TestPinnedOutput(unittest.TestCase):

    def test_every_recorded_field_is_unchanged(self):
        for name, s in PINNED["scenarios"].items():
            with self.subTest(name):
                d = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, d)
                cfg, led = os.path.join(d, "cfg.json"), os.path.join(d, "ledger.jsonl")
                with open(cfg, "w") as f:
                    json.dump(PINNED["config"], f)
                with open(led, "w") as f:
                    f.write("".join(json.dumps(e) + "\n" for e in s["history"]))
                out = io.StringIO()
                risk.main(["--config", cfg, "--ledger", led] + s["argv"],
                          stdin=io.StringIO(json.dumps(s["payload"])), stdout=out)
                assert_kept(self, s["expected"], json.loads(out.getvalue()))
                with open(led) as f:
                    written = [json.loads(line) for line in f]
                # the Ledger line format is part of the behaviour: compared exactly
                self.assertEqual(written, s["ledger_after"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
