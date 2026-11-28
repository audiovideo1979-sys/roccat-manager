"""The tray icon's rules (no Windows needed: a stand-in window and a stand-in icon)."""
import os
import sys
import threading
import time
import uuid

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'ROCCAT_Manager')
if APP not in sys.path:
    sys.path.insert(0, APP)
import tray  # noqa: E402


class FakeWindow:
    def __init__(self):
        self.calls = []

    def hide(self):
        self.calls.append('hide')

    def destroy(self):
        self.calls.append('destroy')


class FakeUi:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail
        self.says = []
        self.on_open = self.get_menu = None

    def add_icon(self, on_open, get_menu):
        if self.fail:
            raise RuntimeError('no notification area')
        self.on_open, self.get_menu = on_open, get_menu
        self.calls.append('add_icon')

    def click(self, label):
        """Click the menu row with this text (an action) or this slot number, as the real menu would."""
        for row in self.get_menu():
            if row.get('text') == label or (row['kind'] == 'slot' and row['slot'] == label):
                assert row['kind'] == 'action' or row['enabled'], 'that row is greyed out'
                return row['do']()
        raise AssertionError('no menu row %r' % (label,))

    def show_window(self):
        self.calls.append('show_window')

    def balloon(self, text):
        self.calls.append('balloon')
        self.says.append(text)

    def remove_icon(self):
        self.calls.append('remove_icon')


def started(**kw):
    window, ui = FakeWindow(), FakeUi()
    t = tray.Tray(window, ui, **kw)
    t.start()
    return t, window, ui


def test_closing_the_window_hides_it_and_keeps_the_app_running():
    t, window, ui = started()
    assert t.on_closing() is False          # False is what cancels a pywebview close
    assert window.calls == ['hide']
    assert 'remove_icon' not in ui.calls


def test_the_still_running_note_is_shown_once_per_run():
    t, window, ui = started()
    t.on_closing()
    t.on_closing()
    assert ui.calls.count('balloon') == 1


def test_the_icon_opens_the_window():
    t, window, ui = started()
    t.on_closing()
    ui.on_open()
    assert ui.calls[-1] == 'show_window'


def test_quit_removes_the_icon_and_lets_the_window_close():
    t, window, ui = started()
    ui.click('Quit').join(5)
    assert ui.calls[-1] == 'remove_icon' and window.calls == ['destroy']
    assert t.on_closing() is None           # the close that destroy() causes is not cancelled
    assert window.calls == ['destroy']      # ...and not turned into another hide


def test_quit_twice_ends_the_app_once():
    t, window, ui = started()
    first = t.quit()
    assert t.quit() is None
    first.join(5)
    assert window.calls == ['destroy'] and ui.calls.count('remove_icon') == 1


def test_quit_waits_for_a_write_to_the_mouse_to_finish():
    lock = threading.Lock()
    t, window, ui = started(mouse_lock=lock)
    lock.acquire()                          # a push is running
    worker = t.quit()
    time.sleep(0.2)
    assert window.calls == []               # still waiting
    lock.release()
    worker.join(5)
    assert window.calls == ['destroy']
    assert lock.acquire(blocking=False)     # and it gave the lock back


def test_quit_gives_up_waiting_for_a_stuck_write():
    lock = threading.Lock()
    lock.acquire()
    t, window, ui = started(mouse_lock=lock, quit_wait=0.1)
    t.quit().join(5)
    assert window.calls == ['destroy']


def test_without_a_tray_icon_closing_the_window_ends_the_app_as_before():
    window, ui, logged = FakeWindow(), FakeUi(fail=True), []
    t = tray.Tray(window, ui, log=logged.append)
    t.start()
    assert t.on_closing() is None and window.calls == []
    assert logged and 'no tray icon' in logged[0]
    t.open()                                # a second copy can still bring the window forward
    assert ui.calls == ['show_window']


def test_nothing_is_shown_before_the_window_exists():
    window, ui = FakeWindow(), FakeUi()
    t = tray.Tray(window, ui)
    t.open()
    assert ui.calls == []
    assert t.on_closing() is None


SLOTS = [{'slot': 1, 'name': 'Main Test', 'color': '#7c6af5', 'active': False},
         {'slot': 2, 'name': 'POE 2', 'color': '#7c6af5', 'active': True},
         {'slot': 3, 'name': None, 'color': None, 'active': False},
         {'slot': 4, 'name': 'WWM', 'color': '#44ff00', 'active': False},
         {'slot': 5, 'name': 'Default Profile 05', 'color': 'orange-ish', 'active': False}]


def with_slots(push, **kw):
    return started(slots=lambda: [dict(s) for s in SLOTS], push=push, **kw)


def test_the_menu_is_open_then_the_five_onboard_slots_then_quit():
    t, window, ui = with_slots(lambda slot: {'success': True})
    rows = ui.get_menu()
    assert [r['kind'] for r in rows] == ['action', 'line', 'head', 'slot', 'slot', 'slot', 'slot', 'slot', 'line', 'action']
    assert rows[0]['text'] == 'Open ROCCAT Manager' and rows[-1]['text'] == 'Quit'
    slots = [r for r in rows if r['kind'] == 'slot']
    assert [(r['slot'], r['name'], r['color']) for r in slots] == [(s['slot'], s['name'], s['color']) for s in SLOTS]
    assert [r['active'] for r in slots] == [False, True, False, False, False]     # the one the mouse is on
    assert [r['enabled'] for r in slots] == [True, True, False, True, True]       # an empty slot can't be clicked


def test_clicking_a_profile_pushes_that_slot_and_says_how_it_went():
    pushed, told = [], []

    def push(slot):
        pushed.append(slot)
        return {'success': True, 'message': 'Pushed WWM to slot 4'}
    t, window, ui = with_slots(push, on_pushed=told.append)
    ui.click(4).join(5)
    assert pushed == [4]
    assert ui.says == ['Writing slot 4 to the mouse...', 'Pushed WWM to slot 4']
    assert told == [{'success': True, 'message': 'Pushed WWM to slot 4'}]       # the open page reloads its slots
    assert t.pushing is False


def test_a_failed_push_is_reported_not_swallowed():
    t, window, ui = with_slots(lambda slot: {'success': False, 'error': 'mouse not found'})
    ui.click(1).join(5)
    assert ui.says[-1] == 'Slot 1 was NOT written: mouse not found'

    def boom(slot):
        raise OSError('drive offline')
    t, window, ui = with_slots(boom, log=lambda text: None)
    ui.click(1).join(5)
    assert ui.says[-1] == 'Slot 1 was NOT written: OSError: drive offline' and t.pushing is False


def test_no_second_push_while_one_is_writing():
    release, pushed = threading.Event(), []

    def push(slot):
        pushed.append(slot)
        release.wait(5)
        return {'success': True}
    t, window, ui = with_slots(push)
    worker = ui.click(1)
    time.sleep(0.1)
    assert [r['enabled'] for r in ui.get_menu() if r['kind'] == 'slot'] == [False] * 5    # greyed while writing
    assert t.push(2) is None
    release.set()
    worker.join(5)
    assert pushed == [1]
    assert [r['enabled'] for r in ui.get_menu() if r['kind'] == 'slot'] == [True, True, False, True, True]


def test_unreadable_profiles_leave_a_menu_that_still_opens_and_quits():
    def broken():
        raise ValueError('half-synced stored.json')
    logged = []
    t, window, ui = started(slots=broken, push=lambda slot: {'success': True}, log=logged.append)
    assert [r.get('text') for r in ui.get_menu()] == ['Open ROCCAT Manager', None, 'Quit']
    assert logged and "can't read the profiles" in logged[0]


def test_colours_come_from_the_profile_or_fall_back_to_grey():
    assert tray.rgb('#7c6af5') == (124, 106, 245)
    assert tray.rgb('orange-ish') == tray.rgb(None) == (136, 136, 136)     # free text in the file never raises


def test_start_twice_adds_one_icon():
    t, window, ui = started()
    t.start()
    assert ui.calls.count('add_icon') == 1


@pytest.mark.skipif(os.name != 'nt', reason='Windows named events')
def test_a_second_copy_asks_the_running_one_to_show_its_window():
    name = 'Local\\ROCCATManager.Test.' + uuid.uuid4().hex
    assert tray.ask_running_copy_to_show(name) is False     # nobody listening: the caller shows its message
    asked = threading.Event()
    assert tray.listen_for_show(asked.set, name)
    assert tray.ask_running_copy_to_show(name) is True
    assert asked.wait(5)
    asked.clear()
    assert tray.ask_running_copy_to_show(name) is True      # and again: the listener keeps listening
    assert asked.wait(5)


def test_the_icon_file_is_a_real_multi_size_ico_and_the_build_uses_it():
    path = os.path.join(APP, 'static', 'app.ico')
    with open(path, 'rb') as f:
        head = f.read(6)
    assert head[:4] == b'\x00\x00\x01\x00'                  # ICO header
    assert int.from_bytes(head[4:6], 'little') >= 4         # 16 px for the tray up to 256 px for Explorer
    with open(os.path.join(ROOT, 'roccat_manager.spec'), encoding='utf-8') as f:
        spec = f.read()
    assert 'icon="ROCCAT_Manager/static/app.ico"' in spec and '"tray"' in spec
