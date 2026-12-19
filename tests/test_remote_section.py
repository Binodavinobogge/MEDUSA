"""Telefono page: the token never appears on screen, and the clipboard is cleared afterwards."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QLabel

from core import remote
from ui.remote_section import RemoteSection

app = QApplication.instance() or QApplication([])


class FakeAddress:
    family = 2
    def __init__(self, address): self.address = address


class RemoteSectionTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        service = remote.RemoteService(Path(self.dir.name) / "none.sqlite3", Path(self.dir.name) / "token")
        self.patch = mock.patch("psutil.net_if_addrs", return_value={"ts": [FakeAddress("127.0.0.1")]})
        self.section = RemoteSection(service)

    def tearDown(self):
        self.section.stop(); self.dir.cleanup()

    def texts(self):
        return " ".join(w.text() for w in self.section.findChildren(QLabel))

    def test_without_tailscale_start_is_disabled(self):
        with mock.patch("psutil.net_if_addrs", return_value={}):
            self.section.refresh()
            self.assertFalse(self.section.toggle.isEnabled())
            self.assertIn("non rilevato", self.section.tailscale.text())

    def test_token_is_copied_but_never_displayed(self):
        self.section.service.start("127.0.0.1", 0)
        self.section.service.port = self.section.service.server.server_address[1]
        self.section.refresh()
        token = self.section.service.token()
        self.section.copy_token.click()
        self.assertEqual(QApplication.clipboard().text(), token)
        self.assertNotIn(token, self.texts())
        self.section._clear_clipboard()
        self.assertNotEqual(QApplication.clipboard().text(), token)

    def test_stop_turns_the_service_off(self):
        self.section.service.start("127.0.0.1", 0)
        self.section.stop()
        self.assertFalse(self.section.service.running)


if __name__ == "__main__":
    unittest.main()
