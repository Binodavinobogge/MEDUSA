"""Network map: data, layout and drawing, all on made-up devices (nothing is scanned)."""
import math
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ['MEDUSA_MAP'] = 'classic'   # tests run without a GPU: use the QPainter map

from core import lan_devices, network_map


def device(n, kind='Sconosciuto', **extra):
    d = {'mac': f'aa:bb:cc:00:00:{n:02x}', 'ip': f'192.168.1.{n}', 'hostname': None, 'vendor': None,
         'randomized': False, 'kind': kind, 'is_gateway': False, 'is_self': False, 'online': 1,
         'last_seen': '2026-01-01T00:00:00', 'custom_name': None, 'custom_kind': None}
    d.update(extra)
    return d


HOME = [device(1, 'Router', is_gateway=True, hostname='fritz.box'), device(2, 'PC', is_self=True),
        device(3, 'Telefono', hostname='iPhone di Anna'), device(4, 'TV', vendor='Samsung'),
        device(5, 'Telefono', online=0)]


class DataTests(unittest.TestCase):
    def test_names_and_kinds(self):
        self.assertEqual(network_map.display_name(HOME[1]), 'Questo PC')
        self.assertEqual(network_map.display_name(device(9, custom_name='Salotto', hostname='x')), 'Salotto')
        self.assertEqual(network_map.display_name(device(9, vendor='Samsung')), 'Samsung')
        self.assertEqual(network_map.display_name(device(9)), '192.168.1.9')
        self.assertEqual(network_map.effective_kind(device(9, 'TV', custom_kind='Stampante')), 'Stampante')
        self.assertEqual(network_map.effective_kind(HOME[0]), 'Router')
        self.assertTrue(network_map.is_estimated(HOME[3]))
        self.assertFalse(network_map.is_estimated(device(9, 'TV', custom_kind='TV')))
        self.assertFalse(network_map.is_estimated(HOME[0]))

    def test_load_reads_archive_and_flags_new_devices(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'detect.sqlite3'
            self.assertIsNone(network_map.load(path))
            with closing(sqlite3.connect(path)) as store:
                observed = [{k: d[k] for k in ('mac', 'ip', 'hostname', 'vendor', 'randomized', 'kind', 'is_gateway', 'is_self')}
                            for d in HOME[:3]]
                lan_devices.record_scan(store, observed, now='t1')          # baseline: no events
                newcomer = {**observed[2], 'mac': 'aa:bb:cc:00:00:99', 'ip': '192.168.1.99'}
                lan_devices.record_scan(store, observed + [newcomer], now='t2')
            data = network_map.load(path)
            self.assertEqual(len(data['devices']), 4)
            self.assertEqual(data['flagged'], {'aa:bb:cc:00:00:99'})

    def test_load_with_no_devices_table_yet(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'detect.sqlite3'
            sqlite3.connect(path).close()
            self.assertEqual(network_map.load(path), {'devices': [], 'flagged': set()})

    def test_arrange_puts_router_aside_and_groups_kinds(self):
        arranged = network_map.arrange(HOME, {HOME[3]['mac']})
        self.assertEqual(arranged['router']['mac'], HOME[0]['mac'])
        kinds = [network_map.effective_kind(n['device']) for n in arranged['nodes']]
        self.assertEqual(kinds, ['PC', 'Telefono', 'Telefono', 'TV'])  # one group after the other
        self.assertEqual(len(arranged['nodes']), 4)
        self.assertEqual([n['flagged'] for n in arranged['nodes']].count(True), 1)
        self.assertEqual(len({round(n['radius'], 2) for n in arranged['nodes']}), 1)

    def test_arrange_many_devices_uses_rings_and_keeps_online_ones(self):
        many = [device(i % 250 + 2, online=0, mac=f'aa:00:00:00:{i // 256:02x}:{i % 256:02x}') for i in range(150)]
        many.append(device(200, online=1, mac='ff:ff:ff:ff:ff:ff'))
        arranged = network_map.arrange(many)
        self.assertEqual(len(arranged['nodes']), network_map.MAX_NODES)
        self.assertEqual(arranged['hidden'], 151 - network_map.MAX_NODES)
        self.assertIn('ff:ff:ff:ff:ff:ff', [n['device']['mac'] for n in arranged['nodes']])
        self.assertGreater(len({n['radius'] for n in arranged['nodes']}), 1)
        self.assertTrue(all(0 < n['radius'] <= 1 for n in arranged['nodes']))

    def test_summary_is_written_from_the_archive(self):
        info = network_map.summarize(HOME, {HOME[3]['mac'], 'not-in-list'})
        self.assertEqual(info, {'router_ip': '192.168.1.1', 'subnet': '192.168.1.x', 'total': 5,
                                'online': 4, 'flagged': 1})
        self.assertEqual(network_map.summarize([])['router_ip'], None)
        self.assertEqual(network_map.summarize(HOME[2:])['subnet'], None)

    def test_arrange_without_devices_or_router(self):
        self.assertEqual(network_map.arrange([]), {'router': None, 'nodes': [], 'hidden': 0})
        self.assertIsNone(network_map.arrange(HOME[2:])['router'])

    def test_project_depth_and_tilt(self):
        x, y, depth = network_map.project(math.pi / 2, 1.0, 0.0, 0.5)
        self.assertAlmostEqual(x, 0, places=6)
        self.assertAlmostEqual(y, 0.5)
        self.assertAlmostEqual(depth, 1.0)                       # straight "in front"
        self.assertAlmostEqual(network_map.project(-math.pi / 2, 1.0, 0.0, 0.5)[2], -1.0)
        self.assertAlmostEqual(network_map.project(0.0, 0.5, math.pi, 0.5)[0], -0.5)  # yaw turns the plane


try:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QObject, QPoint, QPointF, QSettings, Qt, Signal
    from PySide6.QtTest import QTest
    from ui.network_map import NetworkMap
    from ui.widget import MedusaWidget
except ImportError:  # no Qt here: only the data tests above run
    NetworkMap = None


@unittest.skipIf(NetworkMap is None, 'PySide6 non disponibile')
class MapWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self):
        view = NetworkMap()
        view.resize(760, 480)
        view.set_data({'devices': HOME, 'flagged': {HOME[3]['mac']}})
        view.show()
        self.addCleanup(view.close)
        return view

    def test_empty_states_draw_a_message(self):
        view = NetworkMap()
        view.resize(500, 300)
        view.set_data(None)
        self.assertIn('non ancora disponibile', view.message)
        view.set_data({'devices': [], 'flagged': set()})
        self.assertIn('Nessun dispositivo', view.message)
        self.assertFalse(view.grab().isNull())

    def test_draws_and_finds_devices_by_position(self):
        view = self.make()
        items = view.placed()
        self.assertEqual(len(items), 5)  # router + 4 others
        for item in items:
            found = view.device_at(QPointF(item['x'], item['y']))
            self.assertIsNotNone(found)
        self.assertIsNone(view.device_at(QPointF(2, 2)))
        image = view.grab().toImage()
        self.assertFalse(image.isNull())
        self.assertTrue(any(image.pixelColor(x, y).alpha() for x in range(0, 760, 20) for y in range(0, 480, 20)))

    def test_click_selects_and_emits_and_empty_click_clears(self):
        view = self.make()
        seen = []
        view.device_selected.connect(seen.append)
        tv = next(i for i in view.placed() if i['device']['mac'] == HOME[3]['mac'])
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(tv['x']), int(tv['y'])))
        self.assertEqual(seen[-1]['mac'], HOME[3]['mac'])
        self.assertEqual(view.selected_device()['mac'], HOME[3]['mac'])
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(3, 3))
        self.assertEqual(seen[-1], {})
        self.assertIsNone(view.selected_device())

    def test_drag_rotates_without_selecting(self):
        view = self.make()
        seen = []
        view.device_selected.connect(seen.append)
        before = view.yaw
        QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, QPoint(300, 200))
        QTest.mouseMove(view, QPoint(340, 200))
        QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, QPoint(340, 200))
        self.assertNotEqual(view.yaw, before)
        self.assertEqual(seen, [])

    def test_keyboard_rotates(self):
        view = self.make()
        before = view.yaw
        QTest.keyClick(view, Qt.Key_Right)
        self.assertNotEqual(view.yaw, before)

    def test_timer_runs_only_while_visible_and_spins(self):
        view = self.make()
        self.assertTrue(view.timer.isActive())
        before = view.yaw
        view._advance()
        self.assertNotEqual(view.yaw, before)
        view.hide()
        self.assertFalse(view.timer.isActive())

    def test_selection_is_dropped_when_device_disappears(self):
        view = self.make()
        view.selected_mac = HOME[3]['mac']
        view.set_data({'devices': HOME[:3], 'flagged': set()})
        self.assertIsNone(view.selected_mac)

    def test_tooltip_text_is_honest_about_guesses(self):
        text = NetworkMap.describe(HOME[3])
        self.assertIn('(stima)', text)
        self.assertIn('Samsung', text)
        self.assertNotIn('(stima)', NetworkMap.describe(HOME[0]))
        self.assertIn('casuale', NetworkMap.describe(device(7, randomized=True)))

    def test_every_kind_has_a_3d_model(self):
        from PySide6.QtGui import QColor, QImage, QPainter
        from ui.map_models import MODELS, draw_model
        self.assertEqual(set(MODELS), set(lan_devices.DEVICE_KINDS))
        for kind in lan_devices.DEVICE_KINDS:
            image = QImage(120, 120, QImage.Format_ARGB32)
            image.fill(0)
            painter = QPainter(image)
            painter.translate(60, 90)
            draw_model(painter, kind, 2.0, QColor('#5cc8ff'), 0.5)
            painter.end()
            lit = sum(1 for x in range(120) for y in range(120) if image.pixelColor(x, y).alpha())
            self.assertGreater(lit, 150, kind)

    def test_unknown_kind_falls_back_to_a_model(self):
        from PySide6.QtGui import QColor, QImage, QPainter
        from ui.map_models import draw_model
        image = QImage(80, 80, QImage.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        painter.translate(40, 60)
        draw_model(painter, 'Frigorifero', 2.0, QColor('#5cc8ff'))
        painter.end()
        self.assertTrue(any(image.pixelColor(x, y).alpha() for x in range(80) for y in range(80)))


@unittest.skipIf(NetworkMap is None, 'PySide6 non disponibile')
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_map_tab_shows_archive_and_other_tabs_hide_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'detect.sqlite3'
            with closing(sqlite3.connect(path)) as store:
                observed = [{k: d[k] for k in ('mac', 'ip', 'hostname', 'vendor', 'randomized', 'kind', 'is_gateway', 'is_self')}
                            for d in HOME[:4]]
                lan_devices.record_scan(store, observed, now='t1')
            window = MedusaWidget(start_worker=False, settings=QSettings(tmp + '/s.ini', QSettings.IniFormat))
            window.network_map.database = path
            window.resize(1000, 850)
            window.show()
            try:
                window.map_tab.click()
                self.assertTrue(window.network_map.isVisible())
                self.assertEqual(len(window.network_map.map.classic.placed()), 4)
                self.assertIn('4 dispositivi noti', window.network_map.status.text())
                self.assertTrue(window.network_map.map.classic.timer.isActive())
                window.cases_tab.click()
                self.assertFalse(window.network_map.isVisible())
                self.assertFalse(window.network_map.map.classic.timer.isActive())
                window.map_tab.click()
                window.ports_tab.click()
                self.assertFalse(window.network_map.isVisible())
                window.map_tab.click()
                window.services_tab.click()
                self.assertFalse(window.network_map.isVisible())
                self.assertTrue(window.radar_section.isVisible())
            finally:
                window.close()
                window.deleteLater()
                self.app.processEvents()

    def test_missing_archive_is_explained(self):
        with tempfile.TemporaryDirectory() as tmp:
            window = MedusaWidget(start_worker=False, settings=QSettings(tmp + '/s.ini', QSettings.IniFormat))
            window.network_map.database = Path(tmp) / 'missing.sqlite3'
            window.show()
            try:
                window.network_map.collector_running = lambda db: False
                window.map_tab.click()
                self.assertIn('non in esecuzione', window.network_map.status.text())
                self.assertIn('Avvia Detect', window.network_map.map.classic.message)
                self.assertFalse(window.network_map.start_button.isHidden())
            finally:
                window.close()
                window.deleteLater()

    def test_dashboard_is_the_first_screen_with_panels_below_the_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            window = MedusaWidget(start_worker=False, settings=QSettings(tmp + '/s.ini', QSettings.IniFormat))
            window.network_map.database = Path(tmp) / 'missing.sqlite3'
            window.network_map.cases_database = Path(tmp) / 'missing.sqlite3'
            window.resize(1100, 850)
            window.show()
            self.app.processEvents()
            try:
                self.assertTrue(window.map_tab.isChecked())
                self.assertTrue(window.network_map.isVisible())
                self.assertFalse(window.radar_section.isVisible())
                self.assertFalse(window.heading.isVisible())
                dashboard = window.network_map
                self.assertGreaterEqual(dashboard.map.minimumHeight(), 360)
                # The map takes the first screen; the panels start below the visible area or at its edge.
                self.assertGreater(dashboard.device_panel.mapTo(dashboard, QPoint(0, 0)).y(), dashboard.map.y() + dashboard.map.minimumHeight() - 1)
                window.apply_network_snapshot({'ports': {}, 'connections': 7, 'download_bps': 2048, 'upload_bps': 0})
                self.assertIn('Connessioni attive: 7', dashboard.activity_panel.text.text())
                window.services_tab.click()
                self.assertTrue(window.heading.isVisible())
            finally:
                window.close()
                window.deleteLater()
                self.app.processEvents()

    def test_start_button_starts_the_collector_and_waiting_state_is_explained(self):
        with tempfile.TemporaryDirectory() as tmp:
            window = MedusaWidget(start_worker=False, settings=QSettings(tmp + '/s.ini', QSettings.IniFormat))
            dashboard = window.network_map
            dashboard.database = Path(tmp) / 'detect.sqlite3'
            started = []
            state = {'running': False}
            dashboard.collector_running = lambda db: state['running']
            dashboard.collector_start = lambda db: started.append(db)
            window.show()
            try:
                dashboard.refresh()
                dashboard.start_button.click()
                self.assertEqual(started, [dashboard.database])
                self.assertIn('in avvio', dashboard.status.text())
                state['running'] = True
                dashboard.refresh()
                self.assertTrue(dashboard.start_button.isHidden())
                self.assertIn('in attesa della prima scansione', dashboard.status.text())
                self.assertIn('sta cercando', dashboard.map.classic.message)
            finally:
                window.close()
                window.deleteLater()
                self.app.processEvents()

    def test_failed_start_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            window = MedusaWidget(start_worker=False, settings=QSettings(tmp + '/s.ini', QSettings.IniFormat))
            dashboard = window.network_map
            dashboard.database = Path(tmp) / 'detect.sqlite3'
            dashboard.collector_running = lambda db: False

            def refuse(db):
                raise OSError('accesso negato')
            dashboard.collector_start = refuse
            try:
                dashboard.start_detect()
                self.assertIn('accesso negato', dashboard.status.text())
                self.assertTrue(dashboard.start_button.isEnabled())
            finally:
                window.close()
                window.deleteLater()
                self.app.processEvents()


if __name__ == '__main__':
    unittest.main()


class ScenePayloadTests(unittest.TestCase):
    def test_payload_is_plain_json(self):
        import json
        payload = network_map.scene_payload({'devices': HOME, 'flagged': {HOME[3]['mac']}})
        again = json.loads(json.dumps(payload))
        self.assertEqual(again['router']['kind'], 'Router')
        self.assertEqual(len(again['nodes']), len(HOME) - 1)
        self.assertEqual(sum(1 for n in again['nodes'] if n['flagged']), 1)
        self.assertEqual(again['info']['total'], len(HOME))

    def test_rooms_are_guessed_from_the_kind_and_spread(self):
        rooms = network_map.assign_rooms(['TV', 'PC', 'TV', 'Sconosciuto', 'PC', 'Stampante', 'Boh'])
        self.assertEqual(rooms, ['Soggiorno', 'Studio', 'Camera', 'Ingresso', 'Camera', 'Studio', 'Ingresso'])
        self.assertTrue(set(rooms) <= set(network_map.ROOMS))

    def test_payload_has_a_room_for_every_device(self):
        payload = network_map.scene_payload({'devices': HOME, 'flagged': set()})
        self.assertEqual(payload['router']['room'], 'Soggiorno')
        self.assertTrue(all(n['room'] in network_map.ROOMS for n in payload['nodes']))

    def test_payload_without_router(self):
        payload = network_map.scene_payload({'devices': HOME[1:], 'flagged': set()})
        self.assertIsNone(payload['router'])


@unittest.skipIf(NetworkMap is None, 'PySide6 non disponibile')
class MapViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_backend_choice(self):
        from ui.map_view import choose_backend
        self.assertEqual(choose_backend({}, True), 'web')
        self.assertEqual(choose_backend({'MEDUSA_MAP': 'classic'}, True), 'classic')
        self.assertEqual(choose_backend({}, False), 'classic')

    def test_forced_classic_view_keeps_working(self):
        from ui.map_view import MapView
        view = MapView()
        self.addCleanup(view.close)
        self.assertIsNone(view.web)
        view.set_data({'devices': HOME, 'flagged': set()})
        self.assertEqual(len(view.classic.arrangement['nodes']), len(HOME) - 1)
        view.set_message('ciao')
        self.assertEqual(view.classic.message, 'ciao')
        self.assertIsNone(view.selected_device())

    def test_failure_falls_back_to_classic(self):
        from ui.map_view import MapView
        view = MapView()
        self.addCleanup(view.close)

        class Fake(QObject):
            device_selected = Signal(dict)
            failed = Signal(str)
            def set_data(self, data): pass
            def set_message(self, text): pass
        view.web = Fake()
        view.web.failed.connect(view._fall_back)
        view.set_data({'devices': HOME, 'flagged': set()})
        view.web.failed.emit('prova')
        self.assertIsNone(view.web)
        self.assertEqual(view.fallback_reason, 'prova')
        self.assertIs(view.active, view.classic)

    def test_console_lines_are_parsed(self):
        from ui.map_web import parse_event
        self.assertEqual(parse_event('MEDUSA:select:aa:bb:cc'), ('select', 'aa:bb:cc'))
        self.assertEqual(parse_event('MEDUSA:ready:'), ('ready', ''))
        self.assertIsNone(parse_event('GPU stall'))
