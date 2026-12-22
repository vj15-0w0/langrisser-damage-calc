#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Langrisser Mobile Damage Calculator — Standalone Database Updater (No Python Required when frozen).
Supports both a clean dark-themed Windows GUI (default on double-click) and --cli mode.
"""

import json
import os
import queue
import sys
import threading
import traceback
import webbrowser
from pathlib import Path

import extract_game_data as egd
import extract_icons as ei

APP_TITLE = "夢幻模擬戰 — 資料庫一鍵更新工具"
CONFIG_PATH = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LangrisserCalcUpdater" / "config.json"


def is_valid_game_dir(path: str | Path) -> bool:
    if not path:
        return False
    p = Path(path)
    if not p.is_dir():
        return False
    candidates = [
        p / "client" / "Langrisser_Data" / "il2cpp_data" / "Metadata" / "global-metadata.dat",
        p / "Langrisser_Data" / "il2cpp_data" / "Metadata" / "global-metadata.dat",
        p / "il2cpp_data" / "Metadata" / "global-metadata.dat",
    ]
    return any(c.is_file() for c in candidates)


def load_saved_game_dir() -> str:
    try:
        if CONFIG_PATH.is_file():
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            val = cfg.get("game_dir", "")
            if is_valid_game_dir(val):
                return val
    except Exception:
        pass
    return ""


def save_game_dir(game_dir: str) -> None:
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(
            json.dumps({"game_dir": game_dir}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def detect_game_dir(cli_hint: str = "") -> str:
    if cli_hint and is_valid_game_dir(cli_hint):
        return str(Path(cli_hint).resolve())

    saved = load_saved_game_dir()
    if saved:
        return saved

    home = Path.home()
    candidates = [
        home / "Desktop" / "LangrisserPc",
        Path("C:/LangrisserPc"),
        Path("D:/LangrisserPc"),
        Path("E:/LangrisserPc"),
        Path("C:/Program Files (x86)/LangrisserPc"),
        Path("C:/Program Files/LangrisserPc"),
        Path("C:/Games/LangrisserPc"),
        Path("D:/Games/LangrisserPc"),
        Path("E:/Games/LangrisserPc"),
    ]
    for c in candidates:
        if is_valid_game_dir(c):
            return str(c.resolve())

    # Search Windows Uninstall Registry keys
    if sys.platform == "win32":
        try:
            import winreg

            roots = [
                (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            ]
            for hive, subkey in roots:
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        count = winreg.QueryInfoKey(key)[0]
                        for i in range(count):
                            try:
                                name = winreg.EnumKey(key, i)
                                with winreg.OpenKey(key, name) as app_key:
                                    disp = ""
                                    try:
                                        disp = str(winreg.QueryValueEx(app_key, "DisplayName")[0])
                                    except OSError:
                                        pass
                                    if "夢幻模擬戰" in disp or "Langrisser" in disp or "langrisser" in name.lower():
                                        for val_name in ("InstallLocation", "DisplayIcon"):
                                            try:
                                                raw = str(winreg.QueryValueEx(app_key, val_name)[0]).strip('"')
                                                if "," in raw:
                                                    raw = raw.split(",")[0]
                                                p = Path(raw)
                                                if p.is_file():
                                                    p = p.parent
                                                for probe in (p, p.parent):
                                                    if is_valid_game_dir(probe):
                                                        return str(probe.resolve())
                                            except OSError:
                                                pass
                            except OSError:
                                continue
                except OSError:
                    continue
        except Exception:
            pass

    return str(home / "Desktop" / "LangrisserPc")


def run_update_pipeline(
    game_dir: str,
    out_dir: str | Path,
    do_data: bool = True,
    do_icons: bool = True,
    force_icons: bool = False,
) -> None:
    out_path = Path(out_dir).resolve()
    if not is_valid_game_dir(game_dir):
        raise FileNotFoundError(
            f"找不到夢幻模擬戰 PC 版資料（global-metadata.dat）：\n{game_dir}\n"
            "請確認已選擇正確的 LangrisserPc 資料夾。"
        )
    save_game_dir(str(Path(game_dir).resolve()))

    if do_data:
        print("=" * 56)
        print("[1/2] 提取遊戲數值資料庫 (英雄 / 裝備 / 技能 / 士兵)")
        print("=" * 56)
        egd.run_extract(game_dir=game_dir, out_dir=out_path)

    if do_icons:
        print()
        print("=" * 56)
        mode_txt = "強制覆寫全部圖示" if force_icons else "僅補齊缺少的新圖示"
        print(f"[2/2] 提取英雄與技能縮圖 ({mode_txt})")
        print("=" * 56)
        ei.run_extract_icons(
            game_dir=game_dir,
            out_dir=out_path,
            only_missing=not force_icons,
        )

    print()
    print("[OK] 全部更新完成！現在可以直接開啟計算器網頁。")


class _QueueStream:
    def __init__(self, q: queue.Queue):
        self._q = q

    def write(self, text: str) -> int:
        if text:
            self._q.put(("log", text))
        return len(text)

    def flush(self) -> None:
        pass


def launch_gui(initial_game_dir: str = "") -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox

    root = tk.Tk()
    root.title(APP_TITLE)
    root.geometry("760x560")
    root.minsize(660, 480)
    root.configure(bg="#0f1420")

    BG = "#0f1420"
    CARD = "#182032"
    BORDER = "#2a3550"
    TEXT = "#e8eef9"
    MUTED = "#94a3b8"
    GOLD = "#f0b94b"
    GREEN = "#34d399"
    RED = "#f87171"

    app_dir = egd._default_app_dir()
    game_var = tk.StringVar(value=detect_game_dir(initial_game_dir))
    out_var = tk.StringVar(value=str(app_dir))
    do_data_var = tk.BooleanVar(value=True)
    do_icons_var = tk.BooleanVar(value=True)
    force_icons_var = tk.BooleanVar(value=False)
    status_var = tk.StringVar(value="")

    msg_queue: queue.Queue = queue.Queue()
    running = {"flag": False}

    # Header
    hdr = tk.Frame(root, bg=BG)
    hdr.pack(fill="x", padx=18, pady=(16, 10))
    tk.Label(
        hdr,
        text="⚔️ 夢幻模擬戰 — 資料庫一鍵更新工具",
        bg=BG,
        fg=TEXT,
        font=("Microsoft JhengHei UI", 14, "bold"),
    ).pack(anchor="w")
    tk.Label(
        hdr,
        text="免安裝 Python · 自動讀取 PC 版與熱更新快取，同步更新數值資料庫、縮圖與單檔計算器",
        bg=BG,
        fg=MUTED,
        font=("Microsoft JhengHei UI", 9),
    ).pack(anchor="w", pady=(2, 0))

    # Path card
    card = tk.Frame(root, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
    card.pack(fill="x", padx=18, pady=6)

    def make_path_row(parent, label_text, var, browse_title):
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(
            row,
            text=label_text,
            bg=CARD,
            fg=TEXT,
            width=14,
            anchor="w",
            font=("Microsoft JhengHei UI", 9, "bold"),
        ).pack(side="left")
        entry = tk.Entry(
            row,
            textvariable=var,
            bg="#0c111b",
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightbackground=BORDER,
            highlightthickness=1,
            font=("Consolas", 9),
        )
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8), ipady=4)

        def browse():
            chosen = filedialog.askdirectory(title=browse_title, initialdir=var.get() or str(Path.home()))
            if chosen:
                var.set(chosen)
                refresh_game_badge()

        tk.Button(
            row,
            text="瀏覽...",
            command=browse,
            bg="#26324d",
            fg=TEXT,
            activebackground="#334366",
            activeforeground=TEXT,
            relief="flat",
            padx=10,
            pady=3,
            cursor="hand2",
            font=("Microsoft JhengHei UI", 9),
        ).pack(side="right")

    make_path_row(card, "遊戲目錄：", game_var, "選擇夢幻模擬戰 PC 版資料夾 (LangrisserPc)")

    badge_lbl = tk.Label(card, textvariable=status_var, bg=CARD, fg=GREEN, font=("Microsoft JhengHei UI", 9))
    badge_lbl.pack(anchor="w", padx=126, pady=(0, 4))

    def refresh_game_badge(*_):
        if is_valid_game_dir(game_var.get()):
            status_var.set("✅ 已偵測到夢幻模擬戰 PC 版遊戲檔案")
            badge_lbl.configure(fg=GREEN)
        else:
            status_var.set("⚠️ 尚未找到 global-metadata.dat，請點「瀏覽」選擇 LangrisserPc 資料夾")
            badge_lbl.configure(fg=RED)

    game_var.trace_add("write", refresh_game_badge)
    refresh_game_badge()

    make_path_row(card, "輸出目錄：", out_var, "選擇計算器所在資料夾")

    # Options row
    opt_frame = tk.Frame(card, bg=CARD)
    opt_frame.pack(fill="x", padx=14, pady=(8, 12))

    cb_style = dict(
        bg=CARD,
        fg=TEXT,
        selectcolor="#0c111b",
        activebackground=CARD,
        activeforeground=TEXT,
        font=("Microsoft JhengHei UI", 9),
    )
    tk.Checkbutton(opt_frame, text="更新遊戲數值資料庫 (.js / .json / 單檔 HTML)", variable=do_data_var, **cb_style).pack(anchor="w")
    tk.Checkbutton(opt_frame, text="同步提取缺少的英雄與技能圖示 (icons/*.webp)", variable=do_icons_var, **cb_style).pack(anchor="w")
    tk.Checkbutton(opt_frame, text="強制覆寫全部圖示（通常不需要勾選）", variable=force_icons_var, **cb_style).pack(anchor="w")

    # Action buttons
    btn_row = tk.Frame(root, bg=BG)
    btn_row.pack(fill="x", padx=18, pady=(8, 8))

    def open_calc():
        out_p = Path(out_var.get())
        for fname in ("langrisser_damage_calc.html", "index.html", "langrisser_damage_calc_standalone.html"):
            target = out_p / fname
            if target.is_file():
                webbrowser.open(target.as_uri())
                return
        messagebox.showinfo("找不到計算器網頁", f"在輸出目錄中找不到計算器 HTML：\n{out_p}")

    def start_update():
        if running["flag"]:
            return
        gdir = game_var.get().strip()
        odir = out_var.get().strip()
        if not do_data_var.get() and not do_icons_var.get():
            messagebox.showwarning("未勾選項目", "請至少勾選一項更新內容。")
            return
        if not is_valid_game_dir(gdir):
            messagebox.showerror(
                "遊戲目錄不正確",
                f"在以下路徑找不到夢幻模擬戰 PC 版資料：\n{gdir}\n\n請點擊「瀏覽...」選擇 LangrisserPc 資料夾。",
            )
            return

        running["flag"] = True
        run_btn.configure(state="disabled", text="⏳ 正在更新中，請稍候...")
        log_box.configure(state="normal")
        log_box.delete("1.0", "end")
        log_box.configure(state="disabled")

        def worker():
            old_out, old_err = sys.stdout, sys.stderr
            stream = _QueueStream(msg_queue)
            sys.stdout = stream
            sys.stderr = stream
            try:
                run_update_pipeline(
                    game_dir=gdir,
                    out_dir=odir,
                    do_data=do_data_var.get(),
                    do_icons=do_icons_var.get(),
                    force_icons=force_icons_var.get(),
                )
                msg_queue.put(("done", True))
            except Exception as ex:
                print(f"\n❌ 更新失敗：{ex}")
                traceback.print_exc()
                msg_queue.put(("done", False))
            finally:
                sys.stdout = old_out
                sys.stderr = old_err

        threading.Thread(target=worker, daemon=True).start()

    run_btn = tk.Button(
        btn_row,
        text="🚀 開始更新資料庫",
        command=start_update,
        bg=GOLD,
        fg="#111827",
        activebackground="#f5c96b",
        activeforeground="#111827",
        relief="flat",
        padx=18,
        pady=7,
        cursor="hand2",
        font=("Microsoft JhengHei UI", 10, "bold"),
    )
    run_btn.pack(side="left")

    open_btn = tk.Button(
        btn_row,
        text="🌐 開啟計算器",
        command=open_calc,
        bg="#26324d",
        fg=TEXT,
        activebackground="#334366",
        activeforeground=TEXT,
        relief="flat",
        padx=14,
        pady=7,
        cursor="hand2",
        font=("Microsoft JhengHei UI", 10),
    )
    open_btn.pack(side="left", padx=(10, 0))

    # Log area
    log_wrap = tk.Frame(root, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
    log_wrap.pack(fill="both", expand=True, padx=18, pady=(4, 16))
    scroll = tk.Scrollbar(log_wrap)
    scroll.pack(side="right", fill="y")
    log_box = tk.Text(
        log_wrap,
        bg="#0b0f19",
        fg="#cbd5e1",
        relief="flat",
        font=("Consolas", 9),
        yscrollcommand=scroll.set,
        state="disabled",
        wrap="word",
        padx=10,
        pady=8,
    )
    log_box.pack(fill="both", expand=True)
    scroll.configure(command=log_box.yview)

    def append_log(text: str):
        log_box.configure(state="normal")
        log_box.insert("end", text)
        log_box.see("end")
        log_box.configure(state="disabled")

    append_log("準備就緒。確認上方遊戲目錄正確後，點擊「🚀 開始更新資料庫」即可。\n")

    def poll_queue():
        try:
            while True:
                kind, payload = msg_queue.get_nowait()
                if kind == "log":
                    append_log(payload)
                elif kind == "done":
                    running["flag"] = False
                    run_btn.configure(state="normal", text="🚀 開始更新資料庫")
                    if payload:
                        messagebox.showinfo("更新完成", "資料庫已更新完成！\n現在可以直接點擊「開啟計算器」使用最新資料。")
                    else:
                        messagebox.showerror("更新失敗", "更新過程發生錯誤，請查看下方日誌訊息。")
        except queue.Empty:
            pass
        root.after(80, poll_queue)

    root.after(80, poll_queue)
    root.mainloop()


def main() -> None:
    args = sys.argv[1:]
    if "--cli" in args:
        for stream_name in ("stdout", "stderr"):
            s = getattr(sys, stream_name, None)
            if s is None:
                setattr(sys, stream_name, open(os.devnull, "w", encoding="utf-8"))
            elif hasattr(s, "reconfigure"):
                try:
                    s.reconfigure(encoding="utf-8", errors="replace")
                except Exception:
                    pass
        clean = [a for a in args if not a.startswith("--")]
        game_dir = detect_game_dir(clean[0] if len(clean) >= 1 else "")
        out_dir = clean[1] if len(clean) >= 2 else str(egd._default_app_dir())
        do_icons = "--no-icons" not in args
        force_icons = "--force-icons" in args
        run_update_pipeline(
            game_dir=game_dir,
            out_dir=out_dir,
            do_data=True,
            do_icons=do_icons,
            force_icons=force_icons,
        )
        return

    initial_game_dir = args[0] if args else ""
    launch_gui(initial_game_dir)


if __name__ == "__main__":
    main()
