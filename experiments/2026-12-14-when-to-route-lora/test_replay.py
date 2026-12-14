import csv
import unittest

from replay import SOURCE, clusters, load, outcome, paired_groups, pick


class ReplayTest(unittest.TestCase):
    def test_choice_uses_route_only(self):
        for route, expected in (("math", "B4"), ("med", "S-med"), ("law", "S-law")):
            self.assertEqual(pick("bypass_math", {"route": route}), expected)
        self.assertEqual(pick("law_only", {"route": "med"}), "B4")

    def test_unfinished_and_missing_answers(self):
        row = dict(thinking_B4="u")
        self.assertTrue(outcome(row, "B4", "original"))
        self.assertFalse(outcome(row, "B4", "final"))
        with self.assertRaises(ValueError):
            outcome(dict(id="missing", thinking_B4=""), "B4", "final")

    def test_shared_source_links_transitively(self):
        pairs = [dict(first=a, second=b) for a, b in ["ab", "cd", "bc", "ef"]]
        groups, n = clusters(pairs)
        self.assertEqual(n, 6)
        self.assertEqual([sorted(g) for g in groups], [[0, 1, 2], [3]])
        stats = paired_groups([True] * 4, [False] * 4, groups)
        self.assertEqual(stats["ci95"], [100, 100])

    def test_math_sensitivity(self):
        _, _, small = load()
        with (SOURCE / "math-check.csv").open() as handle:
            checks = {r["id"]: r for r in csv.DictReader(handle)}
        self.assertEqual(set(checks), {r["id"] for r in small["math"]})
        for column, count in (("v1_unfinished", 253), ("v2_unfinished", 0), ("v2_final", 221)):
            self.assertEqual(sum(int(r[column]) for r in checks.values()), count)
        for policy, mode, count in (("B4", "final", 274), ("all", "original", 217), ("all", "final", 35)):
            self.assertEqual(sum(outcome(r, policy, mode) for r in small["math"]), count)
        for short, expected in ((True, 0), (False, 53)):
            rows = [r for r in small["math"] if (int(checks[r["id"]]["reference_lines"]) == 2) == short]
            self.assertEqual(sum(outcome(r, "B4", "final") - int(checks[r["id"]]["v2_final"]) for r in rows), expected)

    def test_standalone_join(self):
        source, full, _ = load()
        requests = full["compound"]
        expected = {"math": "B4", "med": "S-med", "law": "S-law"}
        self.assertTrue(all(r["route"] == task for task in expected for r in full[task]))
        def both(row, arm):
            parts = [source[row[k]] for k in ("first", "second")]
            return all(p[arm or expected[p["task"]]] for p in parts)
        self.assertEqual(sum(both(r, None) for r in requests), 579)
        self.assertEqual(sum(both(r, "B4") for r in requests), 420)
        self.assertEqual(sum(both(r, "L14") for r in requests), 532)


if __name__ == "__main__":
    unittest.main()
