from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk
from tkinter.font import Font

from theme import FONT, FONT_BOLD, Theme


@dataclass
class Row:
    title: str
    subtitle: str = ""
    value: str = ""
    check: bool | str | None = None
    dim: bool = False


class RowList(tk.Canvas):
    def __init__(self, parent, theme: Theme, rtl: bool, height: int = 48) -> None:
        self.theme = theme
        self.rtl = rtl
        self.rows: list[Row] = []
        self.current = -1
        self.enabled = True
        self.placeholder = ""
        self.on_select = self.on_check = self.on_open = lambda index: None
        self._row = theme.px(height)
        self._top = 0
        self._hover = -1
        self._drag: tuple[int, int] | None = None
        self._title = Font(parent, family=FONT_BOLD, size=10)
        self._small = Font(parent, family=FONT, size=9)
        super().__init__(parent, bg=theme.colors["card"], highlightthickness=0, bd=0,
                         takefocus=True, width=10, height=10)
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Button-1>", self._press)
        self.bind("<Double-Button-1>", self._double)
        self.bind("<B1-Motion>", self._move_thumb)
        self.bind("<ButtonRelease-1>", lambda _e: setattr(self, "_drag", None))
        self.bind("<Motion>", lambda e: self._set_hover(self._at(e.y)))
        self.bind("<Leave>", lambda _e: self._set_hover(-1))
        self.bind("<MouseWheel>", lambda e: self._scroll(self._top - e.delta * self._row // 80))
        self.bind("<FocusIn>", lambda _e: self.redraw())
        self.bind("<FocusOut>", lambda _e: self.redraw())
        for key, step in (("<Up>", -1), ("<Down>", 1), ("<Prior>", -8), ("<Next>", 8)):
            self.bind(key, lambda _e, s=step: self._step(s))
        self.bind("<space>", lambda _e: self._check(self.current))
        self.bind("<Return>", lambda _e: self._open(self.current))

    def show(self, rows: list[Row], reset: bool = False) -> None:
        self.rows = rows
        if reset:
            self._top = 0
            self.current = -1
        self.redraw()


    def _limit(self) -> int:
        return max(0, len(self.rows) * self._row - self.winfo_height())

    def _at(self, y: int) -> int:
        index = (y + self._top) // self._row
        return index if 0 <= index < len(self.rows) else -1

    def _start(self, x: int) -> int:
        return self.winfo_width() - x if self.rtl else x

    def _set_hover(self, index: int) -> None:
        if index != self._hover:
            self._hover = index
            self.redraw()

    def _scroll(self, top: int) -> None:
        self._top = min(self._limit(), max(0, int(top)))
        self.redraw()

    def _press(self, event) -> None:
        self.focus_set()
        if self._limit() and self._start(event.x) > self.winfo_width() - self.theme.px(12):
            self._drag = (event.y, self._top)
            return
        index = self._at(event.y)
        if index < 0:
            return
        if self._start(event.x) < self.theme.px(44) and self.rows[index].check is not None:
            self._check(index)
        else:
            self._select(index)

    def _double(self, event) -> None:
        if self._start(event.x) < self.theme.px(44):
            self._press(event)
        elif not self._drag:
            self._open(self._at(event.y))

    def _move_thumb(self, event) -> None:
        if self._drag:
            start, top = self._drag
            total = len(self.rows) * self._row
            self._scroll(top + (event.y - start) * total / self.winfo_height())

    def _step(self, step: int) -> None:
        if self.rows:
            self._select(min(len(self.rows) - 1, max(0, self.current + step)))

    def _select(self, index: int) -> None:
        self.current = index
        y = index * self._row
        self._top = max(min(self._top, y), y + self._row - self.winfo_height(), 0)
        self.redraw()
        self.on_select(index)

    def _check(self, index: int) -> None:
        if self.enabled and 0 <= index < len(self.rows) and self.rows[index].check is not None:
            self.on_check(index)

    def _open(self, index: int) -> None:
        if index >= 0:
            self.on_open(index)


    @staticmethod
    def _fit(text: str, font: Font, width: int) -> str:
        if font.measure(text) <= width:
            return text
        low, high = 0, len(text)
        while low < high:
            middle = (low + high + 1) // 2
            if font.measure(text[:middle] + "…") <= width:
                low = middle
            else:
                high = middle - 1
        return text[:low].rstrip() + "…" + ("\u202c" if text.startswith("\u202b") else "")

    def redraw(self) -> None:
        self.delete("all")
        colors, px = self.theme.colors, self.theme.px
        width, height = self.winfo_width(), self.winfo_height()
        self._top = min(self._top, self._limit())
        if not self.rows:
            self.create_text(width // 2, height // 2, text=self.placeholder, justify="center",
                             fill=colors["muted"], font=self._small, width=width - px(40))
            return

        def side(x: int) -> int:
            return width - x if self.rtl else x

        near, far = ("e", "w") if self.rtl else ("w", "e")
        focused = self.focus_get() is self if self.winfo_ismapped() else False
        first = self._top // self._row
        for index in range(first, min(len(self.rows), first + height // self._row + 2)):
            row = self.rows[index]
            y = index * self._row - self._top
            middle = y + self._row // 2
            back = (colors["selected"] if index == self.current else
                    colors["hover"] if index == self._hover else None)
            if back:
                self.create_rectangle(0, y, width, y + self._row, fill=back, width=0)
            if index == self.current:
                self.create_rectangle(side(0), y, side(px(3)), y + self._row,
                                      fill=colors["accent"], width=0)
                if focused:
                    self.create_rectangle(1, y + 1, width - 2, y + self._row - 2,
                                          outline=colors["accent"])
            if row.check is not None:
                self.create_image(side(px(26)), middle, image=self.theme.checks[row.check])
            end = width - px(18)
            if row.value:
                self.create_text(side(end), middle, text=row.value, anchor=far,
                                 font=self._title,
                                 fill=colors["muted" if row.dim else "text"])
                end -= self._title.measure(row.value) + px(12)
            start = px(46)
            offset = px(9) if row.subtitle else 0
            self.create_text(side(start), middle - offset, anchor=near, font=self._title,
                             text=self._fit(row.title, self._title, end - start),
                             fill=colors["muted" if row.dim else "text"])
            if row.subtitle:
                self.create_text(side(start), middle + offset, anchor=near, font=self._small,
                                 text=self._fit(row.subtitle, self._small, end - start),
                                 fill=colors["muted"])

        if self._limit():
            total = len(self.rows) * self._row
            size = max(px(28), height * height // total)
            y = (height - size) * self._top // self._limit()
            self.create_line(side(width - px(6)), y + px(5), side(width - px(6)),
                             y + size - px(5), fill=colors["thumb"], width=px(5),
                             capstyle="round")


class Progress(tk.Canvas):
    def __init__(self, parent, theme: Theme, rtl: bool) -> None:
        super().__init__(parent, bg=theme.colors["card"], highlightthickness=0, bd=0,
                         height=theme.px(6), width=10)
        self.theme = theme
        self.rtl = rtl
        self._timer = None
        self._position = 0.0

    def _draw(self, start: float, end: float) -> None:
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        parts = ((0.0, 1.0, "off"), (max(0.0, start), min(1.0, end), "accent"))
        for first, last, color in parts:
            if last <= first:
                continue
            if self.rtl:
                first, last = 1 - last, 1 - first
            room = width - height
            self.create_line(height / 2 + first * room, height / 2,
                             height / 2 + last * room, height / 2, width=height,
                             capstyle="round", fill=self.theme.colors[color])

    def pulse(self) -> None:
        self._position = (self._position + 0.015) % 1.3
        self._draw(self._position - 0.3, self._position)
        self._timer = self.after(20, self.pulse)

    def show(self, fraction: float) -> None:
        self._draw(0.0, fraction)

    def hide(self) -> None:
        if self._timer:
            self.after_cancel(self._timer)
            self._timer = None
        self._position = 0.0
        self.delete("all")


def confirm(parent: tk.Tk, theme: Theme, rtl: bool, title: str, body: str, yes: str,
            no: str) -> bool:
    answer = False
    px = theme.px
    near, far, anchor = ("right", "left", "e") if rtl else ("left", "right", "w")
    window = tk.Toplevel(parent, bg=theme.colors["card"])
    window.withdraw()
    window.title(parent.title())
    window.resizable(False, False)
    window.transient(parent)

    def accept() -> None:
        nonlocal answer
        answer = True
        window.destroy()

    box = ttk.Frame(window, style="Inner.TFrame", padding=px(24))
    box.pack(fill="both", expand=True)
    ttk.Label(box, text=title, style="CardTitle.TLabel", anchor=anchor).pack(fill="x")
    ttk.Label(box, text=body, style="CardMuted.TLabel", anchor=anchor, justify=near,
              wraplength=px(420)).pack(fill="x", pady=(px(8), px(22)))
    buttons = ttk.Frame(box, style="Inner.TFrame")
    buttons.pack(fill="x")
    ttk.Button(buttons, text=yes, style="CardPrimary.TButton", command=accept).pack(side=far)
    cancel = ttk.Button(buttons, text=no, style="CardPlain.TButton", command=window.destroy)
    cancel.pack(side=far, padx=px(8))
    for widget in buttons.winfo_children():
        widget.bind("<Return>", lambda e: e.widget.invoke())
    window.bind("<Escape>", lambda _e: window.destroy())

    window.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - window.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - window.winfo_reqheight()) // 3
    window.geometry(f"+{max(0, x)}+{max(0, y)}")
    theme.title_bar(window)
    window.deiconify()
    window.grab_set()
    cancel.focus_set()
    parent.wait_window(window)
    return answer
