"""capture_swarm_dpi.py — record the HID feature reports Swarm II sends when you change a setting.

Everything is also saved to a text file (path printed at the end) so it can be sent back as a file.

Easy-Shift (2026-11-28: our Easy-Shift layer doesn't land on the mouse; we need Swarm's real write):
    python tools/capture_swarm_dpi.py --all
  then in Swarm II set Easy-Shift + DPI up (button 8) to a key such as F12, apply, and press ENTER here.

Windows only, Swarm II running. This is how we reproduce Swarm's real DPI write (our own 0x46 write is
rejected by the mouse; the .dat gives the block content but not the wire write sequence).

    python tools/capture_swarm_dpi.py
    python tools/capture_swarm_dpi.py --process "Turtle Beach Device Service.exe"   # if the UI exe shows nothing

Steps:
  1. Open Swarm II (so it owns the mouse).
  2. Run this. It attaches and prints "hooked ...".
  3. In Swarm II change the DPI to a distinctive value (e.g. 800 -> 3000) and click apply/save.
  4. Watch the SEND lines scroll. Press ENTER here to stop.
  5. Copy ALL the SEND/GET lines from step 3 and send them back.

If nothing prints when you change the DPI, the write is happening in the other process — re-run with
--process "Turtle Beach Device Service.exe". Run the terminal as Administrator if attach fails.
"""
import argparse
import os
import sys
import time

import _common  # noqa: F401  (adds repo root to sys.path)
import frida

JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'capture_swarm_dpi.js')
DEFAULT_PROCESS = 'Turtle Beach Swarm II.exe'


def find_pid(name):
    try:
        for p in frida.get_local_device().enumerate_processes():
            if p.name.lower() == name.lower():
                return p.pid
    except Exception as e:
        _common.say('process enumerate failed: %s' % e)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--process', default=DEFAULT_PROCESS, help='process that loads KONE_XP_AIR.dll')
    ap.add_argument('--all', action='store_true',
                    help='show every command except lighting/status/ping traffic (default: profile/button writes only)')
    ap.add_argument('--out', default=None, help='text file to save the capture to (default: swarm_capture_<time>.txt here)')
    args = ap.parse_args()
    out_path = os.path.abspath(args.out or time.strftime('swarm_capture_%Y%m%d-%H%M%S.txt'))
    log = open(out_path, 'w', encoding='utf-8')
    t0 = time.time()

    def record(text):
        _common.say(text)
        log.write('%8.3f  %s\n' % (time.time() - t0, text))
        log.flush()

    pid = find_pid(args.process)
    if pid is None:
        _common.say('%s is not running. Open Swarm II first (or try --process "Turtle Beach Device Service.exe").'
                    % args.process)
        return 1
    _common.say('Attaching to %s (pid %d)...' % (args.process, pid))
    try:
        session = frida.get_local_device().attach(pid)
    except Exception as e:
        _common.say('could not attach: %s\nRun this terminal as Administrator and try again.' % e)
        return 1

    count = {'n': 0}

    def on_message(msg, data):
        if msg.get('type') == 'send':
            p = msg.get('payload') or {}
            if 'line' in p:
                record('[%s]' % p['line'])
            else:
                count['n'] += 1
                record('%s  %s' % (p.get('dir', '??'), p.get('data', '')))
        elif msg.get('type') == 'error':
            record('SCRIPT ERROR: %s' % (msg.get('description') or msg))

    with open(JS, encoding='utf-8') as f:
        source = f.read()
    if args.all:
        source = source.replace('var KEEP_ALL = false;', 'var KEEP_ALL = true;', 1)
    record('capture of %s, %s' % (args.process, 'all commands' if args.all else 'profile/button writes only'))
    script = session.create_script(source)
    script.on('message', on_message)
    script.load()

    _common.say('\n=== Now change the setting in Swarm II (e.g. a DPI, or an Easy-Shift button) and click apply. ===')
    try:
        input('Press ENTER here when done...\n')
    except (EOFError, KeyboardInterrupt):
        pass
    record('Captured %d frames.' % count['n'])
    log.close()
    _common.say('\nSaved to: %s\nSend that file back.' % out_path)
    try:
        session.detach()
    except Exception:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
