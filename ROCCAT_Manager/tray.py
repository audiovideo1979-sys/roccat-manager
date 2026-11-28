"""The system tray icon (Windows notification area).

With the icon in place, closing the window hides it instead of ending the app; the icon (or starting the
exe again) brings it back, and "Quit" on the icon's menu ends it. Without the icon (not Windows, or it could
not be created) closing the window ends the app as before. The menu also lists the five onboard slots of this
PC's side; clicking one writes that profile to the mouse and leaves the mouse on it (the app's own push).

`Tray` holds the rules and knows nothing about Windows; `WinFormsUi` is the icon and its menu, built on the
same WinForms (pythonnet) that pywebview already runs the window on, so no extra package is needed. The menu
is drawn by hand to look like the app's "Onboard Profiles" list.
"""
import os
import re
import threading
import traceback

TITLE = "ROCCAT Manager"
SHOW_EVENT = "Local\\ROCCATManager.Show"      # set by a second copy: "show your window"
HIDDEN_NOTE = "Still running here. Click the icon to open it; right-click it for Quit."


class Tray:
    def __init__(self, window, ui, mouse_lock=None, quit_wait=30.0, log=None, slots=None, push=None,
                 on_pushed=None):
        self.window = window            # pywebview window: hide(), destroy()
        self.ui = ui                    # add_icon(on_open, get_menu), show_window(), balloon(text), remove_icon()
        self.mouse_lock = mouse_lock    # server.MOUSE_LOCK: a write to the mouse is never cut short by Quit
        self.slots = slots              # () -> [{"slot": 1-5, "name": str | None, "color": str | None,
                                        #         "active": bool}]  (server.tray_slots)
        self.push_slot = push           # (slot) -> result dict (server.push_tray_slot); takes ~15 s
        self.on_pushed = on_pushed      # (result) -> None: let the open page catch up
        self.quit_wait = quit_wait
        self.log = log or (lambda text: None)
        self.ready = False              # the window exists on screen
        self.active = False             # the icon is in the tray
        self.quitting = False
        self.pushing = False
        self._told = False
        self._guard = threading.Lock()

    def start(self):
        """The window is up (pywebview 'shown'): put the icon in the tray."""
        if self.ready:
            return
        self.ready = True
        try:
            self.ui.add_icon(self.open, self.menu)
            self.active = True
        except Exception:
            self.log("tray: no tray icon, closing the window ends the app:\n" + traceback.format_exc())

    def on_closing(self):
        """pywebview 'closing': returning False cancels the close."""
        if not self.active or self.quitting:
            return None
        self.window.hide()
        if not self._told:              # once per run, so the app doesn't seem to have vanished
            self._told = True
            self._say(HIDDEN_NOTE)
        return False

    def open(self):
        if self.ready and not self.quitting:
            self.ui.show_window()

    def menu(self):
        """The menu's rows, read fresh every time it opens (profiles change): Open, the five onboard slots,
        Quit. An empty slot can't be clicked, and no slot can while a write is running."""
        rows = [{"kind": "action", "text": "Open " + TITLE, "strong": True, "do": self.open}, {"kind": "line"}]
        slots = []
        if self.slots is not None and self.push_slot is not None:
            try:
                slots = self.slots()
            except Exception:           # e.g. a profiles file Google Drive is still downloading
                self.log("tray: can't read the profiles:\n" + traceback.format_exc())
        if slots:
            rows.append({"kind": "head", "text": "Onboard Profiles"})
            for s in slots:
                rows.append({"kind": "slot", "slot": s["slot"], "name": s.get("name"), "color": s.get("color"),
                             "active": bool(s.get("active")),
                             "enabled": bool(s.get("name")) and not self.pushing,
                             "do": lambda slot=s["slot"]: self.push(slot)})
            rows.append({"kind": "line"})
        rows.append({"kind": "action", "text": "Quit", "strong": False, "do": self.quit})
        return rows

    def push(self, slot):
        """A profile was clicked: write it to the mouse, off the GUI thread, and say how it went."""
        with self._guard:
            if self.pushing or self.quitting or self.push_slot is None:
                return None
            self.pushing = True
        worker = threading.Thread(target=self._push, args=(slot,), daemon=True)
        worker.start()
        return worker

    def _push(self, slot):
        try:
            self._say("Writing slot %d to the mouse..." % slot)
            try:
                result = self.push_slot(slot)
            except Exception as e:
                self.log("tray: push failed:\n" + traceback.format_exc())
                result = {"success": False, "error": "%s: %s" % (type(e).__name__, e)}
            if result.get("success"):
                self._say(result.get("message") or "Slot %d is on the mouse." % slot)
            else:
                self._say("Slot %d was NOT written: %s" % (slot, result.get("error") or "unknown error"))
            if self.on_pushed is not None:
                try:
                    self.on_pushed(result)
                except Exception:
                    pass
        finally:
            self.pushing = False

    def _say(self, text):
        try:
            self.ui.balloon(text)
        except Exception:
            pass

    def quit(self):
        """End the app from the tray menu. Off the GUI thread: it may wait for a mouse write to finish."""
        with self._guard:
            if self.quitting:
                return None
            self.quitting = True
        worker = threading.Thread(target=self._quit, daemon=True)
        worker.start()
        return worker

    def _quit(self):
        if self.mouse_lock is not None and self.mouse_lock.acquire(timeout=self.quit_wait):
            self.mouse_lock.release()
        self.stop()
        self.window.destroy()

    def stop(self):
        """Take the icon out of the tray (otherwise Windows leaves a dead one until the pointer passes it)."""
        if self.active:
            self.active = False
            try:
                self.ui.remove_icon()
            except Exception:
                pass


# The app's own look: templates/index.html, :root and .sidebar-section / .profile-item / .profile-slot-num /
# .profile-dot / .profile-item-name. Sizes are CSS pixels (scaled by the screen's DPI when drawn).
BG, HOVER, BORDER = "#18181f", "#21212b", "#2e2e3d"             # --bg2, --bg3, --border
TEXT, TEXT2, TEXT3 = "#e8e8f0", "#9898b0", "#5a5a72"            # --text, --text2, --text3
GREEN, GREEN_DIM, GREEN_TXT = "#1d9e75", "#0d4033", "#5dd4a8"   # the slot the mouse is on
EMPTY_DOT, NO_COLOR = "#2a2a36", "#888888"                      # --bg4; a profile without a colour
FONT = "Segoe UI"
MENU_WIDTH, ROW_HEIGHT, HEAD_HEIGHT, LINE_HEIGHT = 240, 34, 30, 9
ROW_HEIGHTS = {"action": ROW_HEIGHT, "slot": ROW_HEIGHT, "head": HEAD_HEIGHT, "line": LINE_HEIGHT}


def rgb(value, fallback=NO_COLOR):
    """'#7c6af5' -> (124, 106, 245). Anything else (a profile's colour is free text in the file) -> fallback."""
    if not (isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value)):
        value = fallback
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


class WinFormsUi:
    """The tray icon and its menu. Everything touches WinForms on the window's own (GUI) thread."""

    def __init__(self, window, icon_path, title=TITLE):
        self.window = window
        self.icon_path = icon_path
        self.title = title
        self.notify = None
        self._keep = []         # .NET holds no reference to Python handlers
        self._row_handlers = []

    def _on_gui(self, fn):
        from System import Action
        form = self.window.native
        if form is not None and not form.IsDisposed and form.InvokeRequired:
            form.Invoke(Action(fn))
        else:
            fn()

    def add_icon(self, on_open, get_menu):
        def make():
            import System.Windows.Forms as WinForms
            from System.Drawing import Color, Icon, Pen, Size

            notify = WinForms.NotifyIcon()
            notify.Icon = Icon(self.icon_path, WinForms.SystemInformation.SmallIconSize)
            notify.Text = self.title

            def clicked(sender, args):
                if args.Button == WinForms.MouseButtons.Left:
                    on_open()

            menu = WinForms.ContextMenuStrip()
            menu.ShowImageMargin = False
            menu.ShowCheckMargin = False
            menu.BackColor = Color.FromArgb(*rgb(BG))
            menu.Padding = WinForms.Padding(1, 5, 1, 5)

            def fill(*_):
                scale = max(1.0, float(getattr(menu, "DeviceDpi", 96) or 96) / 96.0)
                handlers = []
                menu.MinimumSize = Size(int(MENU_WIDTH * scale) + 2, 0)     # rows have no text of their own
                menu.Items.Clear()
                for row in get_menu():
                    item = WinForms.ToolStripMenuItem("")
                    item.AutoSize = False
                    item.Size = Size(int(MENU_WIDTH * scale), int(ROW_HEIGHTS[row["kind"]] * scale))
                    item.Margin = WinForms.Padding(0)
                    item.Padding = WinForms.Padding(0)
                    item.AccessibleName = row.get("text") or row.get("name") or ""
                    item.Enabled = row["kind"] == "action" or (row["kind"] == "slot" and row["enabled"])

                    def paint(sender, e, row=row):
                        self._paint(row, sender, e.Graphics)

                    def click(sender, args, row=row):
                        row["do"]()
                    item.Paint += paint
                    handlers.append(paint)
                    if "do" in row:
                        item.Click += click
                        handlers.append(click)
                    menu.Items.Add(item)
                self._row_handlers = handlers

            def frame(sender, e):       # after the renderer's light border: the app's border colour over it
                pen = Pen(Color.FromArgb(*rgb(BORDER)))
                e.Graphics.DrawRectangle(pen, 0, 0, menu.Width - 1, menu.Height - 1)
                pen.Dispose()
            renderer = WinForms.ToolStripProfessionalRenderer()     # this menu's own, not the shared one
            renderer.RenderToolStripBorder += frame
            menu.Renderer = renderer

            def opened(sender, e):      # Windows 11: rounded corners, like every other menu there
                try:
                    import ctypes
                    pref = ctypes.c_int(2)      # DWMWCP_ROUND
                    ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        ctypes.c_void_p(menu.Handle.ToInt64()), 33, ctypes.byref(pref), 4)
                except Exception:
                    pass

            fill()
            menu.Opening += fill
            menu.Opened += opened
            notify.ContextMenuStrip = menu
            notify.MouseClick += clicked
            notify.Visible = True
            self._keep = [clicked, fill, frame, opened, menu, renderer]
            self.notify = notify
        self._on_gui(make)

    def _paint(self, row, item, g):
        """Draw one menu row over whatever the stock renderer put there."""
        from System.Drawing import Color, Font, FontStyle, GraphicsUnit, Pen, RectangleF, SolidBrush, StringFormat
        from System.Drawing import StringAlignment, StringFormatFlags, StringTrimming
        from System.Drawing.Drawing2D import GraphicsPath, SmoothingMode
        from System.Drawing.Text import TextRenderingHint

        w, h = item.Width, item.Height
        s = h / float(ROW_HEIGHTS[row["kind"]])         # CSS pixel -> device pixel
        made = []                                       # GDI objects to release

        def brush(colour, alpha=255):
            b = SolidBrush(Color.FromArgb(alpha, *rgb(colour)))
            made.append(b)
            return b

        def font(px, name=FONT):
            f = Font(name, float(px * s), FontStyle.Regular, GraphicsUnit.Pixel)
            made.append(f)
            return f

        def rounded(x, y, width, height, radius):
            p = GraphicsPath()
            d = radius * 2.0
            p.AddArc(float(x), float(y), d, d, 180.0, 90.0)
            p.AddArc(float(x + width - d), float(y), d, d, 270.0, 90.0)
            p.AddArc(float(x + width - d), float(y + height - d), d, d, 0.0, 90.0)
            p.AddArc(float(x), float(y + height - d), d, d, 90.0, 90.0)
            p.CloseFigure()
            made.append(p)
            return p

        def text(value, f, colour, x, width, align=StringAlignment.Near, alpha=255):
            fmt = StringFormat()
            fmt.Alignment = align
            fmt.LineAlignment = StringAlignment.Center
            fmt.Trimming = StringTrimming.EllipsisCharacter
            fmt.FormatFlags = StringFormatFlags.NoWrap
            made.append(fmt)
            g.DrawString(value, f, brush(colour, alpha), RectangleF(float(x), 0.0, float(width), float(h)), fmt)

        try:
            g.SmoothingMode = SmoothingMode.AntiAlias
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit
            g.FillRectangle(brush(BG), 0, 0, w, h)
            kind = row["kind"]
            if kind == "line":
                g.FillRectangle(brush(BORDER), int(10 * s), h // 2, w - int(20 * s), 1)
                return
            if kind == "head":          # .sidebar-section: small caps, spaced out
                text(" ".join(row["text"].upper()), font(10, FONT + " Semibold"), TEXT3, 14 * s, w - 24 * s)
                return
            if item.Selected and item.Enabled:      # .profile-item:hover
                g.FillPath(brush(HOVER), rounded(6 * s, 1 * s, w - 12 * s, h - 2 * s, 8 * s))
            if kind == "action":
                text(row["text"], font(13, FONT + " Semibold" if row.get("strong") else FONT),
                     TEXT if row.get("strong") or item.Selected else TEXT2, 14 * s, w - 24 * s)
                return
            dim = 255 if row["enabled"] or not row["name"] else 110     # greyed while a write is running
            if row["active"]:           # the slot the mouse is on: the app's green number box
                box = rounded(12 * s, h / 2.0 - 9 * s, 18 * s, 18 * s, 3 * s)
                g.FillPath(brush(GREEN_DIM), box)
                pen = Pen(Color.FromArgb(*rgb(GREEN)))
                made.append(pen)
                g.DrawPath(pen, box)
            text(str(row["slot"]), font(10), GREEN_TXT if row["active"] else TEXT3, 12 * s, 18 * s,
                 StringAlignment.Center)
            dot = 9 * s
            g.FillEllipse(brush(row["color"] if row["name"] else EMPTY_DOT, dim),
                          float(40 * s), float(h / 2.0 - dot / 2.0), float(dot), float(dot))
            if row["name"]:
                text(row["name"], font(13), TEXT if item.Selected and item.Enabled else TEXT2, 58 * s, w - 70 * s,
                     alpha=dim)
            else:
                text("Empty", font(13), TEXT3, 58 * s, w - 70 * s)
        finally:
            for obj in made:
                obj.Dispose()

    def show_window(self):
        def show():
            import ctypes
            import System.Windows.Forms as WinForms
            form = self.window.native
            if form is None or form.IsDisposed:
                return
            form.Show()
            if form.WindowState == WinForms.FormWindowState.Minimized:
                ctypes.windll.user32.ShowWindow(ctypes.c_void_p(form.Handle.ToInt64()), 9)   # SW_RESTORE
            form.Activate()
        self._on_gui(show)

    def balloon(self, text):
        def show():
            import System.Windows.Forms as WinForms
            if self.notify is not None:
                self.notify.ShowBalloonTip(4000, self.title, text, WinForms.ToolTipIcon.Info)
        self._on_gui(show)

    def remove_icon(self):
        def remove():
            notify, self.notify = self.notify, None
            if notify is not None:
                notify.Visible = False
                notify.Dispose()
        self._on_gui(remove)


# -- "show your window": a second copy of the exe asks the running one to come up --------------------

def _kernel32():
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateEventW.restype = ctypes.c_void_p
    k32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
    k32.OpenEventW.restype = ctypes.c_void_p
    k32.OpenEventW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
    k32.SetEvent.argtypes = [ctypes.c_void_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    k32.WaitForSingleObject.restype = ctypes.c_uint32
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    return k32


def listen_for_show(callback, name=SHOW_EVENT):
    """The running copy: call `callback` every time another copy asks for the window. Returns the event
    handle (kept open for the life of the process), or None when not on Windows."""
    if os.name != "nt":
        return None
    k32 = _kernel32()
    handle = k32.CreateEventW(None, False, False, name)     # auto-reset, not signalled
    if not handle:
        return None

    def loop():
        while k32.WaitForSingleObject(handle, 0xFFFFFFFF) == 0:     # WAIT_OBJECT_0
            try:
                callback()
            except Exception:
                traceback.print_exc()
    threading.Thread(target=loop, daemon=True).start()
    return handle


def ask_running_copy_to_show(name=SHOW_EVENT):
    """A second copy: True if a running copy was told to show its window. False when none is listening
    (e.g. the copy Windows started at login, which has no window)."""
    if os.name != "nt":
        return False
    import ctypes
    k32 = _kernel32()
    handle = k32.OpenEventW(0x0002, False, name)            # EVENT_MODIFY_STATE
    if not handle:
        return False
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY: let that copy take the foreground
    except Exception:
        pass
    ok = bool(k32.SetEvent(handle))
    k32.CloseHandle(handle)
    return ok
