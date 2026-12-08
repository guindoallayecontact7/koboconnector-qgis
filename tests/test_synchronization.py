import unittest

import fakes  # noqa: F401  (chemin d'import)

from koboconnector.core import synchronization as S
from koboconnector.core.import_engine import norm_value


def st(fid, kid, rh, lh, cur):
    return S.LocalState(fid, kid, rh, lh, cur)


class SyncTests(unittest.TestCase):
    def test_plan(self):
        remote = {1: "r1", 2: "r2-new", 3: "r3", 4: "r4-new", 6: "r6"}
        local = [st(10, 1, "r1", "l1", "l1"),        # inchangé
                 st(11, 2, "r2", "l2", "l2"),        # modifié côté Kobo
                 st(12, 3, "r3", "l3", "l3-edit"),   # modifié dans QGIS
                 st(13, 4, "r4", "l4", "l4-edit"),   # modifié des deux côtés
                 st(14, 5, "r5", "l5", "l5"),        # disparu du serveur
                 st(15, 1, "r1", "l1", "l1")]        # doublon local
        p = S.make_plan(remote, local)
        self.assertEqual(p.unchanged, [1])
        self.assertEqual(p.remote_changed, [2])
        self.assertEqual(p.local_changed, [3])
        self.assertEqual(p.conflicts, [4])
        self.assertEqual(p.deleted_remote, [5])
        self.assertEqual(p.new, [6])
        self.assertEqual(p.duplicates_local, [1])
        self.assertTrue(p.has_changes)

    def test_resolve_defaults_are_safe(self):
        p = S.SyncPlan(new=[6], remote_changed=[2], local_changed=[3], conflicts=[4, 7], deleted_remote=[5])
        a = S.resolve(p, {7: S.TAKE_REMOTE})
        self.assertEqual(a["insert"], [6])
        self.assertEqual(a["update_local"], [2, 7])
        self.assertEqual(a["push"], [])            # rien n'est envoyé sans le demander
        self.assertEqual(sorted(a["keep"]), [3, 4])
        self.assertEqual(a["flag_deleted"], [5])
        a2 = S.resolve(p, {4: S.PUSH_LOCAL}, push_local_changes=True)
        self.assertEqual(sorted(a2["push"]), [3, 4])

    def test_scheduled_only_inserts(self):
        p = S.SyncPlan(new=[6], remote_changed=[2], conflicts=[4])
        a = S.scheduled_actions(p)
        self.assertEqual(a["insert"], [6])
        self.assertEqual(sorted(a["pending"]), [2, 4])

    def test_changed_values(self):
        out = S.changed_values({"menages": 5, "nom": "A"}, {"menages": "4", "nom": "A"},
                               {"menages": "infos/menages", "nom": "nom_site"}, norm_value)
        self.assertEqual(out, {"infos/menages": "5"})


if __name__ == "__main__":
    unittest.main()
