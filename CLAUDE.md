# ROCCAT Manager — Claude Code Instructions

## On session start
1. Read `HANDOFF.md` (state, open questions, the protocol reference).
2. `CHANGELOG.txt` has the latest @N — continue from there.
3. Run `python -m pytest -q tests` — 187 tests, no hardware needed. Keep it green.

## What it is
Web UI (Flask, port 5555) that manages the five onboard profiles of a ROCCAT Kone XP Air (DPI, button
layout, Easy-Shift layer) without opening Turtle Beach Swarm II. Windows 11, dual boot; the mouse is on
its USB receiver (VID 0x10F5, receiver PID 0x5017).

## Layout
- `kone_xp_air/` — the protocol. `protocol.py` packets + blocks + checksums, `actions.py` names <-> wire
  codes, `sequences.py` op lists that reproduce the captured Swarm traffic, `transport.py`
  (RecordingTransport for tests, DirectHidTransport, FridaTransport + `frida_executor.js`),
  `session.py` (`KoneXPAir`), `datfile.py` (.dat exports).
- `ROCCAT_Manager/server.py` — Flask API; `drivefolders.py` (finds Google Drive), `winstartup.py` (this PC's
  "load my main profile at Windows startup": registry Run entry, local exe copy, login flow); `tray.py`
  (system tray icon: closing the window hides it there; its menu lists this side's five onboard slots - a
  click pushes one - and Quit; drawn in the page's colours; `static/app.ico`);
  `templates/index.html` — single-file SPA;
  `profiles/stored.json` (profile library), `profiles/slots.json` (boot1/boot2 -> 5 profile ids),
  `profiles/mouse_config.json` (transport + protocol options).
- `tools/` — Windows-only diagnostics (see `RUN_ON_PC.md`). `tests/` — pytest.
- Root `*.py` / `*.js` from March–April 2026 are experiment history (superseded, kept for reference).
  `ROCCAT_Manager/SWARM_II_DAT_FORMAT.py`, `profile_mgr_format.py`, `dat_export.py`, `swarm_ini.py`,
  `automation/` are legacy and not on the push path.

## Run
- **Desktop app:** `build.bat` (Windows) packages `desktop.py` into `dist\ROCCAT Manager.exe` — a native
  WebView window (pywebview), no browser, no localhost URL. `build.bat debug` builds a console version.
  It then copies the exe into the Google Drive folder `...\Personal\ROCCAT_Manager_Full` (found by
  `ROCCAT_Manager/drivefolders.py` on any drive letter); both dual-boot sides run it from there.
  Profiles: `ROCCAT_MANAGER_DATA` if set, else the Drive folder `...\Personal\ROCCAT Manager Data` if it
  exists (auto-detected, no setup), else `%APPDATA%\ROCCAT Manager\profiles`. First run against the
  shared folder copies this PC's local profiles in (never over real shared ones). See `SYNC_SETUP.md`;
  `GET /api/data-location` and the sidebar say which folder is in use.
- **Public download:** github.com/audiovideo1979-sys/roccat-manager (v1.0.0 out). The owner publishes a
  version via Actions → Build Windows app → Run workflow (or a `v*` tag); GitHub builds the exe on its
  Windows runner and publishes a release (`.github/workflows/release.yml`; inert inside the EOS
  monorepo). Keep that repo identical to this folder (port with `git format-patch --relative=roccat-manager`).
- **Dev:** `python desktop.py` (native window) or `python ROCCAT_Manager/server.py` (browser at :5555).
- Transport default is now **Direct** (confirmed on hardware 2026-09-19), backend **auto** (bundled
  hidapi, else Swarm's DLL). "Frida" (via Swarm) stays available in the sidebar.
- Deps: `pip install flask frida hidapi pywebview pythonnet pyinstaller pytest`. 64-bit Python.

## REST API (port 5555)
| Method | Path | Description |
|---|---|---|
| GET/POST | `/api/stored`, PUT/DELETE `/api/stored/{id}`, POST `/api/stored/{id}/duplicate` | profile library |
| GET | `/api/slots/{boot}`, PUT `/api/slots/{boot}/{n}` | slot assignments |
| POST | `/api/push-slot` `{boot_id, slot 1-5}` | write that slot's profile, leave the mouse on it |
| POST | `/api/import-to-mouse` `{boot_id[, profile_id][, restore_slot]}` | push one profile to its slot(s), or every assigned slot |
| POST | `/api/switch-profile/{0-4}` | switch only |
| GET/PUT | `/api/mouse/config`, GET `/api/mouse/status`, GET `/api/mouse/log` | transport + options, presence, last HID log |
| POST | `/api/mouse/read-pages` `{cmd, flag}` | raw page read-back (diagnostics) |
| POST | `/api/import-dat` (file or `{source:'onboard'}`) | stored profiles from Swarm exports |
| GET | `/api/export/{id}`, `/api/export-all/{boot}` | legacy .dat export (zero checksums) |
| GET | `/api/actions` | names the encoder supports |
| GET/PUT | `/api/this-pc` `{startup: {boot_id, slot} \| null}` | this Windows install's main profile at login (Windows app only); `desktop.py --startup` loads it and exits |
| GET | `/api/data-location` | profiles folder in use: `path`, `how` (env/shared/local/dev), `shared`, `has_profiles`, `readable`, `source` (none/examples/saved), `migration` (copied/not-merged/copy-failed/null), `local_path`. `GET /api/stored` also returns `source`; a write whose `X-Profiles-Source` header differs from the current source gets 409 + reload; write responses carry the new source |

## Rules
- Every packet or block change gets a test that pins it to a capture (`tests/test_sequences.py`,
  `tests/test_datfile.py`). Never "fix" bytes by reasoning alone — the April session lost days that way.
- Direct and Frida transports must execute the same op list; add behaviour in `sequences.py`, not in a
  transport.
- Update `CHANGELOG.txt` (next @N) and `HANDOFF.md` at the end of every session. No secrets, no .env.
- Hardware findings go into HANDOFF.md "What is established" only after they were seen on the mouse.

## Protocol in one paragraph
Feature report 0x06, 30 bytes, byte 1 = 0x01 (mouse via receiver). 0x46 = profile block (75 B, 3 pages,
DPI), 0x47 = button block (125 B, 5 pages: header `07 7d 01` + page-select flag 01 as Swarm writes it - the
zero-header/flag-00 April form only lands the primary layer - 30 entries `[00, key, code|mods, type]`, sum16), 0x45 select + 0x4e activate = profile switch, `06 01 44 07` + get_feature after every write.
Full tables in HANDOFF.md and `kone_xp_air/protocol.py`.

## Out of scope (per Steve)
RGB lighting (0x4d frames), macros, Swarm II UI automation.
