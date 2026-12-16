"""v0.9.5: the top header bar scrolls horizontally when the window is too narrow for all of its buttons.

The header carries the title on the left and ~10 quick buttons on the right. Without a scroll strip the
right side was clipped on narrow windows / high DPI scaling and the buttons could not be reached.
"""
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).parent.parent.resolve()
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import customtkinter as ctk  # noqa: E402
import gui  # noqa: E402

sys.path.insert(0, str(SRC_DIR / "tests"))
from test_v093_ui import _AppTestBase  # noqa: E402


def tk_frame_bg(widget) -> str:
    """The colour a CTk widget actually paints (its inner canvas), not the hidden tk frame background."""
    return str(widget._canvas.cget("bg"))


def _pump(win, n=4):
    for _ in range(n):
        win.update_idletasks()
        win.update()


class TestHeaderScrollStrip(_AppTestBase):
    def _shown(self, app):
        app.deiconify()
        app.attributes("-alpha", 0.0)
        _pump(app)

    def test_header_uses_a_horizontal_scroll_strip(self):
        app = self._make_app(self)
        self.assertIsInstance(app.header_strip, gui.HScrollStrip)
        # every header control lives inside the strip, nothing is packed beside it
        inner = app.header_strip.inner
        for name in ("btn_toggle_sidebar", "btn_zen_header", "btn_header_screen", "btn_screen_target",
                     "btn_open_chatgpt", "btn_open_claude", "btn_open_gemini", "btn_open_agent_hub",
                     "btn_open_mammouth", "theme_menu", "status_badge", "btn_toggle_server"):
            widget = getattr(app, name)
            self.assertTrue(str(widget).startswith(str(inner)), f"{name} is not inside the header strip")

    def test_header_blocks_follow_the_appearance_mode(self):
        """Title and button blocks must repaint with the strip in both modes (no dark box on a light header)."""
        app = self._make_app(self)
        self._shown(app)
        strip = app.header_strip
        title_box = app.btn_toggle_sidebar.master
        right_box = app.btn_toggle_server.master
        try:
            for mode, want in (("Light", "#e9eff7"), ("Dark", "#05070b")):
                ctk.set_appearance_mode(mode)
                _pump(app, 8)
                self.assertEqual(strip.canvas.cget("bg").lower(), want, mode)
                for name, widget in (("inner", strip.inner), ("title_box", title_box), ("right_box", right_box)):
                    self.assertEqual(tk_frame_bg(widget).lower(), want, f"{name} in {mode}")
        finally:
            ctk.set_appearance_mode("Dark")

    def test_scrollbar_appears_on_a_narrow_window_and_reaches_every_button(self):
        app = self._make_app(self)
        self._shown(app)
        strip = app.header_strip
        app.geometry("1100x800")
        _pump(app)
        need = strip.inner.winfo_reqwidth()
        self.assertGreater(need, 1100, "test premise: header content is wider than the window")
        self.assertTrue(strip.scrollbar_visible(), "scrollbar must show when the content does not fit")
        region = [int(float(v)) for v in strip.canvas.cget("scrollregion").split()]
        self.assertGreaterEqual(region[2], need)
        # scrolling to the end brings the power button into the visible area
        strip.canvas.xview_moveto(1.0)
        _pump(app)
        view_right = strip.canvas.canvasx(strip.canvas.winfo_width())
        btn = app.btn_toggle_server
        btn_right = btn.winfo_rootx() - strip.canvas.winfo_rootx() + btn.winfo_width() + strip.canvas.canvasx(0)
        self.assertLessEqual(btn_right, view_right + 2)
        self.assertGreaterEqual(btn.winfo_rootx() - strip.canvas.winfo_rootx(), 0)

    def test_scrollbar_hidden_and_controls_right_aligned_on_a_wide_window(self):
        app = self._make_app(self)
        self._shown(app)
        strip = app.header_strip
        screen_w = app.winfo_screenwidth()
        need = strip.inner.winfo_reqwidth()
        width = min(max(need + 200, 1400), screen_w)
        if width <= need:
            self.skipTest("screen too narrow to host the full header")
        app.geometry(f"{width}x800+0+0")
        _pump(app, 6)
        self.assertFalse(strip.scrollbar_visible())
        # content is stretched to the canvas width, so the right box stays flush right
        canvas_w = strip.canvas.winfo_width()
        right_edge = app.btn_toggle_server.winfo_rootx() - strip.canvas.winfo_rootx() + app.btn_toggle_server.winfo_width()
        self.assertGreater(right_edge, canvas_w - 60)
        self.assertEqual(strip.canvas.xview()[0], 0.0)

    def test_scrollbar_toggles_when_the_window_is_resized(self):
        app = self._make_app(self)
        self._shown(app)
        strip = app.header_strip
        need = strip.inner.winfo_reqwidth()
        app.geometry("1100x800+0+0")
        _pump(app)
        self.assertTrue(strip.scrollbar_visible())
        if app.winfo_screenwidth() > need + 50:
            app.geometry(f"{need + 50}x800+0+0")
            _pump(app, 6)
            self.assertFalse(strip.scrollbar_visible())
            app.geometry("1100x800+0+0")
            _pump(app, 6)
            self.assertTrue(strip.scrollbar_visible())


class TestHScrollStripWidget(unittest.TestCase):
    def setUp(self):
        self.root = ctk.CTk()
        self.addCleanup(self.root.destroy)
        self.root.attributes("-alpha", 0.0)

    def test_follows_content_changes_and_appearance_mode(self):
        strip = gui.HScrollStrip(self.root, fg_color=("#E9EFF7", "#05070B"))
        strip.pack(fill="x")
        left = ctk.CTkLabel(strip.inner, text="left", width=300)
        left.pack(side="left")
        right = ctk.CTkFrame(strip.inner, width=900, height=30)
        right.pack(side="right")
        self.root.geometry("500x200+0+0")
        _pump(self.root)
        self.assertTrue(strip.scrollbar_visible())
        # content shrinks (e.g. a hidden provider button): the scrollbar goes away again
        right.configure(width=50)
        right.pack_configure()
        _pump(self.root, 6)
        self.assertFalse(strip.scrollbar_visible())
        # the canvas background follows the appearance mode
        ctk.set_appearance_mode("Dark")
        _pump(self.root)
        dark = strip.canvas.cget("bg")
        ctk.set_appearance_mode("Light")
        _pump(self.root)
        light = strip.canvas.cget("bg")
        self.assertNotEqual(dark.lower(), light.lower())
        ctk.set_appearance_mode("Dark")

    def test_inner_frame_background_matches_the_strip_background(self):
        """A transparent child created inside a fresh canvas used to keep the system-grey canvas colour."""
        ctk.set_appearance_mode("Dark")
        strip = gui.HScrollStrip(self.root, fg_color=("#E9EFF7", "#05070B"))
        strip.pack(fill="x")
        child = ctk.CTkFrame(strip.inner, fg_color="transparent")  # like the title / right boxes of the header
        child.pack(side="left")
        _pump(self.root)
        want = "#05070b"
        self.assertEqual(strip.canvas.cget("bg").lower(), want)
        self.assertEqual(tk_frame_bg(strip.inner).lower(), want)
        self.assertEqual(tk_frame_bg(child).lower(), want)
        ctk.set_appearance_mode("Light")
        _pump(self.root, 6)
        want = "#e9eff7"
        self.assertEqual(strip.canvas.cget("bg").lower(), want)
        self.assertEqual(tk_frame_bg(strip.inner).lower(), want)
        self.assertEqual(tk_frame_bg(child).lower(), want)
        ctk.set_appearance_mode("Dark")

    def test_mouse_wheel_scrolls_only_while_overflowing(self):
        strip = gui.HScrollStrip(self.root, fg_color="transparent")
        strip.pack(fill="x")
        ctk.CTkFrame(strip.inner, width=1200, height=30).pack(side="left")
        self.root.geometry("400x200+0+0")
        _pump(self.root)
        self.assertTrue(strip.scrollbar_visible())
        strip.scroll_by(3)
        _pump(self.root)
        self.assertGreater(strip.canvas.xview()[0], 0.0)
        strip.scroll_by(-100)
        _pump(self.root)
        self.assertEqual(strip.canvas.xview()[0], 0.0)


if __name__ == "__main__":
    unittest.main()
