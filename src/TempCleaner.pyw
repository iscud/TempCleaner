from __future__ import annotations

import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import cleaner
import i18n
import safedelete
from cleaner import DAY, Cancelled, ScanResult, State, format_size
from theme import PALETTES, Theme, system_mode
from widgets import Progress, Row, RowList, confirm

VERSION = "1.0.1"
AGES = (1, 3, 7, 30)
ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "assets"
SETTINGS = Path(os.environ.get("APPDATA", Path.home())) / "TempCleaner" / "settings.json"


class App(tk.Tk):
    def __init__(self, settings_file: Path = SETTINGS) -> None:
        super().__init__()
        self.title("TempCleaner")
        self.iconbitmap(default=str(ASSETS / "icon.ico"))
        self.settings_file = settings_file
        self._load_settings()
        self.theme = Theme(self)
        self.theme.use(self.mode)

        self.events: queue.Queue = queue.Queue()
        self.cancel = threading.Event()
        self.busy = False
        self.closing = False
        self.min_age = float(DAY)
        self.results: dict[str, ScanResult] = {}
        self.selected: dict[str, set[str]] = {}
        self.category = ""
        self.headline = ("ready", {})
        self.details = [("ready_detail", {})]

        px = self.theme.px
        width, height = px(980), min(px(690), self.winfo_screenheight() - px(90))
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 2 - px(24))
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(px(860), min(height, px(560)))
        self._build()
        self.bind("<F5>", lambda _e: self.start_scan())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(50, self._poll)


    def _load_settings(self) -> None:
        try:
            data = json.loads(self.settings_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        language, mode, days = data.get("language"), data.get("mode"), data.get("days")
        self.language = language if language in i18n.NAMES else i18n.system_language()
        self.mode = mode if mode in PALETTES else system_mode()
        self.days = days if days in AGES else AGES[0]

    def _save_settings(self) -> None:
        if cleaner.is_admin():
            return
        try:
            self.settings_file.parent.mkdir(parents=True, exist_ok=True)
            self.settings_file.write_text(json.dumps({
                "language": self.language, "mode": self.mode, "days": self.days}),
                encoding="utf-8")
        except OSError:
            pass

    def set_language(self, language: str) -> None:
        self.language = language
        self._save_settings()
        self._build()

    def toggle_mode(self) -> None:
        self.mode = "light" if self.mode == "dark" else "dark"
        self._save_settings()
        self.theme.use(self.mode)
        self._build()

    def set_days(self, days: int) -> None:
        self.days = days
        self._save_settings()
        self.age_button.config(text=self._menu_text(f"days{days}"))
        if self.results:
            self.start_scan()


    def t(self, key: str, **values) -> str:
        return i18n.mark(i18n.TEXTS[self.language][key].format(**values), self.language)

    def _menu_text(self, key: str) -> str:
        return self._with_arrow(self.t(key))

    def _with_arrow(self, text: str) -> str:
        return f"▾  {text}" if self.language in i18n.RTL else f"{text}  ▾"

    def _join(self, parts: list[tuple[str, dict]]) -> str:
        texts = [i18n.TEXTS[self.language][key].format(**values) if key else values["text"]
                 for key, values in parts]
        return i18n.mark("  ·  ".join(texts), self.language)

    def _age_text(self, timestamp: float) -> tuple[str, dict]:
        seconds = max(0, time.time() - timestamp)
        if seconds < 3600:
            return "age_now", {}
        if seconds < DAY:
            return "age_hours", {"n": round(seconds / 3600)}
        return "age_days", {"n": round(seconds / DAY)}


    def _build(self) -> None:
        for child in self.winfo_children():
            child.destroy()
        px = self.theme.px
        rtl = self.language in i18n.RTL
        self.near, self.far = ("right", "left") if rtl else ("left", "right")
        self.anchor = "e" if rtl else "w"
        page = ttk.Frame(self, padding=(px(22), px(16), px(22), px(12)))
        page.pack(fill="both", expand=True)

        self._build_header(page)
        self._build_hero(page)
        self._build_footer(page)
        self._build_lists(page, rtl)
        self._refresh()
        self.theme.title_bar(self)

    def _build_header(self, page) -> None:
        px = self.theme.px
        bar = ttk.Frame(page)
        bar.pack(fill="x")
        size = min((40, 60, 80), key=lambda s: abs(s - px(40)))
        self.logo = tk.PhotoImage(file=str(ASSETS / f"icon{size}.png"))
        ttk.Label(bar, image=self.logo).pack(side=self.near)
        names = ttk.Frame(bar)
        names.pack(side=self.near, padx=px(12))
        ttk.Label(names, text="TempCleaner", style="Title.TLabel", anchor=self.anchor).pack(fill="x")
        ttk.Label(names, text=self.t("tagline"), style="Small.TLabel",
                  anchor=self.anchor).pack(fill="x")

        self.language_button = ttk.Menubutton(
            bar, text=self._with_arrow(i18n.NAMES[self.language]), style="Plain.TMenubutton")
        menu = self.theme.menu(self.language_button)
        for code, name in i18n.NAMES.items():
            menu.add_command(label=name, command=lambda c=code: self.after_idle(
                self.set_language, c))
        self.language_button["menu"] = menu
        self.language_button.pack(side=self.far)
        self.mode_button = ttk.Button(
            bar, text=self.t("light" if self.mode == "dark" else "dark"),
            style="Plain.TButton", command=self.toggle_mode)
        self.mode_button.pack(side=self.far, padx=px(8))

    def _build_hero(self, page) -> None:
        px = self.theme.px
        card = ttk.Frame(page, style="Card.TFrame", padding=(px(22), px(14), px(22), px(16)))
        card.pack(fill="x", pady=px(14))
        self.progress = Progress(card, self.theme, self.language in i18n.RTL)
        self.progress.pack(side="bottom", fill="x", pady=(px(12), 0))
        self.main_button = ttk.Button(card, style="CardPrimary.TButton", command=self._main)
        self.main_button.pack(side=self.far)
        self.rescan_button = ttk.Button(card, text=self.t("rescan"), style="CardPlain.TButton",
                                        command=self.start_scan)
        texts = ttk.Frame(card, style="Inner.TFrame")
        texts.pack(side=self.near, fill="x", expand=True)
        self.headline_label = ttk.Label(texts, style="CardBig.TLabel", anchor=self.anchor)
        self.headline_label.pack(fill="x")
        self.detail_label = ttk.Label(texts, style="CardMuted.TLabel", anchor=self.anchor)
        self.detail_label.pack(fill="x")

    def _build_lists(self, page, rtl: bool) -> None:
        px = self.theme.px
        area = ttk.Frame(page)
        area.pack(fill="both", expand=True)
        area.rowconfigure(0, weight=1)
        first, second = (1, 0) if rtl else (0, 1)
        area.columnconfigure(first, weight=9, uniform="lists")
        area.columnconfigure(second, weight=11, uniform="lists")

        def card(column: int, title: str, hint: str = "") -> RowList:
            frame = ttk.Frame(area, style="Card.TFrame", padding=(px(3), px(10), px(3), px(8)))
            frame.grid(row=0, column=column, sticky="nsew",
                       padx=(0, px(7)) if column == 0 else (px(7), 0))
            head = ttk.Frame(frame, style="Inner.TFrame", padding=(px(14), 0))
            head.pack(fill="x", pady=(0, px(8)))
            ttk.Label(head, text=self.t(title), style="CardHead.TLabel").pack(side=self.near)
            if hint:
                ttk.Label(head, text=self.t(hint), style="CardSmall.TLabel").pack(side=self.far)
            rows = RowList(frame, self.theme, rtl)
            rows.pack(fill="both", expand=True)
            return rows

        self.categories = card(first, "categories")
        self.items = card(second, "contents", "hint")
        self.categories.on_select = self._select_category
        self.categories.on_check = self._check_category
        self.items.on_check = self._check_item
        self.items.on_open = self._open_location

    def _build_footer(self, page) -> None:
        px = self.theme.px
        bar = ttk.Frame(page)
        bar.pack(side="bottom", fill="x", pady=(px(12), 0))
        ttk.Label(bar, text=self.t("keep_label"), style="Muted.TLabel").pack(side=self.near)
        self.age_button = ttk.Menubutton(bar, text=self._menu_text(f"days{self.days}"),
                                         style="Plain.TMenubutton")
        menu = self.theme.menu(self.age_button)
        for days in AGES:
            menu.add_command(label=self.t(f"days{days}"),
                             command=lambda d=days: self.set_days(d))
        self.age_button["menu"] = menu
        self.age_button.pack(side=self.near, padx=px(10))
        ttk.Label(bar, text=f"v{VERSION}", style="Small.TLabel").pack(side=self.far)
        self.admin_button = ttk.Button(bar, text=self.t("admin"), style="Plain.TButton",
                                       command=self.run_as_admin)
        if not cleaner.is_admin():
            self.admin_button.pack(side=self.far, padx=px(12))


    def _refresh(self) -> None:
        key, values = self.headline
        self.headline_label.config(text=self.t(key, **values) if key else values["text"])
        self.detail_label.config(text=self._join(self.details))

        jobs = bool(self._jobs())
        main = "stop" if self.busy else "clean" if jobs else "scan"
        self.main_button.config(text=self.t(main))
        self.main_button.state(["disabled" if self.busy and self.cancel.is_set() else "!disabled"])
        if jobs and not self.busy:
            self.rescan_button.pack(side=self.far, padx=self.theme.px(8),
                                    after=self.main_button)
        else:
            self.rescan_button.pack_forget()
        for button in (self.language_button, self.mode_button, self.age_button,
                       self.admin_button):
            button.state(["disabled" if self.busy else "!disabled"])
        self.categories.enabled = self.items.enabled = not self.busy
        self._show_categories()
        self._show_items()

    def _show_categories(self) -> None:
        rows = []
        for key, result in self.results.items():
            safe, chosen = result.safe, self.selected[key]
            kept = len(result.units) - len(safe)
            if result.blocked_by:
                status = [("blocked", {"app": result.blocked_by})]
            elif result.denied:
                status = [("need_admin", {})]
            else:
                status = [("ready_state" if safe else "clean_state", {})]
                if kept:
                    status = status if safe else []
                    status.append(("kept", {"n": kept}))
            check = None
            if safe:
                check = "some" if 0 < len(chosen) < len(safe) else bool(chosen)
            rows.append(Row(self.t(f"cat_{key}"), self._join(status),
                            format_size(sum(u.size for u in safe)) if safe else "",
                            check, not safe))
        self.categories.placeholder = self.t("empty")
        self.categories.current = (list(self.results).index(self.category)
                                   if self.category in self.results else -1)
        self.categories.show(rows)

    def _show_items(self, reset: bool = False) -> None:
        rows = []
        result = self.results.get(self.category)
        for unit in result.units if result else ():
            safe = unit.state is State.SAFE
            parts = unit.path.split(os.sep)
            name = os.sep.join(parts[-2:]) if result.category.whole else parts[-1]
            details = [(f"state_{unit.state.value}", {})]
            if unit.newest:
                details.append(self._age_text(unit.newest))
            rows.append(Row(name, self._join(details), format_size(unit.size),
                            unit.path in self.selected[self.category] if safe else None,
                            not safe))
        if not result:
            self.items.placeholder = ""
        elif result.blocked_by:
            self.items.placeholder = self.t("blocked", app=result.blocked_by)
        else:
            self.items.placeholder = self.t("need_admin" if result.denied else "empty_category")
        self.items.show(rows, reset)


    def _jobs(self) -> list[tuple]:
        return [(result.category, unit.path, unit.size)
                for key, result in self.results.items()
                for unit in result.safe if unit.path in self.selected[key]]

    def _show_total(self) -> None:
        jobs = self._jobs()
        if any(result.safe for result in self.results.values()):
            self.headline = ("", {"text": format_size(sum(job[2] for job in jobs))})
            self.details = [("found_detail", {}), ("selected", {"n": len(jobs)})]
        else:
            self.headline = ("nothing", {})
            self.details = [("nothing_detail", {})]
        self._refresh()

    def _select_category(self, index: int) -> None:
        self.category = list(self.results)[index]
        self._show_items(reset=True)

    def _check_category(self, index: int) -> None:
        key = list(self.results)[index]
        every = {u.path for u in self.results[key].safe}
        self.selected[key] = set() if self.selected[key] == every else every
        self._show_total()

    def _check_item(self, index: int) -> None:
        unit = self.results[self.category].units[index]
        self.selected[self.category] ^= {unit.path}
        self._show_total()

    def _open_location(self, index: int) -> None:
        path = self.results[self.category].units[index].path
        explorer = os.path.join(safedelete.windows_dir(), "explorer.exe")
        subprocess.Popen(f'"{explorer}" /select,"{path}"')


    def _main(self) -> None:
        if self.busy:
            self.stop()
        elif self._jobs():
            self.start_clean()
        else:
            self.start_scan()

    def _run(self, work, *args) -> None:
        self.cancel.clear()
        self.busy = True
        self._refresh()

        def target() -> None:
            try:
                work(*args)
            except Cancelled:
                self.events.put(("stopped",))
            except Exception as error:
                self.events.put(("error", f"{type(error).__name__}: {error}"))

        threading.Thread(target=target, daemon=True).start()

    def _poll(self) -> None:
        try:
            for _ in range(200):
                name, *data = self.events.get_nowait()
                getattr(self, f"_on_{name}")(*data)
        except queue.Empty:
            pass
        if self.closing and not self.busy:
            self.destroy()
            return
        self.after(50, self._poll)

    def stop(self) -> None:
        self.cancel.set()
        if self.busy:
            self.headline = ("stopping", {})
            self._refresh()

    def close(self) -> None:
        self.closing = True
        self.stop()

    def _finish(self) -> None:
        self.busy = False
        self.progress.hide()

    def _on_stopped(self) -> None:
        self._finish()
        self.headline, self.details = ("stopped", {}), [("ready_detail", {})]
        self._refresh()

    def _on_error(self, text: str) -> None:
        self._finish()
        self.headline, self.details = ("error", {}), [("", {"text": text})]
        self._refresh()


    def start_scan(self) -> None:
        if self.busy:
            return
        self.min_age = float(self.days * DAY)
        self.results.clear()
        self.selected.clear()
        self.category = ""
        self.headline, self.details = ("scanning", {}), [("ready_detail", {})]
        self.progress.pulse()
        self._run(self._scan_work, self.min_age)

    def _scan_work(self, min_age: float) -> None:
        for category in cleaner.build_categories():
            self.events.put(("scanning", category.key))
            self.events.put(("scanned", cleaner.scan(category, min_age, self.cancel)))
        self.events.put(("scan_done",))

    def _on_scanning(self, key: str) -> None:
        self.details = [(f"cat_{key}", {})]
        self.detail_label.config(text=self._join(self.details))

    def _on_scanned(self, result: ScanResult) -> None:
        key = result.category.key
        self.results[key] = result
        self.selected[key] = {u.path for u in result.safe}
        self.category = self.category or key
        self._show_categories()
        self._show_items()

    def _on_scan_done(self) -> None:
        self._finish()
        self._show_total()


    def start_clean(self) -> None:
        jobs = self._jobs()
        if self.busy or not jobs:
            return
        body = self.t("confirm_body", n=len(jobs), size=format_size(sum(j[2] for j in jobs)))
        if not confirm(self, self.theme, self.language in i18n.RTL, self.t("confirm_title"),
                       body, self.t("delete"), self.t("cancel")):
            return
        self.headline = ("cleaning", {})
        self.details = [("progress", {"done": 0, "total": len(jobs)})]
        self.progress.show(0)
        self._run(self._clean_work, jobs, self.min_age)

    def _clean_work(self, jobs, min_age: float) -> None:
        freed = deleted = kept = failed = 0
        blocked: dict[str, str] = {}
        changed: dict[str, State] = {}
        for index, (category, path, _size) in enumerate(jobs, 1):
            if self.cancel.is_set():
                break
            if category.key not in blocked:
                blocked[category.key] = cleaner.blocking_process(category)
            if blocked[category.key]:
                kept += 1
                changed[path] = State.IN_USE
            else:
                result = cleaner.clean_unit(category, path, min_age)
                freed += result.freed
                deleted += result.deleted
                failed += result.failed
                kept += result.state not in (State.SAFE, State.MISSING)
                changed[path] = State.IN_USE if result.failed else (
                    State.MISSING if result.state is State.SAFE else result.state)
            self.events.put(("cleaning", index, len(jobs)))
        self.events.put(("clean_done", changed, freed, deleted, kept, failed))

    def _on_cleaning(self, done: int, total: int) -> None:
        self.progress.show(done / total)
        self.details = [("progress", {"done": done, "total": total})]
        self.detail_label.config(text=self._join(self.details))

    def _on_clean_done(self, changed: dict[str, State], freed: int, deleted: int, kept: int,
                       failed: int) -> None:
        self._finish()
        for key, result in self.results.items():
            for unit in result.units:
                unit.state = changed.get(unit.path, unit.state)
            result.units = [u for u in result.units if u.state is not State.MISSING]
            self.selected[key] -= set(changed)
        self.headline = ("cleaned", {"size": format_size(freed)})
        self.details = [("files", {"n": deleted})]
        if kept:
            self.details.append(("kept", {"n": kept}))
        if failed:
            self.details.append(("failed", {"n": failed}))
        if self.cancel.is_set():
            self.details.append(("stopped", {}))
        self._refresh()


    def run_as_admin(self) -> None:
        packed = getattr(sys, "frozen", False)
        script = os.path.abspath(sys.executable if packed else __file__)
        code = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, None if packed else f'"{script}"',
            os.path.dirname(script), 1)
        if code > 32:
            self.close()


def main() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TempCleaner")
    except (AttributeError, OSError):
        pass
    App().mainloop()


if __name__ == "__main__":
    main()
