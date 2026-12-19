"""The "Telefono" page: explains how to see the PC from a phone and starts/stops MEDUSA Remote.

The access token is never shown on screen (so it cannot end up in a screenshot): the page only
copies it to the clipboard, and clears the clipboard after a minute if it still holds it.
"""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QFrame, QPushButton, QWidget, QLabel, QVBoxLayout, QHBoxLayout, QMessageBox

from core import remote

CLIPBOARD_SECONDS = 60

STEPS = (
    "1. Installa Tailscale (gratuito, tailscale.com) sul PC e sul telefono e accedi con lo stesso account. "
    "Crea una rete privata e cifrata tra i tuoi dispositivi: non si apre nessuna porta sul router.",
    "2. Qui sotto premi «Avvia». MEDUSA ascolta solo sull'indirizzo Tailscale del PC.",
    "3. Premi «Copia token», apri sul telefono l'indirizzo mostrato e incolla il token alla prima apertura. "
    "Il token non viene mai scritto sullo schermo.",
    "4. Dal telefono vedi CPU, memoria, traffico, dispositivi ed eventi. È solo lettura: non puoi chiudere "
    "connessioni né fermare programmi.",
)


def _label(text, name="", wrap=True):
    item = QLabel(text)
    item.setObjectName(name)
    item.setTextFormat(Qt.PlainText)
    item.setWordWrap(wrap)
    return item


class RemoteSection(QFrame):
    def __init__(self, service: remote.RemoteService | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("section")
        self.service = service or remote.RemoteService()
        self.clear_timer = QTimer(self)
        self.clear_timer.setSingleShot(True)
        self.clear_timer.timeout.connect(self._clear_clipboard)
        self._copied = None

        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 16)
        box.setSpacing(10)
        box.addWidget(_label("Controlla il tuo PC e la tua rete dal telefono, anche quando sei fuori casa.", "pageCaption"))
        for step in STEPS:
            box.addWidget(_label(step, "muted"))

        self.tailscale = _label("", "detail")
        self.state = _label("", "detail")
        box.addWidget(self.tailscale)
        box.addWidget(self.state)

        row = QWidget()
        bar = QHBoxLayout(row)
        bar.setContentsMargins(0, 0, 0, 0)
        self.toggle = QPushButton("Avvia")
        self.toggle.clicked.connect(self.toggle_service)
        self.copy_url = QPushButton("Copia indirizzo")
        self.copy_url.clicked.connect(lambda: self._copy(self.service.url()))
        self.copy_token = QPushButton("Copia token")
        self.copy_token.clicked.connect(lambda: self._copy(self.service.token(), secret=True))
        self.renew = QPushButton("Nuovo token")
        self.renew.setToolTip("Invalida il token attuale: i telefoni già collegati dovranno inserire quello nuovo.")
        self.renew.clicked.connect(self.renew_token)
        for button in (self.toggle, self.copy_url, self.copy_token, self.renew):
            bar.addWidget(button)
        bar.addStretch(1)
        box.addWidget(row)
        self.refresh()

    # -- state ---------------------------------------------------------------------------------
    def refresh(self):
        address = remote.tailscale_address()
        self.tailscale.setText("Tailscale: attivo su questo PC." if address else
                               "Tailscale: non rilevato. Installalo e accedi, poi riapri questa pagina.")
        running = self.service.running
        self.toggle.setText("Ferma" if running else "Avvia")
        self.toggle.setEnabled(running or address is not None)
        self.copy_url.setEnabled(running)
        self.copy_token.setEnabled(running)
        self.renew.setEnabled(running)
        self.state.setText(f"Attivo: {self.service.url()}" if running else "Spento.")

    def toggle_service(self):
        if self.service.running:
            self.service.stop()
        else:
            try:
                self.service.start("tailscale")
            except (RuntimeError, OSError) as error:
                QMessageBox.warning(self, "MEDUSA Remote", f"Non riesco ad avviarlo: {error}")
        self.refresh()

    def stop(self):
        """Called when the window closes: the phone page must not outlive MEDUSA."""
        self.service.stop()

    # -- clipboard -----------------------------------------------------------------------------
    def _copy(self, text, secret=False):
        if not text:
            return
        QApplication.clipboard().setText(text)
        if secret:
            self._copied = text
            self.clear_timer.start(CLIPBOARD_SECONDS * 1000)
            self.state.setText(f"Token copiato. Verrà cancellato dagli appunti tra {CLIPBOARD_SECONDS} secondi.")

    def _clear_clipboard(self):
        if self._copied and QApplication.clipboard().text() == self._copied:
            QApplication.clipboard().clear()
        self._copied = None
        self.refresh()

    def renew_token(self):
        answer = QMessageBox.question(self, "Nuovo token", "I telefoni già collegati smetteranno di funzionare "
                                      "finché non inserisci il nuovo token. Continuare?")
        if answer == QMessageBox.Yes:
            self.service.renew_token()
            self.state.setText("Token rinnovato.")
