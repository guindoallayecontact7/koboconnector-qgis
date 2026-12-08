"""Page Connexion : comptes KoboToolbox, test et connexion."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
                                 QListWidgetItem, QMessageBox, QVBoxLayout, QWidget)

from ..core import servers
from ..core.asset_manager import AssetSummary
from ..core.security import mask_token
from ..utils.i18n import error_text, tr
from ..workers.tasks import run_task
from .widgets import Banner, ProgressPanel, button, hint, section


class ConnectionPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._editing_id = None
        self._task = None
        root = QHBoxLayout(self)
        root.setSpacing(18)

        # --- comptes
        left = QVBoxLayout()
        left.addWidget(section(tr("conn.accounts")))
        self.list = QListWidget()
        self.list.setMinimumWidth(220)
        self.list.currentItemChanged.connect(self._on_select)
        left.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addWidget(button(tr("conn.new"), "", self._new, "add"))
        self.del_btn = button(tr("conn.delete"), "danger", self._delete)
        row.addWidget(self.del_btn)
        left.addLayout(row)
        root.addLayout(left, 1)

        # --- formulaire
        right = QVBoxLayout()
        right.addWidget(section(tr("conn.title")))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.name = QLineEdit()
        self.server = QComboBox()
        for p in servers.PRESETS:
            self.server.addItem(p.label, p.key)
        self.server.addItem(tr("conn.custom"), servers.CUSTOM)
        self.server.currentIndexChanged.connect(self._on_server)
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://kf.mon-serveur.org")
        self.kc_url = QLineEdit()
        self.kc_url.setToolTip(tr("conn.kc_hint"))
        self.url.editingFinished.connect(self._guess_kc)
        tok_row = QHBoxLayout()
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setPlaceholderText("••••••••••••••••••••••••••••••••••••••••")
        self.show_tok = QCheckBox(tr("conn.show"))
        self.show_tok.toggled.connect(lambda on: self.token.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        tok_row.addWidget(self.token, 1)
        tok_row.addWidget(self.show_tok)
        self.remember = QCheckBox(tr("conn.remember"))
        self.remember.setChecked(True)
        self.remember.setToolTip(tr("conn.remember_hint"))
        form.addRow(tr("conn.name"), self.name)
        form.addRow(tr("conn.server"), self.server)
        form.addRow(tr("conn.url"), self.url)
        form.addRow(tr("conn.kc_url"), self.kc_url)
        form.addRow(tr("conn.token"), tok_row)
        self.token_hint = hint(tr("conn.token_hint"))
        form.addRow("", self.token_hint)
        form.addRow("", self.remember)
        form.addRow("", hint(tr("conn.remember_hint")))
        right.addLayout(form)

        btns = QHBoxLayout()
        self.test_btn = button(tr("conn.test"), "secondary", self._test)
        self.connect_btn = button(tr("conn.connect"), "primary", self._connect)
        self.disc_btn = button(tr("conn.disconnect"), "", self._disconnect)
        btns.addWidget(self.test_btn)
        btns.addWidget(self.connect_btn)
        btns.addWidget(self.disc_btn)
        btns.addStretch(1)
        right.addLayout(btns)
        self.progress = ProgressPanel()
        self.progress.cancel_requested.connect(self._cancel)
        right.addWidget(self.progress)
        self.banner = Banner()
        right.addWidget(self.banner)
        right.addStretch(1)
        root.addLayout(right, 2)

        self.reload()
        ctx.connection_changed.connect(self._refresh_state)

    # ----------------------------------------------------------------- comptes
    def reload(self):
        self.list.blockSignals(True)
        self.list.clear()
        active = self.ctx.accounts.active()
        sel = None
        for acc in self.ctx.accounts.accounts():
            it = QListWidgetItem(f"{acc.name}\n{acc.server_url}")
            it.setData(Qt.ItemDataRole.UserRole, acc.id)
            self.list.addItem(it)
            if active and acc.id == active.id:
                sel = it
        self.list.blockSignals(False)
        if sel:
            self.list.setCurrentItem(sel)
        elif self.list.count() == 0:
            self._new()
        self._refresh_state()

    def _on_select(self, cur, _prev=None):
        if cur is None:
            return
        acc = self.ctx.accounts.get(cur.data(Qt.ItemDataRole.UserRole))
        if acc is None:
            return
        self._editing_id = acc.id
        self.name.setText(acc.name)
        idx = self.server.findData(acc.server_key)
        self.server.setCurrentIndex(idx if idx >= 0 else self.server.findData(servers.CUSTOM))
        self.url.setText(acc.server_url)
        self.kc_url.setText(acc.kc_url or servers.guess_kc_url(acc.server_url))
        self.token.clear()
        self.remember.setChecked(acc.remember)
        has = self.ctx.accounts.has_token(acc)
        if has:
            masked = mask_token(self.ctx.accounts.token(acc) or "")
            self.token_hint.setText(tr("conn.token_saved", masked=masked))
        else:
            self.token_hint.setText(tr("conn.token_hint"))
        self.banner.clear_message()
        self._refresh_state()

    def _new(self):
        self.list.clearSelection()
        self._editing_id = None
        self.name.clear()
        self.server.setCurrentIndex(0)
        self._on_server()
        self.token.clear()
        self.remember.setChecked(True)
        self.token_hint.setText(tr("conn.token_hint"))
        self.name.setFocus()

    def _on_server(self, *_):
        key = self.server.currentData()
        p = servers.preset(key)
        self.url.setReadOnly(p is not None)
        if p is not None:
            self.url.setText(p.kpi_url)
            self.kc_url.setText(p.kc_url)
        elif self.url.text().startswith("https://kf.kobotoolbox.org") or self.url.text().startswith("https://eu."):
            self.url.clear()
            self.kc_url.clear()

    def _guess_kc(self):
        if self.server.currentData() == servers.CUSTOM and self.url.text().strip():
            try:
                self.kc_url.setText(servers.guess_kc_url(servers.normalize_url(self.url.text())))
            except Exception:  # adresse encore incomplète pendant la saisie
                return

    def _delete(self):
        if not self._editing_id:
            return
        acc = self.ctx.accounts.get(self._editing_id)
        if acc is None:
            return
        if QMessageBox.question(self, "KoboConnector", tr("conn.delete_confirm", name=acc.name)) != QMessageBox.StandardButton.Yes:
            return
        if self.ctx.account and self.ctx.account.id == acc.id:
            self.ctx.disconnect()
        self.ctx.accounts.delete_account(acc.id)
        self._editing_id = None
        self.reload()

    # ----------------------------------------------------------------- actions
    def _values(self):
        name = self.name.text().strip()
        if not name:
            raise ValueError(tr("conn.missing_name"))
        url = servers.normalize_url(self.url.text())
        kc = servers.normalize_url(self.kc_url.text()) if self.kc_url.text().strip() else servers.guess_kc_url(url)
        return name, self.server.currentData(), url, kc, self.token.text().strip()

    def _make_client(self):
        """Client de test à partir des champs (jeton saisi ou jeton enregistré)."""
        from ..core.api_client import KoboClient
        name, key, url, kc, token = self._values()
        if not token and self._editing_id:
            acc = self.ctx.accounts.get(self._editing_id)
            token = self.ctx.accounts.token(acc) if acc else ""
        if not token:
            raise ValueError(tr("conn.missing_token"))
        return KoboClient(url, token, kc_url=kc, timeout=self.ctx.setting("timeout"), version=self.ctx.version)

    def _run(self, work, done, message):
        self.banner.clear_message()
        self.progress.start(message, busy=True)
        self._set_busy(True)

        def ok(res):
            self.progress.finish()
            self._set_busy(False)
            done(res)

        def fail(exc):
            self.progress.finish()
            self._set_busy(False)
            self.banner.show_message(error_text(exc), "error")

        self._task = run_task(message, work, ok, fail)

    def _set_busy(self, busy):
        for w in (self.test_btn, self.connect_btn, self.disc_btn, self.del_btn):
            w.setEnabled(not busy)
        if not busy:
            self._refresh_state()

    def _cancel(self):
        if self._task:
            self._task.cancel()

    def _test(self):
        try:
            client = self._make_client()
        except Exception as exc:
            self.banner.show_message(str(exc) if isinstance(exc, ValueError) else error_text(exc), "warning")
            return

        def work(task):
            client.cancelled = task.isCanceled
            return client.test_connection()

        self._run(work, lambda info: self.banner.show_message(
            tr("conn.test_ok", user=info["username"], forms=info["form_count"]), "success"),
            tr("conn.testing", server=client.base))

    def _connect(self):
        try:
            client = self._make_client()
            name, key, url, kc, token = self._values()
        except Exception as exc:
            self.banner.show_message(str(exc) if isinstance(exc, ValueError) else error_text(exc), "warning")
            return

        def work(task):
            client.cancelled = task.isCanceled
            info = client.test_connection()
            forms = [AssetSummary.from_api(a) for a in client.list_assets()]
            return info, forms

        def done(res):
            info, forms = res
            remember = self.remember.isChecked()
            try:
                acc = self.ctx.accounts.save_account(name, key, url, token, kc_url=kc, username=info["username"],
                                                     remember=remember, account_id=self._editing_id)
            except Exception as exc:  # gestionnaire d'authentification refusé
                acc = self.ctx.accounts.save_account(name, key, url, token, kc_url=kc, username=info["username"],
                                                     remember=False, account_id=self._editing_id)
                self.ctx.message(tr("conn.auth_store_failed", detail=str(exc)), "warning", 10)
            self._editing_id = acc.id
            self.ctx.set_connected(acc, info["username"])
            self.ctx.set_forms(forms)
            self.ctx.add_history("connect", message=f"{info['username']}@{url}", counts={"forms": len(forms)})
            self.reload()
            self.banner.show_message(tr("conn.connected", user=info["username"]) + " " +
                                     tr("conn.test_ok", user=info["username"], forms=len(forms)), "success")

        self._run(work, done, tr("conn.testing", server=client.base))

    def connect_saved(self, account):
        """Connexion silencieuse au démarrage avec le compte actif enregistré."""
        try:
            client = self.ctx.new_client(account)
        except Exception:
            return

        def work(task):
            client.cancelled = task.isCanceled
            info = client.test_connection()
            return info, [AssetSummary.from_api(a) for a in client.list_assets()]

        def done(res):
            info, forms = res
            self.ctx.set_connected(account, info["username"])
            self.ctx.set_forms(forms)

        run_task("KoboConnector", work, done, lambda e: self.banner.show_message(error_text(e), "warning"))

    def _disconnect(self):
        self.ctx.disconnect()
        self.banner.show_message(tr("conn.disconnected"), "info")

    def _refresh_state(self):
        on = self.ctx.connected and self.ctx.account and self.ctx.account.id == self._editing_id
        self.disc_btn.setEnabled(bool(self.ctx.connected))
        self.del_btn.setEnabled(bool(self._editing_id))
        self.connect_btn.setText(tr("conn.connect") if not on else tr("btn.refresh"))
