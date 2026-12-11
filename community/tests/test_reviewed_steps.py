"""A supplemental public step chain must belong to exactly the comparison it is shown with."""

import hashlib
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from sitebuild import beforeafter, lastrun


@unittest.skipUnless(importlib.util.find_spec("sentier_diagnostics"), "requires the site renderer")
class TaggedStepMeasurements(unittest.TestCase):
    def setUp(self):
        config = json.loads((ROOT / "site/config.json").read_text())["verified_build"]
        self.snapshot = config["step_diagnostics"]["snapshot"]
        data = json.loads((ROOT / self.snapshot).read_text())
        self.pair = {"items": {"compared": data["items_count"]["all"]},
                     "indicators": [{"id": i["id"]} for i in data["indicators"]],
                     "moved": [{"id": i["id"]} for i in data["items"]]}
        self.site = SimpleNamespace(root=ROOT, config={})

    def settings(self, steps):
        self.site.config = {"verified_build": {"tag": "patched-test", "step_diagnostics": steps} if steps else None}

    def add(self, pair, matching=True):
        canonical = json.dumps(pair, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        settings = {"snapshot": self.snapshot, "comparison_sha256": hashlib.sha256(canonical).hexdigest()}
        record = {"before_after": pair}
        self.settings(settings if matching else None)
        lastrun.add_reviewed_steps(self.site, record)
        return record

    def test_reviewed_steps_and_rows_match_the_measured_endpoints(self):
        data = self.add(self.pair)["diagnostics"]
        self.assertEqual(len(data["steps"]) + 1, len(data["states"]))
        self.assertTrue(all(s["link"].startswith("https://") for s in data["steps"]))
        self.assertEqual({i["id"] for i in data["items"]}, {i["id"] for i in self.pair["moved"]})
        self.assertNotIn("diagnostics", self.add(self.pair, matching=False))

    def test_changing_the_published_example_list_cannot_expose_different_rows(self):
        with self.assertRaisesRegex(ValueError, "do not cover"):
            self.add(self.pair | {"moved": []})

    def test_an_unmatched_comparison_uses_its_own_results(self):
        settings = {"snapshot": "missing.json", "comparison_sha256": "0" * 64}
        record = {"before_after": self.pair}
        self.settings(settings)
        lastrun.add_reviewed_steps(self.site, record)
        self.assertNotIn("diagnostics", record)

    def test_a_later_build_without_a_tag_keeps_the_steps_and_says_where_they_were_measured(self):
        """The scheduled build took the steps off the site, although its numbers are the same."""
        record = self.add(self.pair)
        self.assertIn("diagnostics", record)
        self.site.last_run = record
        self.assertIn("measured on the build patched-test", beforeafter.measured_on(self.site, self.pair))
        self.site.last_run = record | {"tagged": True, "summary": {"tag": "patched-test"}}
        self.assertEqual(beforeafter.measured_on(self.site, self.pair), "")
        self.assertEqual(beforeafter.measured_on(self.site, self.pair | {"items": {"compared": 1}}), "")
