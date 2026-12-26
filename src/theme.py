from __future__ import annotations

import base64
import ctypes
import math
import struct
import tkinter as tk
import winreg
import zlib
from tkinter import ttk

FONT = "Segoe UI"
FONT_BOLD = "Segoe UI Semibold"

PALETTES = {
    "light": {
        "bg": "#F4F6FA", "card": "#FFFFFF", "border": "#E1E5EE", "text": "#1A1E29",
        "muted": "#626A7C", "hover": "#F1F4FA", "selected": "#E5EDFF",
        "accent": "#2563EB", "accent_hover": "#1D55D3", "accent_down": "#1946B0",
        "on_accent": "#FFFFFF", "off": "#E6E9F0", "off_text": "#7D8597", "thumb": "#C4CAD8",
    },
    "dark": {
        "bg": "#14161B", "card": "#1D2027", "border": "#2E323D", "text": "#ECEEF4",
        "muted": "#9CA3B4", "hover": "#262A33", "selected": "#25345A",
        "accent": "#3570EC", "accent_hover": "#4A80F2", "accent_down": "#2A5DCB",
        "on_accent": "#FFFFFF", "off": "#2A2E38", "off_text": "#858C9D", "thumb": "#474D5C",
    },
}


def system_mode() -> str:
    try:
        with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "light"


def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _image(size: int, pixel) -> tk.PhotoImage:
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            r, g, b, alpha = pixel(x + 0.5, y + 0.5)
            rows += bytes((round(r), round(g), round(b), round(alpha * 255)))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b""))
    return tk.PhotoImage(data=base64.b64encode(png))


def _clamp(value: float) -> float:
    return min(1.0, max(0.0, value))


def rounded(size: int, radius: float, fill: str, border: str | None = None,
            width: float = 1, lines=(), ink: str = "#FFFFFF", pen: float = 2) -> tk.PhotoImage:
    inside, edge, mark = _rgb(fill), _rgb(border or fill), _rgb(ink)

    def pixel(x: float, y: float):
        half = size / 2
        dx, dy = abs(x - half) - half + radius, abs(y - half) - half + radius
        distance = math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0) - radius
        blend = _clamp(distance + width + 0.5) if border else 0
        color = [a + (b - a) * blend for a, b in zip(inside, edge)]
        for x1, y1, x2, y2 in lines:
            length = (x2 - x1) ** 2 + (y2 - y1) ** 2
            along = _clamp(((x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)) / length)
            far = math.hypot(x - x1 - along * (x2 - x1), y - y1 - along * (y2 - y1))
            cover = _clamp(pen / 2 + 0.5 - far)
            color = [a + (b - a) * cover for a, b in zip(color, mark)]
        return *color, _clamp(0.5 - distance)

    return _image(size, pixel)


class Theme:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.scale = root.winfo_fpixels("1i") / 96
        self.style = ttk.Style(root)
        self.mode = ""
        self.colors: dict[str, str] = {}
        self.checks: dict = {}
        self._made: dict[str, tuple] = {}

    def px(self, value: float) -> int:
        return round(value * self.scale)

    def use(self, mode: str) -> None:
        self.mode = mode
        self.colors = PALETTES[mode]
        name = f"cleaner-{mode}"
        if mode not in self._made:
            self.style.theme_create(name, parent="clam")
            self.style.theme_use(name)
            self._made[mode] = (self._make_checks(), self._make_styles())
        else:
            self.style.theme_use(name)
        self.checks = self._made[mode][0]
        self.root.configure(bg=self.colors["bg"])
        self.root.option_add("*Menu.font", (FONT, 10))

    def _make_checks(self) -> dict:
        c, size = self.colors, self.px(20)
        tick = [(.27, .52, .43, .68), (.43, .68, .74, .34)]
        dash = [(.28, .5, .72, .5)]

        def box(lines=(), on=True):
            scaled = [tuple(v * size for v in line) for line in lines]
            return rounded(size, size * .28, c["accent"] if on else c["card"],
                           None if on else c["thumb"], 1.5 * self.scale, scaled,
                           c["on_accent"], 2 * self.scale)

        return {True: box(tick), "some": box(dash), False: box(on=False)}

    def _make_styles(self) -> list:
        c, px, style = self.colors, self.px, self.style
        images = []
        size, radius = px(28), px(9)

        def element(name: str, normal: str, border=None, **states) -> None:
            def shape(fill, edge, width=1.0):
                images.append(rounded(size, radius, fill, edge, width * self.scale))
                return images[-1]

            specs = [(key, shape(*value)) for key, value in states.items()]
            style.element_create(name, "image", shape(normal, border), *specs,
                                 border=px(11), padding=0, sticky="nsew")

        style.configure(".", background=c["bg"], foreground=c["text"], font=(FONT, 10),
                        focuscolor=c["accent"])
        element("Card.shape", c["card"], c["border"])
        style.layout("Card.TFrame", [("Card.shape", {"sticky": "nsew"})])
        style.configure("Inner.TFrame", background=c["card"])

        for name, color, font in (
                ("Title", "text", (FONT_BOLD, 15)), ("Muted", "muted", (FONT, 10)),
                ("Small", "muted", (FONT, 9)), ("Head", "text", (FONT_BOLD, 11)),
                ("Big", "text", (FONT_BOLD, 24))):
            for prefix, back in (("", c["bg"]), ("Card", c["card"])):
                style.configure(f"{prefix}{name}.TLabel", background=back,
                                foreground=c[color], font=font)

        kinds = {
            "Primary": (c["accent"], None, c["on_accent"], c["accent_hover"], c["accent_down"]),
            "Plain": (c["card"], c["border"], c["text"], c["hover"], c["selected"]),
        }
        for kind, (fill, edge, ink, hover, down) in kinds.items():
            element(f"{kind}.shape", fill, edge, disabled=(c["off"], None),
                    pressed=(down, edge), active=(hover, edge),
                    focus=(fill, c["text"] if kind == "Primary" else c["accent"], 2))
            label = [(f"{kind}.shape", {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [
                    ("Button.label", {"sticky": "nsew"})]})]})]
            for prefix, back in (("", c["bg"]), ("Card", c["card"])):
                for widget in ("TButton", "TMenubutton"):
                    full = f"{prefix}{kind}.{widget}"
                    style.layout(full, label)
                    style.configure(full, background=back, foreground=ink, anchor="center",
                                    font=(FONT_BOLD if kind == "Primary" else FONT, 10),
                                    padding=(px(16), px(8)))
                    style.map(full, foreground=[("disabled", c["off_text"])],
                              background=[("", back)])

        return images

    def menu(self, parent) -> tk.Menu:
        c = self.colors
        return tk.Menu(parent, tearoff=False, bg=c["card"], fg=c["text"], bd=0,
                       activebackground=c["selected"], activeforeground=c["text"],
                       selectcolor=c["accent"], relief="flat")

    def title_bar(self, window: tk.Misc) -> None:
        window.update_idletasks()
        handle = ctypes.windll.user32.GetParent(window.winfo_id())
        dark = ctypes.c_int(self.mode == "dark")
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(handle), 20, ctypes.byref(dark), 4)
