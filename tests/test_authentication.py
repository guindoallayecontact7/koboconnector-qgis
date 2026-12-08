import json
import os
import tempfile
import unittest

from fakes import TOKEN

from koboconnector.core import history as H
from koboconnector.core.authentication import SETTINGS_KEY, AccountManager, DictSettings
from koboconnector.core.security import MemorySecretStore, mask_token, redact


class SecurityTests(unittest.TestCase):
    def test_mask_and_redact(self):
        self.assertTrue(mask_token(TOKEN).endswith(TOKEN[-4:]))
        self.assertNotIn(TOKEN[:10], mask_token(TOKEN))
        self.assertNotIn(TOKEN, redact(f"Authorization: Token {TOKEN}"))
        self.assertNotIn(TOKEN, redact(f"jeton={TOKEN}"))
        self.assertEqual(redact("rien à cacher"), "rien à cacher")


class AccountTests(unittest.TestCase):
    def test_token_never_in_settings(self):
        settings, store = DictSettings(), MemorySecretStore()
        am = AccountManager(settings, store)
        acc = am.save_account("Test", "global", "https://kf.kobotoolbox.org", TOKEN, username="u")
        self.assertNotIn(TOKEN, json.dumps(settings.data))
        self.assertEqual(am.token(acc), TOKEN)
        self.assertEqual(am.active().id, acc.id)

    def test_session_only(self):
        settings, store = DictSettings(), MemorySecretStore()
        am = AccountManager(settings, store)
        acc = am.save_account("Session", "eu", "https://eu.kobotoolbox.org", TOKEN, remember=False)
        self.assertTrue(acc.secret_ref.startswith("mem:"))
        self.assertEqual(store._data, {})
        # nouvelle session QGIS : le jeton n'existe plus
        am2 = AccountManager(settings, store)
        self.assertFalse(am2.has_token(am2.get(acc.id)))

    def test_delete_removes_secret(self):
        settings, store = DictSettings(), MemorySecretStore()
        am = AccountManager(settings, store)
        acc = am.save_account("A", "global", "https://kf.kobotoolbox.org", TOKEN)
        am.delete_account(acc.id)
        self.assertEqual(store._data, {})
        self.assertEqual(json.loads(settings.data[SETTINGS_KEY]), [])

    def test_update_token_reuses_ref(self):
        settings, store = DictSettings(), MemorySecretStore()
        am = AccountManager(settings, store)
        acc = am.save_account("A", "global", "https://kf.kobotoolbox.org", TOKEN)
        acc2 = am.save_account("A2", "global", "https://kf.kobotoolbox.org", "f" * 40, account_id=acc.id)
        self.assertEqual(acc.secret_ref, acc2.secret_ref)
        self.assertEqual(am.token(acc2), "f" * 40)
        self.assertEqual(len(am.accounts()), 1)


class HistoryTests(unittest.TestCase):
    def test_history_and_reports(self):
        d = tempfile.mkdtemp()
        h = H.History(d)
        h.add(H.EXPORT, form="F", layer="L", counts={"sent": 3, "failed": 1}, message=f"Token {TOKEN}")
        h.add(H.IMPORT, form="F", counts={"imported": 5})
        h.add(H.EXPORT, form="F", counts={"sent": 9}, dry_run=True)
        t = h.totals()
        self.assertEqual((t["sent"], t["imported"], t["errors"]), (3, 5, 1))
        self.assertNotIn(TOKEN, open(h.path, encoding="utf-8").read())
        csv_path = H.export_csv(h.entries(), os.path.join(d, "r.csv"))
        self.assertIn("sent", open(csv_path, encoding="utf-8-sig").readline())
        try:
            import openpyxl  # noqa: F401
        except ImportError:
            self.skipTest("openpyxl absent")
        x = H.export_xlsx(h.entries(), os.path.join(d, "r.xlsx"))
        self.assertTrue(os.path.getsize(x) > 1000)


if __name__ == "__main__":
    unittest.main()
