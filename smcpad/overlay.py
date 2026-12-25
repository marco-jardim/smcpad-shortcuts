"""Small click-through level bar shown at the bottom of the primary screen."""
import ctypes
import logging
import queue
import threading
import tkinter as tk

WIDTH, HEIGHT, MARGIN = 300, 46, 72
HIDE_AFTER_MS = 1300
BACKGROUND, TRACK, FILL, OFF, TEXT = "#1f1f1f", "#444444", "#4cc2ff", "#8a8a8a", "#f3f3f3"
GWL_EXSTYLE = -20
EX_STYLE = 0x08000000 | 0x80000 | 0x80 | 0x20  # no-activate, layered, tool, click-through
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4

user32 = ctypes.WinDLL("user32")
user32.GetAncestor.restype = ctypes.c_void_p
user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, *[ctypes.c_int] * 4,
                                ctypes.c_uint]


class Overlay(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.requests = queue.SimpleQueue()
        self.ready = False

    def show(self, label, level=None, note=None):
        """level is 0..1, or None for a text-only message; note replaces the percentage."""
        self.requests.put((label, level, note))
        if self.ready:
            try:
                self.root.event_generate("<<Show>>", when="tail")
            except (RuntimeError, tk.TclError):
                self.ready = False
                logging.getLogger("smcpad").exception("overlay unavailable")

    def run(self):
        try:
            self.build()
            self.root.mainloop()
        except Exception:
            logging.getLogger("smcpad").exception("overlay stopped")

    def build(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.attributes("-alpha", 0.9)
        self.canvas = tk.Canvas(self.root, width=WIDTH, height=HEIGHT,
                                bg=BACKGROUND, highlightthickness=0)
        self.canvas.pack()
        x = (self.root.winfo_screenwidth() - WIDTH) // 2
        y = self.root.winfo_screenheight() - HEIGHT - MARGIN
        self.root.geometry(f"{WIDTH}x{HEIGHT}+{x}+{y}")
        self.root.update_idletasks()
        self.hwnd = user32.GetAncestor(self.root.winfo_id(), 2)
        style = user32.GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE)
        user32.SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE, style | EX_STYLE)
        corner = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(
            ctypes.c_void_p(self.hwnd), 33, ctypes.byref(corner), 4)
        self.position = (x, y)
        self.hide_job = None
        self.root.bind("<<Show>>", self.refresh)
        self.root.after(0, self.start_accepting)

    def start_accepting(self):
        self.ready = True
        self.refresh()

    def refresh(self, _event=None):
        request = None
        while not self.requests.empty():
            request = self.requests.get()
        if request:
            self.draw(*request)

    def draw(self, label, level, note):
        canvas = self.canvas
        canvas.delete("all")
        value = note or (f"{round(level * 100)}%" if level is not None else "")
        middle = 16 if level is not None else HEIGHT // 2
        canvas.create_text(16, middle, text=label, anchor="w", fill=TEXT, font=("Segoe UI", 10))
        canvas.create_text(WIDTH - 16, middle, text=value, anchor="e", fill=TEXT,
                           font=("Segoe UI Semibold", 10))
        if level is not None:
            left, right, y = 18, WIDTH - 18, 34
            canvas.create_line(left, y, right, y, width=4, capstyle="round", fill=TRACK)
            if level > 0.004:
                canvas.create_line(left, y, left + (right - left) * level, y, width=4,
                                   capstyle="round", fill=OFF if note else FILL)
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        # topmost; no size, no activate
        user32.SetWindowPos(self.hwnd, ctypes.c_void_p(-1), *self.position, 0, 0, 0x0001 | 0x0010)
        if self.hide_job:
            self.root.after_cancel(self.hide_job)
        self.hide_job = self.root.after(HIDE_AFTER_MS, self.hide)

    def hide(self):
        self.hide_job = None
        user32.ShowWindow(self.hwnd, SW_HIDE)
