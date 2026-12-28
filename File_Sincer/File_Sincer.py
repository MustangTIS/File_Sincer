import os
import sys
import json
import shutil
import hashlib
import calendar
import threading
from datetime import datetime, timedelta
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

import pystray
from PIL import Image, ImageDraw

APP_TITLE = "File_Sincer"
APP_VERSION = "v1.2.0"

DEFAULT_SCHEDULE = {
    "sched_type": "interval",
    "interval_val": 300,
    "interval_unit": "秒",
    "sched_time": "09:00",
    "sched_weekday": "土",
    "sched_day": 29,
    "sched_clamp_eom": True,
    "persist_auto_run": False,
    "saved_auto_enabled": False,
}

WEEKDAYS_JP = ["月", "火", "水", "木", "金", "土", "日"]


def is_frozen_exe() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_app_base_dir() -> Path:
    """実行ファイル（.exe）またはスクリプト（.py）の配置ディレクトリを返す。"""
    if is_frozen_exe():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE_DIR = get_app_base_dir()
JOBS_FILE = BASE_DIR / "file_sincer_jobs.json"
LOG_DIR = BASE_DIR / "logs"
ICON_FILE = BASE_DIR / "File_Sincer.ico"


def resolve_icon_file() -> Path | None:
    candidates = [ICON_FILE]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "File_Sincer.ico")
    for p in candidates:
        if p.exists():
            return p
    return None


def load_tray_icon_image() -> Image.Image:
    icon_path = resolve_icon_file()
    if icon_path is not None:
        try:
            return Image.open(icon_path).convert("RGBA")
        except Exception:
            pass

    img = Image.new("RGBA", (64, 64), (30, 58, 95, 255))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((8, 8, 56, 56), radius=10, fill=(59, 130, 246, 255))
    draw.rectangle((18, 22, 46, 28), fill=(255, 255, 255, 255))
    draw.rectangle((18, 34, 38, 40), fill=(224, 242, 254, 255))
    return img


def attach_entry_context_menu(widget: tk.Widget):
    """入力ウィジェットに右クリック編集メニュー（切り取り・コピー・貼り付け・全選択）を付与する。"""
    menu = tk.Menu(widget, tearoff=0)
    menu.add_command(label="切り取り (Ctrl+X)", command=lambda w=widget: w.event_generate("<<Cut>>"))
    menu.add_command(label="コピー (Ctrl+C)", command=lambda w=widget: w.event_generate("<<Copy>>"))
    menu.add_command(label="貼り付け (Ctrl+V)", command=lambda w=widget: w.event_generate("<<Paste>>"))
    menu.add_separator()
    menu.add_command(label="すべて選択 (Ctrl+A)", command=lambda w=widget: w.select_range(0, "end"))

    def show_menu(event):
        widget.focus_set()
        menu.tk_popup(event.x_root, event.y_root)

    widget.bind("<Button-3>", show_menu)


def parse_hhmm(hhmm_str: str) -> tuple[int, int] | None:
    try:
        parts = hhmm_str.strip().split(":")
        if len(parts) != 2:
            return None
        h = int(parts[0])
        m = int(parts[1])
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h, m
    except ValueError:
        pass
    return None


def calc_file_md5(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.md5()
    with file_path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def classify_os_error_reason(exc: BaseException) -> str:
    winerr = getattr(exc, "winerror", None)
    err = getattr(exc, "errno", None)
    if winerr == 112 or err == 28:
        return "容量不足"
    if isinstance(exc, PermissionError) or winerr == 5 or err in (13, 1):
        return "アクセス権"
    if winerr in (32, 33) or err in (16, 11):
        return "他プロセス使用中"
    if isinstance(exc, FileNotFoundError) or winerr in (2, 3, 267):
        return "対象なし/パス"
    return "その他"


class JobDialog(tk.Toplevel):
    def __init__(self, parent, job_data: dict | None = None):
        super().__init__(parent)
        self.title("同期ジョブの設定")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.result: dict | None = None
        data = job_data or {}

        initial_kind = data.get("target_kind")
        if initial_kind not in ("folder", "file"):
            src_val = str(data.get("src", "")).strip()
            if src_val and Path(src_val).exists() and Path(src_val).is_file():
                initial_kind = "file"
            else:
                initial_kind = "folder"

        self.var_name = tk.StringVar(value=data.get("name", ""))
        self.var_target_kind = tk.StringVar(value=initial_kind)
        self.var_src = tk.StringVar(value=data.get("src", ""))
        self.var_dst = tk.StringVar(value=data.get("dst", ""))
        self.var_mode = tk.StringVar(value=data.get("mode", "add_update"))
        self.var_verify_md5 = tk.BooleanVar(value=bool(data.get("verify_md5", False)))
        self.var_auto_run = tk.BooleanVar(value=bool(data.get("auto_run", True)))
        self.var_dry_run = tk.BooleanVar(value=bool(data.get("dry_run", True)))

        self._build_ui()
        self._on_target_kind_changed()
        self.wait_window(self)

    def _build_ui(self):
        pad = {"padx": 10, "pady": 6}
        frm = ttk.Frame(self, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frm, text="ジョブ名:").grid(row=0, column=0, sticky="w", **pad)
        self.ent_name = ttk.Entry(frm, textvariable=self.var_name, width=46)
        self.ent_name.grid(row=0, column=1, columnspan=2, sticky="ew", **pad)
        attach_entry_context_menu(self.ent_name)

        ttk.Label(frm, text="同期対象:").grid(row=1, column=0, sticky="w", **pad)
        kind_box = ttk.Frame(frm)
        kind_box.grid(row=1, column=1, columnspan=2, sticky="w", **pad)
        ttk.Radiobutton(
            kind_box,
            text="フォルダ単位",
            variable=self.var_target_kind,
            value="folder",
            command=self._on_target_kind_changed,
        ).pack(side="left", padx=(0, 14))
        ttk.Radiobutton(
            kind_box,
            text="ファイル単位",
            variable=self.var_target_kind,
            value="file",
            command=self._on_target_kind_changed,
        ).pack(side="left")

        self.lbl_src = ttk.Label(frm, text="同期元フォルダ:")
        self.lbl_src.grid(row=2, column=0, sticky="w", **pad)
        self.ent_src = ttk.Entry(frm, textvariable=self.var_src, width=38)
        self.ent_src.grid(row=2, column=1, sticky="ew", **pad)
        attach_entry_context_menu(self.ent_src)
        ttk.Button(frm, text="参照...", command=self._choose_src).grid(row=2, column=2, **pad)

        self.lbl_dst = ttk.Label(frm, text="同期先フォルダ:")
        self.lbl_dst.grid(row=3, column=0, sticky="w", **pad)
        self.ent_dst = ttk.Entry(frm, textvariable=self.var_dst, width=38)
        self.ent_dst.grid(row=3, column=1, sticky="ew", **pad)
        attach_entry_context_menu(self.ent_dst)
        ttk.Button(frm, text="参照...", command=self._choose_dst).grid(row=3, column=2, **pad)

        ttk.Label(frm, text="同期方式:").grid(row=4, column=0, sticky="w", **pad)
        mode_box = ttk.Frame(frm)
        mode_box.grid(row=4, column=1, columnspan=2, sticky="w", **pad)
        self.rb_add_update = ttk.Radiobutton(mode_box, text="追加・更新のみ（安全）", variable=self.var_mode, value="add_update")
        self.rb_add_update.pack(side="left", padx=(0, 12))
        self.rb_mirror = ttk.Radiobutton(
            mode_box,
            text="ミラー（同期元にないファイル・フォルダを削除）",
            variable=self.var_mode,
            value="mirror",
        )
        self.rb_mirror.pack(side="left")

        opt_box = ttk.LabelFrame(frm, text="オプション", padding=8)
        opt_box.grid(row=5, column=0, columnspan=3, sticky="ew", padx=10, pady=6)

        ttk.Checkbutton(opt_box, text="サイズ・更新日時だけでなく MD5 ハッシュでも比較する（低速）", variable=self.var_verify_md5).pack(anchor="w", pady=2)
        ttk.Checkbutton(opt_box, text="自動更新の対象に含める", variable=self.var_auto_run).pack(anchor="w", pady=2)
        ttk.Checkbutton(opt_box, text="テスト実行（実際には変更せずログだけ記録する）", variable=self.var_dry_run).pack(anchor="w", pady=2)

        btn_box = ttk.Frame(frm)
        btn_box.grid(row=6, column=0, columnspan=3, sticky="e", padx=10, pady=(10, 0))
        ttk.Button(btn_box, text="キャンセル", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(btn_box, text="保存", command=self._on_save).pack(side="right")

    def _on_target_kind_changed(self):
        is_file = (self.var_target_kind.get() == "file")
        if is_file:
            self.lbl_src.configure(text="同期元ファイル:")
            self.lbl_dst.configure(text="同期先ファイル:")
            if self.var_mode.get() == "mirror":
                self.var_mode.set("add_update")
            self.rb_mirror.configure(state="disabled")
        else:
            self.lbl_src.configure(text="同期元フォルダ:")
            self.lbl_dst.configure(text="同期先フォルダ:")
            self.rb_mirror.configure(state="normal")

    def _choose_src(self):
        init_dir = str(Path(self.var_src.get()).parent) if self.var_src.get().strip() else str(BASE_DIR)
        if self.var_target_kind.get() == "file":
            path = filedialog.askopenfilename(title="同期元ファイルを選択", initialdir=init_dir)
            if path:
                self.var_src.set(path)
                if not self.var_name.get().strip():
                    self.var_name.set(Path(path).name)
        else:
            path = filedialog.askdirectory(title="同期元フォルダを選択", initialdir=self.var_src.get() or str(BASE_DIR))
            if path:
                self.var_src.set(path)
                if not self.var_name.get().strip():
                    self.var_name.set(Path(path).name or path)

    def _choose_dst(self):
        init_dir = str(Path(self.var_dst.get()).parent) if self.var_dst.get().strip() else str(BASE_DIR)
        if self.var_target_kind.get() == "file":
            default_name = Path(self.var_src.get().strip()).name if self.var_src.get().strip() else ""
            path = filedialog.asksaveasfilename(
                title="同期先ファイルを指定",
                initialdir=init_dir,
                initialfile=default_name,
            )
            if path:
                self.var_dst.set(path)
        else:
            path = filedialog.askdirectory(title="同期先フォルダを選択", initialdir=self.var_dst.get() or str(BASE_DIR))
            if path:
                self.var_dst.set(path)

    def _on_save(self):
        name = self.var_name.get().strip()
        kind = self.var_target_kind.get()
        src = self.var_src.get().strip()
        dst = self.var_dst.get().strip()

        if not name:
            messagebox.showwarning("入力エラー", "ジョブ名を入力してください。", parent=self)
            return
        if not src or not dst:
            messagebox.showwarning("入力エラー", "同期元と同期先を指定してください。", parent=self)
            return

        src_abs = os.path.abspath(src).lower()
        dst_abs = os.path.abspath(dst).lower()
        if src_abs == dst_abs:
            messagebox.showwarning("入力エラー", "同期元と同期先に同じパスは指定できません。", parent=self)
            return

        if kind == "folder":
            if dst_abs.startswith(src_abs + os.sep) or src_abs.startswith(dst_abs + os.sep):
                messagebox.showwarning("入力エラー", "同期元と同期先を入れ子関係にすることはできません。", parent=self)
                return

        self.result = {
            "name": name,
            "target_kind": kind,
            "src": src,
            "dst": dst,
            "mode": "add_update" if kind == "file" else self.var_mode.get(),
            "verify_md5": bool(self.var_verify_md5.get()),
            "auto_run": bool(self.var_auto_run.get()),
            "dry_run": bool(self.var_dry_run.get()),
        }
        self.destroy()


class FileSincerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE} {APP_VERSION}")
        self.geometry("1120x680")
        self.minsize(960, 540)

        self._tk_icon = None
        self._apply_window_icon()

        self.jobs: list[dict] = []
        self.is_running = False
        self.stop_requested = False
        self.active_job_index: int | None = None
        self._exiting = False

        self.tray_icon: pystray.Icon | None = None
        self.tray_enabled = False
        if sys.platform == "win32" and is_frozen_exe():
            self._init_tray()

        self.auto_enabled = tk.BooleanVar(value=False)
        self.persist_auto_run = tk.BooleanVar(value=DEFAULT_SCHEDULE["persist_auto_run"])
        self._saved_auto_enabled = DEFAULT_SCHEDULE["saved_auto_enabled"]
        self.next_run_at: datetime | None = None

        self.sched_type = tk.StringVar(value=DEFAULT_SCHEDULE["sched_type"])
        self.interval_val = tk.IntVar(value=DEFAULT_SCHEDULE["interval_val"])
        self.interval_unit = tk.StringVar(value=DEFAULT_SCHEDULE["interval_unit"])
        self.sched_time = tk.StringVar(value=DEFAULT_SCHEDULE["sched_time"])
        self.sched_weekday = tk.StringVar(value=DEFAULT_SCHEDULE["sched_weekday"])
        self.sched_day = tk.IntVar(value=DEFAULT_SCHEDULE["sched_day"])
        self.sched_clamp_eom = tk.BooleanVar(value=DEFAULT_SCHEDULE["sched_clamp_eom"])

        LOG_DIR.mkdir(parents=True, exist_ok=True)
        self._load_config()
        self._build_ui()
        self._refresh_job_tree()
        self._on_sched_type_changed(save=False)
        self._append_log(f"{APP_TITLE} {APP_VERSION} を起動しました。設定ファイル: {JOBS_FILE}")
        if self.tray_enabled:
            self._append_log("EXEモードのため、×ボタンでタスクトレイへ格納します。")

        if self.persist_auto_run.get() and self._saved_auto_enabled:
            self.auto_enabled.set(True)
            self._schedule_next_run(from_now=datetime.now())
            self._append_log("前回設定を引き継ぎ、自動更新を有効にしました。")

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(1000, self._tick_timer)

    def _apply_window_icon(self):
        icon_path = resolve_icon_file()
        if icon_path is not None and icon_path.suffix.lower() == ".ico":
            try:
                self.iconbitmap(default=str(icon_path))
                return
            except Exception:
                pass
        try:
            from PIL import ImageTk
            self._tk_icon = ImageTk.PhotoImage(load_tray_icon_image())
            self.iconphoto(True, self._tk_icon)
        except Exception:
            pass

    def _init_tray(self):
        try:
            menu = pystray.Menu(
                pystray.MenuItem("開く", lambda icon, item: self.after(0, self.restore_from_tray), default=True),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(
                    "全ジョブ",
                    lambda icon, item: self.after(0, self._run_all_jobs),
                    enabled=lambda item: not self.is_running,
                ),
                pystray.MenuItem(
                    "自動実行ジョブ",
                    lambda icon, item: self.after(0, self._run_auto_jobs),
                    enabled=lambda item: not self.is_running,
                ),
                pystray.MenuItem(
                    "現在の同期を停止",
                    lambda icon, item: self.after(0, self._request_stop),
                    enabled=lambda item: self.is_running,
                ),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("終了", lambda icon, item: self.after(0, self.exit_from_tray)),
            )
            self.tray_icon = pystray.Icon(
                APP_TITLE,
                load_tray_icon_image(),
                f"{APP_TITLE} {APP_VERSION}",
                menu,
            )
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
            self.tray_enabled = True
        except Exception as e:
            self.tray_icon = None
            self.tray_enabled = False
            self._append_log(f"[警告] タスクトレイ初期化に失敗しました: {e}")

    def _sanitize_schedule(self, raw: dict | None) -> dict:
        d = dict(DEFAULT_SCHEDULE)
        if not isinstance(raw, dict):
            return d

        stype = raw.get("sched_type")
        if stype in ("interval", "daily", "weekly", "monthly"):
            d["sched_type"] = stype

        try:
            ival = int(raw.get("interval_val", d["interval_val"]))
            if 1 <= ival <= 999999:
                d["interval_val"] = ival
        except (TypeError, ValueError):
            pass

        iunit = raw.get("interval_unit")
        if iunit in ("秒", "分", "時間"):
            d["interval_unit"] = iunit

        stime = str(raw.get("sched_time", d["sched_time"])).strip()
        if parse_hhmm(stime) is not None:
            d["sched_time"] = stime

        sweek = raw.get("sched_weekday")
        if sweek in WEEKDAYS_JP:
            d["sched_weekday"] = sweek

        try:
            sday = int(raw.get("sched_day", d["sched_day"]))
            if 1 <= sday <= 31:
                d["sched_day"] = sday
        except (TypeError, ValueError):
            pass

        d["sched_clamp_eom"] = bool(raw.get("sched_clamp_eom", d["sched_clamp_eom"]))
        d["persist_auto_run"] = bool(raw.get("persist_auto_run", d["persist_auto_run"]))
        d["saved_auto_enabled"] = bool(raw.get("saved_auto_enabled", d["saved_auto_enabled"]))
        return d

    def _apply_schedule_to_vars(self, sched: dict):
        s = self._sanitize_schedule(sched)
        self.sched_type.set(s["sched_type"])
        self.interval_val.set(s["interval_val"])
        self.interval_unit.set(s["interval_unit"])
        self.sched_time.set(s["sched_time"])
        self.sched_weekday.set(s["sched_weekday"])
        self.sched_day.set(s["sched_day"])
        self.sched_clamp_eom.set(s["sched_clamp_eom"])
        self.persist_auto_run.set(s["persist_auto_run"])
        self._saved_auto_enabled = s["saved_auto_enabled"]

    def _collect_schedule_dict(self) -> dict:
        try:
            ival = int(self.interval_val.get())
            if ival < 1:
                ival = DEFAULT_SCHEDULE["interval_val"]
        except (TypeError, tk.TclError, ValueError):
            ival = DEFAULT_SCHEDULE["interval_val"]

        try:
            sday = int(self.sched_day.get())
            if not (1 <= sday <= 31):
                sday = DEFAULT_SCHEDULE["sched_day"]
        except (TypeError, tk.TclError, ValueError):
            sday = DEFAULT_SCHEDULE["sched_day"]

        stime = self.sched_time.get().strip()
        if parse_hhmm(stime) is None:
            stime = DEFAULT_SCHEDULE["sched_time"]

        persist = bool(self.persist_auto_run.get())
        saved_enabled = bool(self.auto_enabled.get()) if persist else False

        return {
            "sched_type": self.sched_type.get() if self.sched_type.get() in ("interval", "daily", "weekly", "monthly") else "interval",
            "interval_val": ival,
            "interval_unit": self.interval_unit.get() if self.interval_unit.get() in ("秒", "分", "時間") else "秒",
            "sched_time": stime,
            "sched_weekday": self.sched_weekday.get() if self.sched_weekday.get() in WEEKDAYS_JP else "土",
            "sched_day": sday,
            "sched_clamp_eom": bool(self.sched_clamp_eom.get()),
            "persist_auto_run": persist,
            "saved_auto_enabled": saved_enabled,
        }

    def _load_config(self):
        if not JOBS_FILE.exists():
            self._apply_schedule_to_vars(DEFAULT_SCHEDULE)
            self.jobs = []
            return
        try:
            with JOBS_FILE.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._apply_schedule_to_vars(data.get("schedule"))
                jobs = data.get("jobs", [])
                self.jobs = jobs if isinstance(jobs, list) else []
            else:
                self._apply_schedule_to_vars(DEFAULT_SCHEDULE)
                self.jobs = []
        except Exception as e:
            self._apply_schedule_to_vars(DEFAULT_SCHEDULE)
            self.jobs = []
            messagebox.showwarning("読み込みエラー", f"設定ファイルの読み込みに失敗したため初期値を使用します:\n{e}")

    def _save_config(self):
        payload = {
            "schedule": self._collect_schedule_dict(),
            "jobs": self.jobs,
        }
        try:
            with JOBS_FILE.open("w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception as e:
            messagebox.showerror("保存エラー", f"設定ファイルの保存に失敗しました:\n{e}")

    def _build_ui(self):
        top_bar = ttk.Frame(self, padding=(10, 8, 10, 4))
        top_bar.pack(fill="x")

        ttk.Button(top_bar, text="追加", command=self._add_job).pack(side="left", padx=(0, 4))
        ttk.Button(top_bar, text="編集", command=self._edit_job).pack(side="left", padx=4)
        ttk.Button(top_bar, text="削除", command=self._delete_job).pack(side="left", padx=4)
        ttk.Button(top_bar, text="上へ", command=lambda: self._move_job(-1)).pack(side="left", padx=(12, 2))
        ttk.Button(top_bar, text="下へ", command=lambda: self._move_job(1)).pack(side="left", padx=2)

        self.btn_stop = ttk.Button(top_bar, text="停止", command=self._request_stop, state="disabled")
        self.btn_stop.pack(side="right", padx=(4, 0))
        self.btn_run_selected = ttk.Button(top_bar, text="選択ジョブを実行", command=self._run_selected_job)
        self.btn_run_selected.pack(side="right", padx=4)
        self.btn_run_auto = ttk.Button(top_bar, text="自動実行ジョブを実行", command=self._run_auto_jobs)
        self.btn_run_auto.pack(side="right", padx=4)
        self.btn_run_all = ttk.Button(top_bar, text="全ジョブを実行", command=self._run_all_jobs)
        self.btn_run_all.pack(side="right", padx=4)

        sched_frame = ttk.LabelFrame(self, text="自動更新スケジュール", padding=8)
        sched_frame.pack(fill="x", padx=10, pady=4)

        row1 = ttk.Frame(sched_frame)
        row1.pack(fill="x", pady=(0, 6))

        ttk.Checkbutton(
            row1,
            text="自動更新を有効にする",
            variable=self.auto_enabled,
            command=self._on_auto_toggled,
        ).pack(side="left", padx=(0, 10))

        ttk.Checkbutton(
            row1,
            text="次回起動以降も自動更新を維持する",
            variable=self.persist_auto_run,
            command=self._on_persist_toggled,
        ).pack(side="left", padx=(0, 16))

        ttk.Radiobutton(row1, text="間隔", variable=self.sched_type, value="interval", command=self._on_sched_type_changed).pack(side="left")
        ttk.Radiobutton(row1, text="毎日", variable=self.sched_type, value="daily", command=self._on_sched_type_changed).pack(side="left", padx=(6, 0))
        ttk.Radiobutton(row1, text="毎週", variable=self.sched_type, value="weekly", command=self._on_sched_type_changed).pack(side="left", padx=(6, 0))
        ttk.Radiobutton(row1, text="毎月", variable=self.sched_type, value="monthly", command=self._on_sched_type_changed).pack(side="left", padx=(6, 0))

        self.lbl_next_run = ttk.Label(row1, text="次回実行: --")
        self.lbl_next_run.pack(side="right")

        row2 = ttk.Frame(sched_frame)
        row2.pack(fill="x")

        self.lbl_interval_pre = ttk.Label(row2, text="間隔:")
        self.lbl_interval_pre.pack(side="left")
        self.spn_interval = ttk.Spinbox(row2, from_=1, to=999999, textvariable=self.interval_val, width=7, command=self._on_sched_value_changed)
        self.spn_interval.pack(side="left", padx=(4, 4))
        self.spn_interval.bind("<FocusOut>", lambda e: self._on_sched_value_changed())
        self.spn_interval.bind("<Return>", lambda e: self._on_sched_value_changed())

        self.cmb_unit = ttk.Combobox(row2, textvariable=self.interval_unit, values=["秒", "分", "時間"], state="readonly", width=5)
        self.cmb_unit.pack(side="left", padx=(0, 14))
        self.cmb_unit.bind("<<ComboboxSelected>>", lambda e: self._on_sched_value_changed())

        self.lbl_weekday = ttk.Label(row2, text="曜日:")
        self.lbl_weekday.pack(side="left")
        self.cmb_weekday = ttk.Combobox(row2, textvariable=self.sched_weekday, values=WEEKDAYS_JP, state="readonly", width=4)
        self.cmb_weekday.pack(side="left", padx=(4, 14))
        self.cmb_weekday.bind("<<ComboboxSelected>>", lambda e: self._on_sched_value_changed())

        self.lbl_day = ttk.Label(row2, text="日:")
        self.lbl_day.pack(side="left")
        self.spn_day = ttk.Spinbox(row2, from_=1, to=31, textvariable=self.sched_day, width=4, command=self._on_sched_value_changed)
        self.spn_day.pack(side="left", padx=(4, 8))
        self.spn_day.bind("<FocusOut>", lambda e: self._on_sched_value_changed())
        self.spn_day.bind("<Return>", lambda e: self._on_sched_value_changed())

        self.chk_clamp = ttk.Checkbutton(row2, text="月末繰り上げ", variable=self.sched_clamp_eom, command=self._on_sched_value_changed)
        self.chk_clamp.pack(side="left", padx=(0, 14))

        self.lbl_time = ttk.Label(row2, text="時刻(HH:MM):")
        self.lbl_time.pack(side="left")
        self.ent_time = ttk.Entry(row2, textvariable=self.sched_time, width=7)
        self.ent_time.pack(side="left", padx=(4, 0))
        attach_entry_context_menu(self.ent_time)
        self.ent_time.bind("<FocusOut>", lambda e: self._on_sched_value_changed())
        self.ent_time.bind("<Return>", lambda e: self._on_sched_value_changed())

        tree_frame = ttk.Frame(self, padding=(10, 4, 10, 4))
        tree_frame.pack(fill="both", expand=True)

        columns = ("state", "name", "kind", "src", "dst", "mode", "md5", "auto", "test")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=9)
        self.tree.heading("state", text="状態")
        self.tree.heading("name", text="ジョブ名")
        self.tree.heading("kind", text="種別")
        self.tree.heading("src", text="同期元")
        self.tree.heading("dst", text="同期先")
        self.tree.heading("mode", text="方式")
        self.tree.heading("md5", text="MD5")
        self.tree.heading("auto", text="自動対象")
        self.tree.heading("test", text="テスト実行")

        self.tree.column("state", width=70, anchor="center")
        self.tree.column("name", width=140, anchor="w")
        self.tree.column("kind", width=75, anchor="center")
        self.tree.column("src", width=205, anchor="w")
        self.tree.column("dst", width=205, anchor="w")
        self.tree.column("mode", width=100, anchor="center")
        self.tree.column("md5", width=60, anchor="center")
        self.tree.column("auto", width=75, anchor="center")
        self.tree.column("test", width=85, anchor="center")

        sb_y = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb_y.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb_y.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self._edit_job())

        self.tree_menu = tk.Menu(self.tree, tearoff=0)
        self.tree_menu.add_command(label="実行", command=self._run_selected_job)
        self.tree_menu.add_command(label="編集", command=self._edit_job)
        self.tree_menu.add_separator()
        self.tree_menu.add_command(label="上へ移動", command=lambda: self._move_job(-1))
        self.tree_menu.add_command(label="下へ移動", command=lambda: self._move_job(1))
        self.tree_menu.add_separator()
        self.tree_menu.add_command(label="削除", command=self._delete_job)
        self.tree.bind("<Button-3>", self._on_tree_right_click)

        log_frame = ttk.LabelFrame(self, text="実行ログ", padding=6)
        log_frame.pack(fill="both", expand=True, padx=10, pady=(4, 6))

        self.txt_log = scrolledtext.ScrolledText(log_frame, height=10, state="disabled", wrap="none", font=("Consolas", 9))
        self.txt_log.pack(fill="both", expand=True)

        status_bar = ttk.Frame(self, padding=(10, 0, 10, 8))
        status_bar.pack(fill="x")
        self.lbl_status = ttk.Label(status_bar, text="待機中")
        self.lbl_status.pack(side="left")
        ttk.Button(status_bar, text="ログフォルダを開く", command=self._open_log_dir).pack(side="right")
        self.btn_delete_logs = ttk.Button(status_bar, text="ログファイルを削除", command=self._delete_log_files)
        self.btn_delete_logs.pack(side="right", padx=(0, 6))

    def _format_job_state(self, job: dict, idx: int) -> str:
        if self.is_running and self.active_job_index == idx:
            return "実行中"
        return "待機" if job.get("auto_run") else "停止"

    def _on_tree_right_click(self, event):
        row_id = self.tree.identify_row(event.y)
        if row_id:
            self.tree.selection_set(row_id)
            self.tree.focus(row_id)
            idx = self._get_selected_index()
            self.tree_menu.entryconfigure(
                "上へ移動",
                state="normal" if (idx is not None and idx > 0) else "disabled",
            )
            self.tree_menu.entryconfigure(
                "下へ移動",
                state="normal" if (idx is not None and idx < len(self.jobs) - 1) else "disabled",
            )
            self.tree_menu.tk_popup(event.x_root, event.y_root)

    def _on_sched_type_changed(self, save: bool = True):
        stype = self.sched_type.get()
        is_interval = (stype == "interval")
        is_daily = (stype == "daily")
        is_weekly = (stype == "weekly")
        is_monthly = (stype == "monthly")

        self.spn_interval.configure(state="normal" if is_interval else "disabled")
        self.cmb_unit.configure(state="readonly" if is_interval else "disabled")
        self.cmb_weekday.configure(state="readonly" if is_weekly else "disabled")
        self.spn_day.configure(state="normal" if is_monthly else "disabled")
        self.chk_clamp.configure(state="normal" if is_monthly else "disabled")
        self.ent_time.configure(state="normal" if (is_daily or is_weekly or is_monthly) else "disabled")

        if save:
            self._save_config()
            if self.auto_enabled.get():
                self._schedule_next_run(from_now=datetime.now())

    def _on_sched_value_changed(self):
        self._save_config()
        if self.auto_enabled.get():
            self._schedule_next_run(from_now=datetime.now())

    def _on_persist_toggled(self):
        if self.persist_auto_run.get():
            self._saved_auto_enabled = bool(self.auto_enabled.get())
            self._append_log("次回起動以降も自動更新を維持する設定を有効にしました。")
        else:
            self._saved_auto_enabled = False
            self._append_log("次回起動以降も自動更新を維持する設定を無効にしました。")
        self._save_config()

    def _on_auto_toggled(self):
        if self.auto_enabled.get():
            if not any(j.get("auto_run") for j in self.jobs):
                messagebox.showinfo("自動更新", "「自動更新の対象に含める」がオンのジョブがありません。")
            self._schedule_next_run(from_now=datetime.now())
            self._append_log("自動更新を有効にしました。")
        else:
            self.next_run_at = None
            self.lbl_next_run.configure(text="次回実行: --")
            self._append_log("自動更新を停止しました。")

        if self.persist_auto_run.get():
            self._saved_auto_enabled = bool(self.auto_enabled.get())
            self._save_config()

    def _compute_next_run(self, now: datetime) -> datetime | None:
        stype = self.sched_type.get()
        if stype == "interval":
            try:
                val = max(1, int(self.interval_val.get()))
            except Exception:
                val = 300
            unit = self.interval_unit.get()
            seconds = val if unit == "秒" else val * 60 if unit == "分" else val * 3600
            return now + timedelta(seconds=seconds)

        parsed = parse_hhmm(self.sched_time.get())
        if parsed is None:
            return None
        hh, mm = parsed

        if stype == "daily":
            candidate = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if candidate <= now:
                candidate += timedelta(days=1)
            return candidate

        if stype == "weekly":
            target_wd = WEEKDAYS_JP.index(self.sched_weekday.get()) if self.sched_weekday.get() in WEEKDAYS_JP else 5
            days_ahead = (target_wd - now.weekday()) % 7
            candidate = (now + timedelta(days=days_ahead)).replace(hour=hh, minute=mm, second=0, microsecond=0)
            if candidate <= now:
                candidate += timedelta(days=7)
            return candidate

        if stype == "monthly":
            try:
                day_pref = max(1, min(31, int(self.sched_day.get())))
            except Exception:
                day_pref = 1
            clamp = bool(self.sched_clamp_eom.get())

            year, month = now.year, now.month
            for _ in range(24):
                max_day = calendar.monthrange(year, month)[1]
                if day_pref <= max_day:
                    actual_day = day_pref
                elif clamp:
                    actual_day = max_day
                else:
                    actual_day = None

                if actual_day is not None:
                    candidate = datetime(year, month, actual_day, hh, mm, 0)
                    if candidate > now:
                        return candidate

                if month == 12:
                    year += 1
                    month = 1
                else:
                    month += 1

        return None

    def _schedule_next_run(self, from_now: datetime):
        nxt = self._compute_next_run(from_now)
        self.next_run_at = nxt
        if nxt:
            self.lbl_next_run.configure(text=f"次回実行: {nxt.strftime('%Y-%m-%d %H:%M:%S')}")
        else:
            self.lbl_next_run.configure(text="次回実行: 時刻指定を確認してください")

    def _tick_timer(self):
        if self.auto_enabled.get() and not self.is_running and self.next_run_at is not None:
            now = datetime.now()
            if now >= self.next_run_at:
                target_items = [(i, j) for i, j in enumerate(self.jobs) if j.get("auto_run")]
                self._schedule_next_run(from_now=now)
                if target_items:
                    self._start_worker(target_items, trigger="自動更新")

        if not self._exiting:
            self.after(1000, self._tick_timer)

    def _refresh_job_tree(self):
        sel = self.tree.selection()
        for item in self.tree.get_children():
            self.tree.delete(item)
        for idx, job in enumerate(self.jobs):
            state_text = self._format_job_state(job, idx)
            is_file = (job.get("target_kind") == "file")
            kind_text = "ファイル" if is_file else "フォルダ"
            mode_text = "追加・更新" if (is_file or job.get("mode") != "mirror") else "ミラー"
            md5_text = "ON" if job.get("verify_md5") else "-"
            auto_text = "○" if job.get("auto_run") else "-"
            test_text = "ON" if job.get("dry_run") else "OFF"
            self.tree.insert("", "end", iid=str(idx), values=(
                state_text,
                job.get("name", ""),
                kind_text,
                job.get("src", ""),
                job.get("dst", ""),
                mode_text,
                md5_text,
                auto_text,
                test_text,
            ))
        valid_sel = [s for s in sel if self.tree.exists(s)]
        if valid_sel:
            self.tree.selection_set(valid_sel)

    def _get_selected_index(self) -> int | None:
        sel = self.tree.selection()
        if not sel:
            return None
        try:
            return int(sel[0])
        except ValueError:
            return None

    def _add_job(self):
        dlg = JobDialog(self)
        if dlg.result:
            self.jobs.append(dlg.result)
            self._save_config()
            self._refresh_job_tree()
            self._append_log(f"ジョブを追加しました: {dlg.result['name']}")

    def _edit_job(self):
        idx = self._get_selected_index()
        if idx is None or not (0 <= idx < len(self.jobs)):
            messagebox.showinfo("選択なし", "編集するジョブを選択してください。")
            return
        dlg = JobDialog(self, self.jobs[idx])
        if dlg.result:
            self.jobs[idx] = dlg.result
            self._save_config()
            self._refresh_job_tree()
            self._append_log(f"ジョブを更新しました: {dlg.result['name']}")

    def _delete_job(self):
        idx = self._get_selected_index()
        if idx is None or not (0 <= idx < len(self.jobs)):
            messagebox.showinfo("選択なし", "削除するジョブを選択してください。")
            return
        target = self.jobs[idx]
        if messagebox.askyesno("削除確認", f"ジョブ「{target.get('name', '')}」を削除しますか？"):
            self.jobs.pop(idx)
            self._save_config()
            self._refresh_job_tree()
            self._append_log(f"ジョブを削除しました: {target.get('name', '')}")

    def _move_job(self, delta: int):
        idx = self._get_selected_index()
        if idx is None:
            return
        new_idx = idx + delta
        if not (0 <= new_idx < len(self.jobs)):
            return
        self.jobs[idx], self.jobs[new_idx] = self.jobs[new_idx], self.jobs[idx]
        self._save_config()
        self._refresh_job_tree()
        self.tree.selection_set(str(new_idx))
        self.tree.focus(str(new_idx))

    def _run_selected_job(self):
        idx = self._get_selected_index()
        if idx is None or not (0 <= idx < len(self.jobs)):
            messagebox.showinfo("選択なし", "実行するジョブを選択してください。")
            return
        self._start_worker([(idx, self.jobs[idx])], trigger="手動実行(選択)")

    def _run_auto_jobs(self):
        auto_items = [(i, j) for i, j in enumerate(self.jobs) if j.get("auto_run")]
        if not auto_items:
            messagebox.showinfo("自動実行ジョブなし", "「自動更新の対象に含める」がオンのジョブがありません。")
            return
        self._start_worker(auto_items, trigger="手動実行(自動対象)")

    def _run_all_jobs(self):
        if not self.jobs:
            messagebox.showinfo("ジョブなし", "実行できるジョブがありません。")
            return
        self._start_worker(list(enumerate(self.jobs)), trigger="手動実行(全件)")

    def _request_stop(self):
        if self.is_running:
            self.stop_requested = True
            self._emit_detail_log("停止要求を受け付けました。現在の処理後に停止します...")

    def _update_tray_menu(self):
        if self.tray_icon is not None:
            try:
                self.tray_icon.update_menu()
            except Exception:
                pass

    def _start_worker(self, job_items: list[tuple[int, dict]], trigger: str):
        if self.is_running:
            self._append_log("別の同期処理が実行中のためスキップしました。")
            return

        self.is_running = True
        self.stop_requested = False
        self.active_job_index = None
        self._set_controls_running(True)
        self._refresh_job_tree()
        self._update_tray_menu()
        self.lbl_status.configure(text=f"実行中 ({trigger})...")

        th = threading.Thread(target=self._worker_loop, args=(job_items, trigger), daemon=True)
        th.start()

    def _set_controls_running(self, running: bool):
        state_normal = "disabled" if running else "normal"
        self.btn_run_selected.configure(state=state_normal)
        self.btn_run_auto.configure(state=state_normal)
        self.btn_run_all.configure(state=state_normal)
        self.btn_delete_logs.configure(state=state_normal)
        self.btn_stop.configure(state="normal" if running else "disabled")

    def _emit_detail_log(self, line: str, file_lines: list[str] | None = None):
        if file_lines is not None:
            file_lines.append(line)
        if not self._exiting:
            self.after(0, self._append_log, line)

    def _set_active_job_index(self, idx: int | None):
        self.active_job_index = idx
        self._refresh_job_tree()

    def _worker_loop(self, job_items: list[tuple[int, dict]], trigger: str):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_path = LOG_DIR / f"sync_{stamp}.log"
        lines: list[str] = []

        self._emit_detail_log(
            f"=== {APP_TITLE} {APP_VERSION} 開始 ({trigger}) : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===",
            lines,
        )

        try:
            for idx, job in job_items:
                if self.stop_requested:
                    self._emit_detail_log("[停止] ユーザー要求により残りのジョブを中止しました。", lines)
                    break
                if not self._exiting:
                    self.after(0, self._set_active_job_index, idx)
                self._execute_one_job(job, lines)
        finally:
            self._emit_detail_log(
                f"=== 終了 : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===",
                lines,
            )
            try:
                with log_path.open("w", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
            except Exception as e:
                if not self._exiting:
                    self.after(0, self._append_log, f"[エラー] ログファイルの書き込みに失敗しました: {e}")

            if not self._exiting:
                self.after(0, self._finish_worker, log_path, len(lines))

    def _finish_worker(self, log_path: Path, line_count: int):
        self.is_running = False
        self.stop_requested = False
        self.active_job_index = None
        self._set_controls_running(False)
        self._refresh_job_tree()
        self._update_tray_menu()
        self.lbl_status.configure(text="待機中")
        self._append_log(f"完了しました（ログ行数: {line_count} / 保存先: {log_path.name}）")

    def _classify_copy_action(self, src_file: Path, dst_file: Path, verify_md5: bool) -> tuple[str | None, str]:
        """コピーが必要なら ('新規' または '更新', 理由) を返し、不要なら (None, 'スキップ') を返す。"""
        if not dst_file.exists():
            return "新規", "同期先に存在しない"
        try:
            src_stat = src_file.stat()
            dst_stat = dst_file.stat()
        except OSError as e:
            return "更新", f"属性取得エラー({e})"

        if src_stat.st_size != dst_stat.st_size:
            return "更新", "サイズ相違"
        if int(src_stat.st_mtime) > int(dst_stat.st_mtime) + 1:
            return "更新", "更新日時が新しい"
        if verify_md5:
            try:
                if calc_file_md5(src_file) != calc_file_md5(dst_file):
                    return "更新", "MD5ハッシュ相違"
            except OSError as e:
                return "更新", f"MD5計算エラー({e})"
        return None, "スキップ"

    def _execute_file_job(self, name: str, src_file: Path, dst_file: Path, verify_md5: bool, dry_run: bool, file_lines: list[str]):
        mode_label = "テスト実行" if dry_run else "本番"
        prefix_test = "[TEST]" if dry_run else ""

        self._emit_detail_log(
            f"--- ジョブ(ファイル): {name} | 元: {src_file} -> 先: {dst_file} | {mode_label} ---",
            file_lines,
        )

        if not src_file.exists() or not src_file.is_file():
            self._emit_detail_log(f"[エラー][原因:対象なし/パス] 同期元ファイルが存在しません: {src_file}", file_lines)
            self._emit_detail_log(f"[集計] {name}: 新規=0, 更新=0, 削除=0, エラー=1", file_lines)
            return

        created = 0
        updated = 0
        errors = 0

        action, reason = self._classify_copy_action(src_file, dst_file, verify_md5)
        if action is not None:
            if dry_run:
                if action == "新規":
                    created += 1
                else:
                    updated += 1
                self._emit_detail_log(f"{prefix_test}[{action}][{reason}] {src_file} -> {dst_file}", file_lines)
            else:
                try:
                    dst_file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_file, dst_file)
                    if action == "新規":
                        created += 1
                    else:
                        updated += 1
                    self._emit_detail_log(f"[{action}][{reason}] {src_file} -> {dst_file}", file_lines)
                except Exception as e:
                    errors += 1
                    cause = classify_os_error_reason(e)
                    self._emit_detail_log(f"[エラー][{action}失敗][原因:{cause}] {src_file} -> {dst_file}: {e}", file_lines)

        self._emit_detail_log(
            f"[集計] {name}: 新規={created}, 更新={updated}, 削除=0, エラー={errors}",
            file_lines,
        )

    def _execute_one_job(self, job: dict, file_lines: list[str]):
        name = job.get("name", "名称未設定")
        kind = job.get("target_kind")
        src_root = Path(job.get("src", ""))
        dst_root = Path(job.get("dst", ""))
        verify_md5 = bool(job.get("verify_md5", False))
        dry_run = bool(job.get("dry_run", True))

        if kind == "file" or (kind is None and src_root.exists() and src_root.is_file()):
            self._execute_file_job(name, src_root, dst_root, verify_md5, dry_run, file_lines)
            return

        mode = "mirror" if job.get("mode") == "mirror" else "add_update"
        delete_missing = (mode == "mirror")
        mode_label = "テスト実行" if dry_run else "本番"
        prefix_test = "[TEST]" if dry_run else ""

        self._emit_detail_log(
            f"--- ジョブ: {name} | 元: {src_root} -> 先: {dst_root} | 方式: {mode} | {mode_label} ---",
            file_lines,
        )

        if not src_root.exists() or not src_root.is_dir():
            self._emit_detail_log(f"[エラー][原因:対象なし/パス] 同期元フォルダが存在しません: {src_root}", file_lines)
            self._emit_detail_log(f"[集計] {name}: 新規=0, 更新=0, 削除=0, エラー=1", file_lines)
            return

        created = 0
        updated = 0
        deleted = 0
        errors = 0

        if not dst_root.exists():
            if dry_run:
                self._emit_detail_log(f"{prefix_test}[新規][フォルダ] {dst_root}", file_lines)
            else:
                try:
                    dst_root.mkdir(parents=True, exist_ok=True)
                    self._emit_detail_log(f"[新規][フォルダ] {dst_root}", file_lines)
                except Exception as e:
                    errors += 1
                    cause = classify_os_error_reason(e)
                    self._emit_detail_log(f"[エラー][フォルダ作成失敗][原因:{cause}] {dst_root}: {e}", file_lines)
                    self._emit_detail_log(
                        f"[集計] {name}: 新規={created}, 更新={updated}, 削除={deleted}, エラー={errors}",
                        file_lines,
                    )
                    return

        for current_root, dirs, files in os.walk(src_root):
            if self.stop_requested:
                self._emit_detail_log("[停止] 処理中に停止要求がありました。", file_lines)
                break

            cur_path = Path(current_root)
            rel_path = cur_path.relative_to(src_root)
            target_dir = dst_root / rel_path

            for d in dirs:
                d_target = target_dir / d
                if not d_target.exists():
                    if dry_run:
                        self._emit_detail_log(f"{prefix_test}[新規][フォルダ] {d_target}", file_lines)
                    else:
                        try:
                            d_target.mkdir(parents=True, exist_ok=True)
                            self._emit_detail_log(f"[新規][フォルダ] {d_target}", file_lines)
                        except Exception as e:
                            errors += 1
                            cause = classify_os_error_reason(e)
                            self._emit_detail_log(f"[エラー][フォルダ作成失敗][原因:{cause}] {d_target}: {e}", file_lines)

            for fname in files:
                if self.stop_requested:
                    break
                s_file = cur_path / fname
                d_file = target_dir / fname

                action, reason = self._classify_copy_action(s_file, d_file, verify_md5)
                if action is None:
                    continue

                if dry_run:
                    if action == "新規":
                        created += 1
                    else:
                        updated += 1
                    self._emit_detail_log(f"{prefix_test}[{action}][{reason}] {s_file} -> {d_file}", file_lines)
                else:
                    try:
                        d_file.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(s_file, d_file)
                        if action == "新規":
                            created += 1
                        else:
                            updated += 1
                        self._emit_detail_log(f"[{action}][{reason}] {s_file} -> {d_file}", file_lines)
                    except Exception as e:
                        errors += 1
                        cause = classify_os_error_reason(e)
                        self._emit_detail_log(f"[エラー][{action}失敗][原因:{cause}] {s_file} -> {d_file}: {e}", file_lines)

        if delete_missing and not self.stop_requested and dst_root.exists():
            for current_root, dirs, files in os.walk(dst_root, topdown=False):
                if self.stop_requested:
                    break
                cur_path = Path(current_root)
                rel_path = cur_path.relative_to(dst_root)
                src_corresp_dir = src_root / rel_path

                for fname in files:
                    d_file = cur_path / fname
                    s_file = src_corresp_dir / fname
                    if not s_file.exists():
                        if dry_run:
                            deleted += 1
                            self._emit_detail_log(f"{prefix_test}[削除][ファイル] {d_file}", file_lines)
                        else:
                            try:
                                d_file.unlink()
                                deleted += 1
                                self._emit_detail_log(f"[削除][ファイル] {d_file}", file_lines)
                            except Exception as e:
                                errors += 1
                                cause = classify_os_error_reason(e)
                                self._emit_detail_log(f"[エラー][ファイル削除失敗][原因:{cause}] {d_file}: {e}", file_lines)

                for dname in dirs:
                    d_dir = cur_path / dname
                    s_dir = src_corresp_dir / dname
                    if not s_dir.exists():
                        if dry_run:
                            deleted += 1
                            self._emit_detail_log(f"{prefix_test}[削除][フォルダ] {d_dir}", file_lines)
                        else:
                            try:
                                shutil.rmtree(d_dir)
                                deleted += 1
                                self._emit_detail_log(f"[削除][フォルダ] {d_dir}", file_lines)
                            except Exception as e:
                                errors += 1
                                cause = classify_os_error_reason(e)
                                self._emit_detail_log(f"[エラー][フォルダ削除失敗][原因:{cause}] {d_dir}: {e}", file_lines)

        self._emit_detail_log(
            f"[集計] {name}: 新規={created}, 更新={updated}, 削除={deleted}, エラー={errors}",
            file_lines,
        )

    def _append_log(self, text: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", f"[{ts}] {text}\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _delete_log_files(self):
        if self.is_running:
            messagebox.showwarning("実行中", "同期処理の実行中はログファイルを削除できません。")
            return

        LOG_DIR.mkdir(parents=True, exist_ok=True)
        log_files = [p for p in LOG_DIR.glob("*.log") if p.is_file()]
        if not log_files:
            messagebox.showinfo("ログなし", "削除対象のログファイルはありません。")
            return

        if not messagebox.askyesno(
            "ログファイル削除の確認",
            f"保存されているログファイル {len(log_files)} 件を削除しますか？\n（フォルダ: {LOG_DIR}）",
        ):
            return

        deleted_count = 0
        failed_count = 0
        for lf in log_files:
            try:
                lf.unlink()
                deleted_count += 1
            except Exception as e:
                failed_count += 1
                self._append_log(f"[エラー] ログ削除失敗 ({lf.name}): {e}")

        self._append_log(f"ログファイルを削除しました: {deleted_count} 件（失敗: {failed_count} 件）")
        if failed_count:
            messagebox.showwarning(
                "一部削除失敗",
                f"{deleted_count} 件を削除しましたが、{failed_count} 件を削除できませんでした。",
            )

    def _open_log_dir(self):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(LOG_DIR))
        except Exception as e:
            messagebox.showerror("エラー", f"ログフォルダを開けませんでした:\n{e}")

    def restore_from_tray(self):
        self.deiconify()
        self.state("normal")
        self.lift()
        self.focus_force()

    def exit_from_tray(self):
        if self.is_running:
            self.restore_from_tray()
            if not messagebox.askyesno("終了確認", "同期処理が実行中です。停止して終了しますか？"):
                return
            self.stop_requested = True
        self._exiting = True
        self._save_config()
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        self.destroy()

    def _on_close(self):
        self._save_config()
        if self.tray_enabled:
            self.withdraw()
            return
        self._exiting = True
        self.destroy()


if __name__ == "__main__":
    app = FileSincerApp()
    app.mainloop()