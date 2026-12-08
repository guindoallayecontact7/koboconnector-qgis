import datetime as dt
import unittest

import fakes  # noqa: F401  (ajoute le dossier du plugin au chemin)
from koboconnector.core import quality as Q


def rec(kid, lon=-8.0, lat=12.65, acc=5.0, minutes=20.0, agent="a1"):
    start = dt.datetime(2026, 12, 1, 9, 0)
    return Q.Record(kid, agent, lon, lat, acc, start,
                    None if minutes is None else start + dt.timedelta(minutes=minutes))


class QualityTests(unittest.TestCase):
    def test_distance(self):
        # 0,001° de latitude ≈ 111 m
        self.assertAlmostEqual(Q.distance_m(-8.0, 12.65, -8.0, 12.651), 111.2, delta=0.5)
        self.assertEqual(Q.distance_m(-8.0, 12.65, -8.0, 12.65), 0.0)

    def test_duplicates_use_distance_not_grid(self):
        a = rec(1)
        b = rec(2, lat=12.65 + 8 / 111_195)     # 8 m au nord
        c = rec(3, lat=12.65 + 30 / 111_195)    # 30 m au nord
        d = rec(4, lon=None, lat=None)
        dup = Q.find_duplicates([a, b, c, d], 10)
        self.assertEqual(dup, {1: [2], 2: [1]})
        self.assertEqual(Q.find_duplicates([a, b, c], 0), {})
        # points de part et d'autre d'une limite de maille
        e = rec(5, lon=0.0, lat=-0.00004)
        f = rec(6, lon=0.0, lat=0.00004)
        self.assertEqual(Q.find_duplicates([e, f], 10), {5: [6], 6: [5]})

    def test_checks_and_agents(self):
        m = 1 / 111_195                            # 1 m de latitude en degrés
        records = [rec(1), rec(2, lat=12.65 + 100 * m, acc=35.0), rec(3, lat=12.65 + 200 * m, minutes=2, agent="a2"),
                   rec(4, lat=12.65 + 300 * m, minutes=300, agent="a2"),
                   rec(5, lon=None, lat=None, acc=None, minutes=None, agent="a2"),
                   rec(6, lon=-7.0), rec(7, lon=-7.0, lat=12.65 + 3 * m)]
        rep = Q.check(records, Q.QcSettings(), outside_ids={6})
        self.assertEqual(rep.total, 7)
        self.assertNotIn(1, rep.issues)
        self.assertIn(Q.GPS_ACCURACY, rep.issues[2])
        self.assertIn(Q.TOO_SHORT, rep.issues[3])
        self.assertIn(Q.TOO_LONG, rep.issues[4])
        self.assertEqual(rep.issues[5], [Q.GPS_MISSING])
        self.assertEqual(rep.issues[6], [Q.DUPLICATE, Q.OUTSIDE])
        self.assertEqual(rep.issues[7], [Q.DUPLICATE])
        self.assertEqual(rep.count(Q.DUPLICATE), 2)
        self.assertEqual(rep.flagged, 6)
        agents = {a.agent: a for a in rep.agents}
        self.assertEqual((agents["a1"].total, agents["a2"].total), (4, 3))
        self.assertEqual(agents["a2"].median_duration_min, 151.0)
        self.assertEqual(rep.agents[0].agent, "a1")   # trié par nombre de soumissions

    def test_controls_can_be_disabled(self):
        records = [rec(1, acc=100, minutes=1), rec(2, acc=100, minutes=1)]
        off = Q.QcSettings(max_accuracy_m=0, min_duration_min=0, max_duration_min=0, duplicate_distance_m=0)
        self.assertEqual(Q.check(records, off).issues, {})

    def test_duration_mixed_timezones(self):
        r = Q.Record(1, start=dt.datetime(2026, 12, 1, 9, 0),
                     end=dt.datetime(2026, 12, 1, 9, 30, tzinfo=dt.timezone.utc))
        self.assertEqual(r.duration_min, 30.0)

    def test_coverage_rate(self):
        self.assertEqual(Q.coverage_rate(15, 20), 75.0)
        self.assertEqual(Q.coverage_rate(3, "4"), 75.0)
        for bad in (None, 0, "", "abc", float("nan")):
            self.assertIsNone(Q.coverage_rate(3, bad))


if __name__ == "__main__":
    unittest.main()
