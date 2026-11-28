"""tools/capture_swarm_dpi.py without Windows or Swarm: a stand-in for frida checks the --all switch and the
saved capture file (the owner sends that file back)."""
import importlib.util
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')


class FakeScript:
    def __init__(self, source):
        self.source, self.handler = source, None

    def on(self, kind, handler):
        self.handler = handler

    def load(self):
        self.handler({'type': 'send', 'payload': {'line': 'hooked KONE_XP_AIR.dll'}}, None)
        self.handler({'type': 'send', 'payload': {'dir': 'SEND', 'data': '06 01 47 06 05 00 00'}}, None)


class FakeSession:
    def __init__(self):
        self.scripts = []

    def create_script(self, source):
        s = FakeScript(source)
        self.scripts.append(s)
        return s

    def detach(self):
        pass


def load_tool(monkeypatch, session):
    fake = types.ModuleType('frida')
    device = types.SimpleNamespace(attach=lambda pid: session,
                                   enumerate_processes=lambda: [types.SimpleNamespace(name='Turtle Beach Swarm II.exe', pid=42)])
    fake.get_local_device = lambda: device
    monkeypatch.setitem(sys.modules, 'frida', fake)
    monkeypatch.syspath_prepend(TOOLS)
    spec = importlib.util.spec_from_file_location('capture_tool_t', os.path.join(TOOLS, 'capture_swarm_dpi.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr('builtins.input', lambda *a: '')
    return mod


def test_all_shows_every_command_and_the_capture_is_saved(monkeypatch, tmp_path):
    session = FakeSession()
    tool = load_tool(monkeypatch, session)
    out = tmp_path / 'cap.txt'
    monkeypatch.setattr(sys, 'argv', ['capture_swarm_dpi.py', '--all', '--out', str(out)])
    assert tool.main() == 0
    assert 'var KEEP_ALL = true;' in session.scripts[0].source
    text = out.read_text()
    assert 'all commands' in text and 'SEND  06 01 47 06 05 00 00' in text and 'Captured 1 frames' in text


def test_default_keeps_the_short_profile_write_filter(monkeypatch, tmp_path):
    session = FakeSession()
    tool = load_tool(monkeypatch, session)
    monkeypatch.setattr(sys, 'argv', ['capture_swarm_dpi.py', '--out', str(tmp_path / 'c.txt')])
    assert tool.main() == 0
    assert 'var KEEP_ALL = false;' in session.scripts[0].source
