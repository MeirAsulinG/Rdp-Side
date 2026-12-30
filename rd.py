import base64
import ctypes
import json
import os
import shutil
import subprocess
import sys
from ctypes import wintypes
import tkinter as tk
from tkinter import filedialog, messagebox

try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mycompany.rdpmanager.sidebar.19")
except Exception:
    pass


def get_app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = get_app_dir()
DATA_FILE = os.path.join(APP_DIR, "connections_v2.json")
LEGACY_RDP_V2 = os.path.join(APP_DIR, "rdp_connections_v2.json")
LEGACY_RDP_V1 = os.path.join(APP_DIR, "rdp_connections.json")
LEGACY_SSH_V2 = os.path.join(APP_DIR, "ssh_connections_v2.json")


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def encrypt_password(plain_text: str) -> str:
    if not plain_text:
        return ""
    data_in = plain_text.encode("utf-8")
    buf = ctypes.create_string_buffer(data_in)
    blob_in = DATA_BLOB(len(data_in), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    if ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
    ):
        try:
            return base64.b64encode(ctypes.string_at(blob_out.pbData, blob_out.cbData)).decode("utf-8")
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)
    return ""


def decrypt_password(encrypted_b64: str) -> str:
    if not encrypted_b64:
        return ""
    try:
        enc_bytes = base64.b64decode(encrypted_b64)
        buf = ctypes.create_string_buffer(enc_bytes)
        blob_in = DATA_BLOB(len(enc_bytes), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        blob_out = DATA_BLOB()
        if ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
        ):
            try:
                return ctypes.string_at(blob_out.pbData, blob_out.cbData).decode("utf-8")
            finally:
                ctypes.windll.kernel32.LocalFree(blob_out.pbData)
    except Exception:
        pass
    return ""


class CardTooltip:
    def __init__(self, root):
        self.root = root
        self.tip = None
        self.after_id = None

    def schedule(self, widget, text, delay=400):
        self.cancel()
        self.after_id = self.root.after(delay, lambda: self.show(widget, text))

    def show(self, widget, text):
        if self.tip or not widget.winfo_exists():
            return
        x = widget.winfo_rootx() + 10
        y = widget.winfo_rooty() + widget.winfo_height() + 4
        self.tip = tw = tk.Toplevel(self.root)
        tw.wm_overrideredirect(True)
        tw.wm_attributes("-topmost", True)
        tw.wm_geometry(f"+{x}+{y}")
        brd = tk.Frame(tw, bg="#89b4fa", padx=1, pady=1)
        brd.pack()
        tk.Label(
            brd,
            text=text,
            bg="#181825",
            fg="#cdd6f4",
            font=("Segoe UI", 8),
            justify="left",
            padx=8,
            pady=5,
        ).pack()

    def cancel(self):
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


class TabStrip(tk.Canvas):
    def __init__(
        self,
        parent,
        tabs,
        on_change,
        bg_bar="#141420",
        bg_active="#11111b",
        bg_inactive="#1c1c2c",
        border_color="#313244",
    ):
        super().__init__(parent, height=40, bg=bg_bar, highlightthickness=0, bd=0)
        self.tabs = tabs
        self.on_change = on_change
        self.bg_bar = bg_bar
        self.bg_active = bg_active
        self.bg_inactive = bg_inactive
        self.border_color = border_color
        self.active_key = tabs[0][0]
        self.hover_key = None
        self.counts = {k: 0 for k, _, _ in tabs}
        self._rects = {}

        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def set_active(self, key):
        self.active_key = key
        self.redraw()

    def set_counts(self, counts: dict):
        self.counts.update(counts)
        self.redraw()

    def _round_top_poly(self, x1, y1, x2, y2, r=8):
        return [
            x1, y2,
            x1, y1 + r,
            x1 + r, y1,
            x2 - r, y1,
            x2, y1 + r,
            x2, y2,
        ]

    def redraw(self):
        self.delete("all")
        w = max(self.winfo_width(), 200)
        h = self.winfo_height() or 40
        pad_x = 12
        gap = 6
        usable = w - pad_x * 2 - gap * (len(self.tabs) - 1)
        tab_w = usable / len(self.tabs)

        self.create_line(0, h - 1, w, h - 1, fill=self.border_color, width=1)

        self._rects.clear()
        for i, (key, label, accent) in enumerate(self.tabs):
            x1 = pad_x + i * (tab_w + gap)
            x2 = x1 + tab_w
            is_active = key == self.active_key
            is_hover = key == self.hover_key

            y1 = 4 if is_active else 9
            y2 = h
            fill = self.bg_active if is_active else ("#25253a" if is_hover else self.bg_inactive)
            outline = accent if is_active else self.border_color

            poly = self._round_top_poly(x1, y1, x2, y2, r=8)
            self.create_polygon(poly, fill=fill, outline=outline, width=1)

            if is_active:
                self.create_line(x1 + 6, y1 + 1, x2 - 6, y1 + 1, fill=accent, width=2)
                self.create_line(x1 + 1, h - 1, x2 - 1, h - 1, fill=self.bg_active, width=2)

            cnt = self.counts.get(key, 0)
            txt = f"{label}  ({cnt})"
            fg = "#ffffff" if is_active else ("#cdd6f4" if is_hover else "#9399b2")
            self.create_text(
                (x1 + x2) / 2,
                (y1 + y2) / 2 + (1 if is_active else 0),
                text=txt,
                fill=fg,
                font=("Segoe UI", 9, "bold"),
            )
            self._rects[key] = (x1, y1, x2, y2)

    def _hit_test(self, x, y):
        for key, (x1, y1, x2, y2) in self._rects.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                return key
        return None

    def _on_motion(self, e):
        hit = self._hit_test(e.x, e.y)
        if hit != self.hover_key:
            self.hover_key = hit
            self.configure(cursor="hand2" if hit else "")
            self.redraw()

    def _on_leave(self, e):
        if self.hover_key is not None:
            self.hover_key = None
            self.configure(cursor="")
            self.redraw()

    def _on_click(self, e):
        hit = self._hit_test(e.x, e.y)
        if hit and hit != self.active_key:
            self.active_key = hit
            self.redraw()
            self.on_change(hit)


class RDPManagerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("RDP & SSH Pro Sidebar v7.3 By Meir Asulin")
        base_path = getattr(sys, "_MEIPASS", APP_DIR)
        icon_path = os.path.join(base_path, "rdp.ico")
        if os.path.exists(icon_path):
            self.root.iconbitmap(icon_path)

        self.root.geometry("425x880+15+10")
        self.root.configure(bg="#11111b")
        self.root.resizable(False, True)

        self.bg_main, self.bg_card, self.bg_sel = "#11111b", "#1e1e2e", "#2b2b40"
        self.fg_main, self.fg_sub = "#cdd6f4", "#a6adc8"
        self.c_blue, self.c_green, self.c_red, self.c_yel, self.c_purp = (
            "#89b4fa",
            "#a6e3a1",
            "#f38ba8",
            "#f9e2af",
            "#cba6f7",
        )

        self.active_tab = "rdp"
        self.selected_idx = {"rdp": None, "ssh": None}
        self.tooltip = CardTooltip(self.root)
        self.connections = self.load_all_data()

        self.setup_ui()
        self.render_cards()

    def setup_ui(self):
        hdr = tk.Frame(self.root, bg="#181825", height=52)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        cmd_b = self.make_btn(
            hdr,
            "⚡ Cmd As Admin",
            "#3a2618",
            self.c_yel,
            "#ffd166",
            "#1f180b",
            self.open_cmd_admin,
            px=9,
            py=2,
            font=("Segoe UI", 8, "bold"),
        )
        cmd_b.pack(side="left", padx=(12, 4), pady=13)
        cmd_b.bind("<Enter>", lambda e: self.tooltip.schedule(cmd_b, "Open Command Prompt as Administrator", 200), add="+")
        cmd_b.bind("<Leave>", lambda e: self.tooltip.cancel(), add="+")

        run_b = self.make_win_run_btn(hdr, self.open_run_dialog)
        run_b.pack(side="left", padx=(0, 4), pady=13)
        run_b.bind("<Enter>", lambda e: self.tooltip.schedule(run_b, "Open Windows Run dialog (Win+R)", 200), add="+")
        run_b.bind("<Leave>", lambda e: self.tooltip.cancel(), add="+")

        self.make_btn(
            hdr,
            "📥 Import",
            "#1e2d47",
            self.c_blue,
            "#5c9eff",
            "#0b1320",
            self.import_backup,
            px=8,
            py=2,
            font=("Segoe UI", 8, "bold"),
        ).pack(side="right", padx=(4, 12), pady=13)
        self.make_btn(
            hdr,
            "📤 Export",
            "#312947",
            self.c_purp,
            "#cba6f7",
            "#11111b",
            self.export_backup,
            px=8,
            py=2,
            font=("Segoe UI", 8, "bold"),
        ).pack(side="right", padx=2, pady=13)

        tab_bar = tk.Frame(self.root, bg="#141420")
        tab_bar.pack(fill="x")
        self.tab_strip = TabStrip(
            tab_bar,
            tabs=[("rdp", "🖥️ RDP", self.c_blue), ("ssh", "🔐 SSH", self.c_purp)],
            on_change=self.switch_tab,
            bg_bar="#141420",
            bg_active=self.bg_main,
            bg_inactive="#1c1c2c",
            border_color="#313244",
        )
        self.tab_strip.pack(fill="x")

        bar = tk.Frame(self.root, bg=self.bg_main)
        bar.pack(fill="x", padx=14, pady=(10, 6))

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.render_cards())
        s_box = tk.Entry(
            bar,
            textvariable=self.search_var,
            bg=self.bg_card,
            fg=self.fg_main,
            insertbackground="#fff",
            relief="flat",
            font=("Segoe UI", 9),
            justify="left",
        )
        s_box.pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 6))

        up_b = self.make_btn(
            bar, "▲", "#163828", "#6ef7a7", "#40d98c", "#081c12", lambda: self.move_item(-1), px=8, py=3, font=("Segoe UI", 9, "bold")
        )
        up_b.pack(side="left", padx=2)
        up_b.bind("<Enter>", lambda e: self.tooltip.schedule(up_b, "Move Selected Up (Right-click card to select)", 200), add="+")
        up_b.bind("<Leave>", lambda e: self.tooltip.cancel(), add="+")

        dn_b = self.make_btn(
            bar, "▼", "#163828", "#6ef7a7", "#40d98c", "#081c12", lambda: self.move_item(1), px=8, py=3, font=("Segoe UI", 9, "bold")
        )
        dn_b.pack(side="left", padx=2)
        dn_b.bind("<Enter>", lambda e: self.tooltip.schedule(dn_b, "Move Selected Down (Right-click card to select)", 200), add="+")
        dn_b.bind("<Leave>", lambda e: self.tooltip.cancel(), add="+")

        dup_b = self.make_btn(
            bar, "📋 Duplicate", "#312947", self.c_purp, "#cba6f7", "#11111b", self.dup_item, px=11, py=3, font=("Segoe UI", 8, "bold")
        )
        dup_b.pack(side="right", padx=(4, 0))
        dup_b.bind("<Enter>", lambda e: self.tooltip.schedule(dup_b, "Duplicate Selected Connection (Right-click card to select)", 200), add="+")
        dup_b.bind("<Leave>", lambda e: self.tooltip.cancel(), add="+")

        wrap = tk.Frame(self.root, bg=self.bg_main)
        wrap.pack(fill="both", expand=True, padx=10, pady=4)
        self.canvas = tk.Canvas(wrap, bg=self.bg_main, highlightthickness=0)
        sb = tk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview, bg=self.bg_card, troughcolor=self.bg_main)
        self.cards_frame = tk.Frame(self.canvas, bg=self.bg_main)
        self.cards_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas_win = self.canvas.create_window((0, 0), window=self.cards_frame, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self.canvas_win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind_all(
            "<MouseWheel>",
            lambda e: (self.tooltip.cancel(), self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")),
        )

        bf = tk.Frame(self.root, bg="#181825", pady=12, padx=14)
        bf.pack(fill="x")
        self.add_btn_border = self.make_btn(
            bf,
            "➕ Add New Server",
            "#1e3a2f",
            self.c_green,
            "#40d98c",
            "#0b1913",
            lambda: self.open_modal(False),
            font=("Segoe UI", 10, "bold"),
            py=8,
        )
        self.add_btn_border.pack(fill="x")
        self.add_btn_widget = self.add_btn_border.winfo_children()[0]
        self._refresh_tab_styles()

    def _refresh_tab_styles(self):
        if hasattr(self, "tab_strip"):
            self.tab_strip.set_active(self.active_tab)
            self.tab_strip.set_counts(
                {
                    "rdp": len(self.connections["rdp"]),
                    "ssh": len(self.connections["ssh"]),
                }
            )

    def switch_tab(self, tab_key: str):
        if tab_key == self.active_tab:
            return
        self.tooltip.cancel()
        self.active_tab = tab_key
        self._refresh_tab_styles()
        if hasattr(self, "add_btn_widget"):
            self.add_btn_widget.configure(
                text="➕ Add New Server" if tab_key == "rdp" else "➕ Add SSH Host"
            )
        self.canvas.yview_moveto(0)
        self.render_cards()

    def current_list(self):
        return self.connections[self.active_tab]

    def current_selected(self):
        return self.selected_idx[self.active_tab]

    def set_current_selected(self, val):
        self.selected_idx[self.active_tab] = val

    def open_cmd_admin(self):
        self.tooltip.cancel()
        try:
            rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", None, APP_DIR, 1)
            if rc <= 32:
                messagebox.showerror("CMD Admin Error", f"Failed to launch CMD as Administrator (code {rc}).")
        except Exception as e:
            messagebox.showerror("CMD Admin Error", f"Failed to launch CMD as Administrator:\n{e}")

    def open_run_dialog(self):
        self.tooltip.cancel()
        try:
            rc = ctypes.windll.shell32.ShellExecuteW(None, "open", "rundll32.exe", "shell32.dll,#61", None, 1)
            if rc <= 32:
                messagebox.showerror("Run Dialog Error", f"Failed to open Run dialog (code {rc}).")
        except Exception as e:
            messagebox.showerror("Run Dialog Error", f"Failed to open Run dialog:\n{e}")

    def make_win_run_btn(self, p, cmd):
        border = tk.Frame(p, bg=self.c_blue, padx=1, pady=1)
        wrap = tk.Frame(border, bg="#1c2b3a", cursor="hand2")
        wrap.pack(fill="both", expand=True)

        c = tk.Canvas(wrap, width=16, height=16, bg="#1c2b3a", highlightthickness=0, bd=0, cursor="hand2")
        c.pack(side="left", padx=(7, 3), pady=3)

        rects = [
            c.create_rectangle(1, 1, 7, 7, fill=self.c_blue, outline=""),
            c.create_rectangle(9, 1, 15, 7, fill=self.c_blue, outline=""),
            c.create_rectangle(1, 9, 7, 15, fill=self.c_blue, outline=""),
            c.create_rectangle(9, 9, 15, 15, fill=self.c_blue, outline=""),
        ]
        lbl = tk.Label(
            wrap,
            text="+ R",
            bg="#1c2b3a",
            fg=self.c_blue,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            padx=2,
        )
        lbl.pack(side="left", padx=(0, 7))

        def on_click(e=None):
            cmd()

        def on_enter(e=None):
            border.configure(bg="#ffffff")
            wrap.configure(bg="#5c9eff")
            c.configure(bg="#5c9eff")
            lbl.configure(bg="#5c9eff", fg="#0b1320")
            for r in rects:
                c.itemconfigure(r, fill="#0b1320")

        def on_leave(e=None):
            border.configure(bg=self.c_blue)
            wrap.configure(bg="#1c2b3a")
            c.configure(bg="#1c2b3a")
            lbl.configure(bg="#1c2b3a", fg=self.c_blue)
            for r in rects:
                c.itemconfigure(r, fill=self.c_blue)

        for w in (wrap, c, lbl):
            w.bind("<Button-1>", on_click)
            w.bind("<Enter>", on_enter)
            w.bind("<Leave>", on_leave)

        return border

    def make_btn(self, p, txt, bg, fg, h_bg, h_fg, cmd, font=("Segoe UI", 9, "bold"), px=10, py=5):
        border = tk.Frame(p, bg=fg, padx=1, pady=1)
        b = tk.Button(
            border,
            text=txt,
            bg=bg,
            fg=fg,
            font=font,
            relief="flat",
            padx=px,
            pady=py,
            cursor="hand2",
            activebackground=h_bg,
            activeforeground=h_fg,
            command=cmd,
        )
        b.pack(fill="both", expand=True)
        b.bind("<Enter>", lambda e: (b.configure(bg=h_bg, fg=h_fg), border.configure(bg="#ffffff")))
        b.bind("<Leave>", lambda e: (b.configure(bg=bg, fg=fg), border.configure(bg=fg)))
        return border

    def toggle_multimon(self, idx, var):
        self.connections["rdp"][idx]["multimon"] = bool(var.get())
        self.save_data()

    def render_cards(self):
        self._refresh_tab_styles()
        self.tooltip.cancel()
        for w in self.cards_frame.winfo_children():
            w.destroy()
        q = self.search_var.get().strip().lower()
        items = self.current_list()
        sel_idx = self.current_selected()
        is_ssh = self.active_tab == "ssh"

        for idx, c in enumerate(items):
            if q and q not in c["name"].lower() and q not in c["ip"].lower():
                continue
            is_sel = idx == sel_idx

            if is_ssh:
                has_auth = bool(c.get("key_path")) or bool(c.get("enc_pass"))
                norm_bg = self.bg_sel if is_sel else self.bg_card
                norm_border = "#ffffff" if is_sel else (self.c_purp if has_auth else self.c_blue)
                hover_bg = "#cba6f7" if has_auth else "#5c9eff"
                hover_fg = "#11111b" if has_auth else "#0b1320"
                auth_badge = "🔑" if c.get("key_path") else ("🔒" if c.get("enc_pass") else "")
                port = c.get("port", 22)
                sub_raw = f"{c['ip']}:{port} • {c['user'] or 'root'}"
                tip_text = (
                    f"SSH: {c['name']}\nHost: {c['ip']}:{port}\nUser: {c['user'] or 'root'}\n"
                    f"Auth: {'Key' if c.get('key_path') else ('Password' if c.get('enc_pass') else 'Interactive')}\n"
                    "(Click to connect, Right-click to select for Move/Duplicate)"
                )
            else:
                has_enc = bool(c.get("enc_pass"))
                norm_bg = self.bg_sel if is_sel else self.bg_card
                norm_border = "#ffffff" if is_sel else (self.c_green if has_enc else self.c_blue)
                hover_bg = "#40d98c" if has_enc else "#5c9eff"
                hover_fg = "#0b1913" if has_enc else "#0b1320"
                auth_badge = "🔑" if has_enc else ""
                sub_raw = f"{c['ip']} • {c['user'] or 'No user'}"
                tip_text = (
                    f"Server: {c['name']}\nHost: {c['ip']}\nUser: {c['user'] or 'None'}\n"
                    "(Click to connect, Right-click to select for Move/Duplicate)"
                )

            outer = tk.Frame(self.cards_frame, bg=norm_border, padx=1, pady=1)
            outer.pack(fill="x", padx=4, pady=4)
            card = tk.Frame(outer, bg=norm_bg)
            card.pack(fill="both", expand=True)

            stripe = tk.Frame(card, bg=norm_border, width=5)
            stripe.pack(side="left", fill="y")

            actions = tk.Frame(card, bg=norm_bg, padx=6)
            actions.pack(side="right", fill="y")

            edit_wrap = tk.Frame(actions, bg=self.c_yel, padx=1, pady=1)
            edit_wrap.pack(side="right", pady=10, padx=(4, 2))
            edit_btn = tk.Button(
                edit_wrap,
                text="✏️ Edit",
                bg="#362e1e",
                fg=self.c_yel,
                font=("Segoe UI", 8, "bold"),
                relief="flat",
                padx=7,
                pady=3,
                cursor="hand2",
                activebackground="#ffd166",
                activeforeground="#1f180b",
                command=lambda i=idx: self.open_modal(True, i),
            )
            edit_btn.pack()

            edit_btn.bind(
                "<Enter>",
                lambda e, b=edit_btn, w=edit_wrap: (
                    self.tooltip.cancel(),
                    b.configure(bg="#ffd166", fg="#1f180b"),
                    w.configure(bg="#ffffff"),
                ),
            )
            edit_btn.bind(
                "<Leave>",
                lambda e, b=edit_btn, w=edit_wrap: (
                    b.configure(bg="#362e1e", fg=self.c_yel),
                    w.configure(bg=self.c_yel),
                ),
            )

            chk = None
            if not is_ssh:
                is_mm = bool(c.get("multimon", False))
                mm_var = tk.BooleanVar(value=is_mm)
                chk = tk.Checkbutton(
                    actions,
                    variable=mm_var,
                    bg=norm_bg,
                    activebackground=norm_bg,
                    selectcolor="#11111b",
                    fg=self.c_blue,
                    activeforeground=self.c_blue,
                    cursor="hand2",
                    command=lambda i=idx, v=mm_var: self.toggle_multimon(i, v),
                )
                chk.pack(side="right", padx=(2, 2))
                chk.bind(
                    "<Enter>",
                    lambda e, w=chk: self.tooltip.schedule(w, "🖥️ Use all my monitors for the remote session", delay=150),
                )
                chk.bind("<Leave>", lambda e: self.tooltip.cancel())

            body = tk.Frame(card, bg=norm_bg, padx=8, pady=8, cursor="hand2")
            body.pack(side="left", fill="both", expand=True)

            disp_name = c["name"] if len(c["name"]) <= 23 else c["name"][:21] + "..."
            disp_sub = sub_raw if len(sub_raw) <= 32 else sub_raw[:30] + "..."

            top_r = tk.Frame(body, bg=norm_bg)
            top_r.pack(fill="x")
            lbl_n = tk.Label(
                top_r,
                text=disp_name,
                bg=norm_bg,
                fg="#ffffff" if is_sel else self.fg_main,
                font=("Segoe UI", 10, "bold"),
                anchor="w",
            )
            lbl_n.pack(side="left")
            lbl_lock = tk.Label(
                top_r, text=auth_badge, bg=norm_bg, fg=norm_border, font=("Segoe UI", 8, "bold")
            )
            lbl_lock.pack(side="left", padx=(4, 0))

            lbl_ip = tk.Label(body, text=disp_sub, bg=norm_bg, fg=self.fg_sub, font=("Segoe UI", 8), anchor="w")
            lbl_ip.pack(fill="x", pady=(2, 0))

            click_widgets = [body, top_r, lbl_n, lbl_lock, lbl_ip]

            def bind_card(
                i=idx,
                w_list=click_widgets,
                o_box=outer,
                s_bar=stripe,
                c_box=card,
                a_box=actions,
                cb=chk,
                l_n=lbl_n,
                l_l=lbl_lock,
                l_i=lbl_ip,
                n_bg=norm_bg,
                n_brd=norm_border,
                h_bg=hover_bg,
                h_fg=hover_fg,
                sel=is_sel,
                t_txt=tip_text,
                badge_fg=norm_border,
            ):
                def on_e(e):
                    o_box.configure(bg="#ffffff")
                    s_bar.configure(bg="#ffffff")
                    c_box.configure(bg=h_bg)
                    a_box.configure(bg=h_bg)
                    if cb:
                        cb.configure(bg=h_bg, activebackground=h_bg)
                    for w in w_list:
                        w.configure(bg=h_bg)
                    l_n.configure(fg=h_fg)
                    l_l.configure(fg=h_fg)
                    l_i.configure(fg=h_fg)
                    self.tooltip.schedule(o_box, t_txt)

                def on_l(e):
                    o_box.configure(bg=n_brd)
                    s_bar.configure(bg=n_brd)
                    c_box.configure(bg=n_bg)
                    a_box.configure(bg=n_bg)
                    if cb:
                        cb.configure(bg=n_bg, activebackground=n_bg)
                    for w in w_list:
                        w.configure(bg=n_bg)
                    l_n.configure(fg="#ffffff" if sel else self.fg_main)
                    l_l.configure(fg=badge_fg)
                    l_i.configure(fg=self.fg_sub)
                    self.tooltip.cancel()

                def on_c(e):
                    self.tooltip.cancel()
                    self.set_current_selected(i)
                    if self.active_tab == "ssh":
                        self.connect_ssh()
                    else:
                        self.connect_rdp()

                def on_r(e):
                    self.tooltip.cancel()
                    cur = self.current_selected()
                    self.set_current_selected(None if cur == i else i)
                    self.render_cards()

                for w in w_list:
                    w.bind("<Enter>", on_e)
                    w.bind("<Leave>", on_l)
                    w.bind("<Button-1>", on_c)
                    w.bind("<Button-3>", on_r)

            bind_card()

    def normalize_rdp_list(self, raw_list):
        normalized = []
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            ip_val = (item.get("ip") or item.get("host") or item.get("address") or item.get("server") or "").strip()
            if not ip_val:
                continue
            normalized.append(
                {
                    "name": (item.get("name") or item.get("title") or item.get("display_name") or ip_val).strip(),
                    "ip": ip_val,
                    "user": (item.get("user") or item.get("username") or "").strip(),
                    "enc_pass": item.get("enc_pass") or "",
                    "multimon": bool(item.get("multimon", False)),
                }
            )
        return normalized

    def normalize_ssh_list(self, raw_list):
        normalized = []
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            ip_val = (item.get("ip") or item.get("host") or item.get("address") or "").strip()
            if not ip_val:
                continue
            try:
                port = int(item.get("port", 22))
            except Exception:
                port = 22
            normalized.append(
                {
                    "name": (item.get("name") or item.get("title") or ip_val).strip(),
                    "ip": ip_val,
                    "port": port,
                    "user": (item.get("user") or item.get("username") or "root").strip(),
                    "key_path": (item.get("key_path") or "").strip(),
                    "enc_pass": item.get("enc_pass") or "",
                }
            )
        return normalized

    def parse_rdp_file(self, filepath):
        ip, user, mm = "", "", False
        for enc in ("utf-16", "utf-8-sig", "cp1255", "latin-1"):
            try:
                with open(filepath, "r", encoding=enc) as f:
                    for line in f:
                        line = line.strip()
                        if line.lower().startswith("full address:s:"):
                            ip = line.split(":", 2)[2].strip()
                        elif line.lower().startswith("username:s:"):
                            user = line.split(":", 2)[2].strip()
                        elif line.lower().startswith("use multimon:i:1"):
                            mm = True
                if ip:
                    break
            except Exception:
                continue
        if not ip:
            return None
        base_name = os.path.splitext(os.path.basename(filepath))[0]
        return {"name": base_name, "ip": ip, "user": user, "enc_pass": "", "multimon": mm}

    def _read_json_safe(self, path):
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                return json.load(f)
        except Exception:
            return None

    def load_all_data(self):
        data = self._read_json_safe(DATA_FILE)
        if isinstance(data, dict):
            return {
                "rdp": self.normalize_rdp_list(data.get("rdp", [])),
                "ssh": self.normalize_ssh_list(data.get("ssh", [])),
            }

        rdp_legacy = self._read_json_safe(LEGACY_RDP_V2)
        if rdp_legacy is None:
            rdp_legacy = self._read_json_safe(LEGACY_RDP_V1)
        ssh_legacy = self._read_json_safe(LEGACY_SSH_V2)

        migrated = {
            "rdp": self.normalize_rdp_list(rdp_legacy if isinstance(rdp_legacy, list) else []),
            "ssh": self.normalize_ssh_list(ssh_legacy if isinstance(ssh_legacy, list) else []),
        }
        if migrated["rdp"] or migrated["ssh"]:
            self.connections = migrated
            self.save_data()
        return migrated

    def save_data(self):
        payload = {
            "version": 2,
            "rdp": self.connections["rdp"],
            "ssh": self.connections["ssh"],
        }
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=4)

    def export_backup(self):
        if not self.connections["rdp"] and not self.connections["ssh"]:
            return messagebox.showwarning("Notice", "No connections to export.")
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("Unified JSON Backup", "*.json")],
            initialfile="RDP_SSH_Backup.json",
        )
        if path:
            self.save_data()
            shutil.copyfile(DATA_FILE, path)
            messagebox.showinfo(
                "Backup Saved",
                f"Exported {len(self.connections['rdp'])} RDP and {len(self.connections['ssh'])} SSH connections to:\n{path}",
            )

    def import_backup(self):
        paths = filedialog.askopenfilenames(
            title="Select Backup / Connection File(s)",
            filetypes=[
                ("All Supported", "*.json *.rdp *.csv *.txt"),
                ("JSON Backup", "*.json"),
                ("Windows RDP Files", "*.rdp"),
                ("CSV / Text", "*.csv *.txt"),
            ],
        )
        if not paths:
            return

        imported = {"rdp": [], "ssh": []}
        try:
            for p in paths:
                ext = os.path.splitext(p)[1].lower()
                if ext == ".json":
                    with open(p, "r", encoding="utf-8-sig") as f:
                        data = json.load(f)
                    if isinstance(data, dict) and ("rdp" in data or "ssh" in data):
                        imported["rdp"].extend(self.normalize_rdp_list(data.get("rdp", [])))
                        imported["ssh"].extend(self.normalize_ssh_list(data.get("ssh", [])))
                    elif isinstance(data, dict) and "connections" in data:
                        imported[self.active_tab].extend(
                            self.normalize_ssh_list(data["connections"])
                            if self.active_tab == "ssh"
                            else self.normalize_rdp_list(data["connections"])
                        )
                    elif isinstance(data, list):
                        imported[self.active_tab].extend(
                            self.normalize_ssh_list(data)
                            if self.active_tab == "ssh"
                            else self.normalize_rdp_list(data)
                        )
                elif ext == ".rdp":
                    item = self.parse_rdp_file(p)
                    if item:
                        imported["rdp"].append(item)
                elif ext in (".csv", ".txt"):
                    with open(p, "r", encoding="utf-8-sig", errors="replace") as f:
                        lines = [l.strip() for l in f if l.strip()]
                    for idx_l, l in enumerate(lines):
                        delim = ";" if ";" in l else ("," if "," in l else ("\t" if "\t" in l else None))
                        parts = [x.strip().strip('"') for x in l.split(delim)] if delim else [l]
                        if idx_l == 0 and parts[0].lower() in ("name", "title", "server", "host", "ip", "type"):
                            continue
                        if self.active_tab == "ssh":
                            if len(parts) == 1:
                                imported["ssh"].append({"name": parts[0], "ip": parts[0], "port": 22, "user": "root", "key_path": "", "enc_pass": ""})
                            else:
                                port = int(parts[3]) if len(parts) >= 4 and parts[3].isdigit() else 22
                                user = parts[2] if len(parts) >= 3 else "root"
                                imported["ssh"].append({"name": parts[0] or parts[1], "ip": parts[1], "port": port, "user": user, "key_path": "", "enc_pass": ""})
                        else:
                            if len(parts) == 1:
                                imported["rdp"].append({"name": parts[0], "ip": parts[0], "user": "", "enc_pass": "", "multimon": False})
                            elif len(parts) >= 2:
                                u = parts[2] if len(parts) >= 3 else ""
                                imported["rdp"].append({"name": parts[0] or parts[1], "ip": parts[1], "user": u, "enc_pass": "", "multimon": False})

            total = len(imported["rdp"]) + len(imported["ssh"])
            if total == 0:
                return messagebox.showwarning("Empty", "No valid connections found in the selected file(s).")

            merge = messagebox.askyesno(
                "Import Mode",
                f"Found {len(imported['rdp'])} RDP and {len(imported['ssh'])} SSH connections.\n"
                "Click YES to merge with existing list, or NO to replace it.",
            )
            if merge:
                self.connections["rdp"].extend(imported["rdp"])
                self.connections["ssh"].extend(imported["ssh"])
            else:
                if imported["rdp"] or imported["ssh"]:
                    self.connections["rdp"] = imported["rdp"]
                    self.connections["ssh"] = imported["ssh"]

            self.selected_idx = {"rdp": None, "ssh": None}
            self.save_data()
            self.render_cards()
            messagebox.showinfo(
                "Import Complete",
                f"Imported {len(imported['rdp'])} RDP and {len(imported['ssh'])} SSH connections.",
            )
        except Exception as e:
            messagebox.showerror("Import Error", f"Failed to import:\n{e}")

    def move_item(self, d):
        sel = self.current_selected()
        items = self.current_list()
        if sel is None:
            return messagebox.showwarning(
                "Notice", "Right-click a card first to select it (white border), then use ▲ / ▼."
            )
        ni = sel + d
        if 0 <= ni < len(items):
            items[sel], items[ni] = items[ni], items[sel]
            self.set_current_selected(ni)
            self.save_data()
            self.render_cards()

    def dup_item(self):
        sel = self.current_selected()
        items = self.current_list()
        if sel is None:
            return messagebox.showwarning(
                "Notice", "Right-click a card first to select it (white border), then click Duplicate."
            )
        orig = items[sel]
        copy_item = dict(orig)
        copy_item["name"] = f"{orig['name']} (Copy)"
        items.insert(sel + 1, copy_item)
        self.set_current_selected(sel + 1)
        self.save_data()
        self.render_cards()

    def open_modal(self, edit=False, idx_override=None):
        self.tooltip.cancel()
        if self.active_tab == "ssh":
            self._open_ssh_modal(edit, idx_override)
        else:
            self._open_rdp_modal(edit, idx_override)

    def _open_rdp_modal(self, edit=False, idx_override=None):
        items = self.connections["rdp"]
        target_idx = idx_override if idx_override is not None else self.selected_idx["rdp"]
        cur = {"name": "", "ip": "", "user": "", "enc_pass": "", "multimon": False}
        if edit:
            if target_idx is None:
                return
            cur = items[target_idx]

        m = tk.Toplevel(self.root)
        m.title("Edit RDP Server" if edit else "New RDP Server")
        m.geometry("320x380")
        m.configure(bg=self.bg_card)
        m.resizable(False, False)
        m.grab_set()
        ents = {}
        for lbl, k, val in [
            ("Display Name:", "name", cur["name"]),
            ("IP Address / Host:", "ip", cur["ip"]),
            ("Username:", "user", cur["user"]),
            ("Password (Encrypted):", "pass", ""),
        ]:
            tk.Label(m, text=lbl, bg=self.bg_card, fg=self.fg_main, font=("Segoe UI", 9, "bold")).pack(
                anchor="w", padx=20, pady=(10, 2)
            )
            e = tk.Entry(
                m,
                bg="#313244",
                fg="#fff",
                insertbackground="#fff",
                relief="flat",
                font=("Segoe UI", 10),
                justify="left",
                show="*" if k == "pass" else "",
            )
            e.insert(0, val)
            e.pack(fill="x", padx=20, ipady=5)
            ents[k] = e

        def save():
            n = ents["name"].get().strip()
            ip = ents["ip"].get().strip()
            u = ents["user"].get().strip()
            pw = ents["pass"].get()
            if not n or not ip:
                return messagebox.showerror("Error", "Display Name and IP Address are required.")
            ep = encrypt_password(pw) if pw else cur.get("enc_pass", "")
            item = {"name": n, "ip": ip, "user": u, "enc_pass": ep, "multimon": bool(cur.get("multimon", False))}
            if edit and target_idx is not None:
                items[target_idx] = item
            else:
                items.append(item)
            self.save_data()
            self.render_cards()
            m.destroy()

        def delete_from_modal():
            if target_idx is not None and messagebox.askyesno("Delete Server", f"Delete '{cur['name']}'?"):
                del items[target_idx]
                self.selected_idx["rdp"] = None
                self.save_data()
                self.render_cards()
                m.destroy()

        self.make_btn(m, "💾 Save Server", "#1e3a2f", "#a6e3a1", "#40d98c", "#0b1913", save, py=8).pack(
            fill="x", padx=20, pady=(16, 6)
        )
        if edit:
            self.make_btn(
                m, "🗑️ Delete Server", "#3d1e29", "#f38ba8", "#ff5c8a", "#1f0a11", delete_from_modal, py=6
            ).pack(fill="x", padx=20, pady=(2, 10))

    def _open_ssh_modal(self, edit=False, idx_override=None):
        items = self.connections["ssh"]
        target_idx = idx_override if idx_override is not None else self.selected_idx["ssh"]
        cur = {"name": "", "ip": "", "port": 22, "user": "root", "key_path": "", "enc_pass": ""}
        if edit:
            if target_idx is None:
                return
            cur = items[target_idx]

        m = tk.Toplevel(self.root)
        m.title("Edit SSH Host" if edit else "New SSH Host")
        m.geometry("350x520")
        m.configure(bg=self.bg_card)
        m.resizable(False, False)
        m.grab_set()

        ents = {}
        fields = [
            ("Display Name:", "name", cur["name"], False),
            ("Host / IP Address:", "ip", cur["ip"], False),
            ("Port:", "port", str(cur.get("port", 22)), False),
            ("Username:", "user", cur.get("user", "root"), False),
            ("Password (Encrypted, optional):", "pass", "", True),
        ]
        for lbl, k, val, is_secret in fields:
            tk.Label(m, text=lbl, bg=self.bg_card, fg=self.fg_main, font=("Segoe UI", 9, "bold")).pack(
                anchor="w", padx=20, pady=(8, 2)
            )
            e = tk.Entry(
                m,
                bg="#313244",
                fg="#fff",
                insertbackground="#fff",
                relief="flat",
                font=("Segoe UI", 10),
                justify="left",
                show="*" if is_secret else "",
            )
            e.insert(0, val)
            e.pack(fill="x", padx=20, ipady=4)
            ents[k] = e

        tk.Label(m, text="Private Key File (optional):", bg=self.bg_card, fg=self.fg_main, font=("Segoe UI", 9, "bold")).pack(
            anchor="w", padx=20, pady=(8, 2)
        )
        key_row = tk.Frame(m, bg=self.bg_card)
        key_row.pack(fill="x", padx=20)
        key_e = tk.Entry(
            key_row, bg="#313244", fg="#fff", insertbackground="#fff", relief="flat", font=("Segoe UI", 9), justify="left"
        )
        key_e.insert(0, cur.get("key_path", ""))
        key_e.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 6))

        def pick_key():
            p = filedialog.askopenfilename(title="Select SSH Private Key")
            if p:
                key_e.delete(0, tk.END)
                key_e.insert(0, p)

        tk.Button(
            key_row,
            text="Browse",
            bg="#312947",
            fg=self.c_purp,
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            padx=8,
            pady=4,
            cursor="hand2",
            command=pick_key,
        ).pack(side="right")

        def save():
            n = ents["name"].get().strip()
            ip = ents["ip"].get().strip()
            u = ents["user"].get().strip() or "root"
            pw = ents["pass"].get()
            kp = key_e.get().strip()
            if not n or not ip:
                return messagebox.showerror("Error", "Display Name and Host/IP are required.")
            try:
                port = int(ents["port"].get().strip() or "22")
                if not (1 <= port <= 65535):
                    raise ValueError()
            except ValueError:
                return messagebox.showerror("Error", "Port must be between 1 and 65535.")
            ep = encrypt_password(pw) if pw else cur.get("enc_pass", "")
            item = {"name": n, "ip": ip, "port": port, "user": u, "key_path": kp, "enc_pass": ep}
            if edit and target_idx is not None:
                items[target_idx] = item
            else:
                items.append(item)
            self.save_data()
            self.render_cards()
            m.destroy()

        def delete_from_modal():
            if target_idx is not None and messagebox.askyesno("Delete SSH Host", f"Delete '{cur['name']}'?"):
                del items[target_idx]
                self.selected_idx["ssh"] = None
                self.save_data()
                self.render_cards()
                m.destroy()

        self.make_btn(m, "💾 Save SSH Host", "#1e3a2f", "#a6e3a1", "#40d98c", "#0b1913", save, py=8).pack(
            fill="x", padx=20, pady=(16, 6)
        )
        if edit:
            self.make_btn(
                m, "🗑️ Delete SSH Host", "#3d1e29", "#f38ba8", "#ff5c8a", "#1f0a11", delete_from_modal, py=6
            ).pack(fill="x", padx=20, pady=(2, 10))

    def _delete_cmdkey(self, target: str):
        try:
            subprocess.run(
                ["cmdkey", f"/delete:{target}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception:
            pass

    def connect_rdp(self):
        idx = self.selected_idx["rdp"]
        if idx is None:
            return
        c = self.connections["rdp"][idx]
        ip, u, ep = c["ip"], c["user"], c.get("enc_pass", "")
        mm_flag = ["/multimon"] if c.get("multimon") else []
        host_only = ip.split(":")[0]
        tgt = f"TERMSRV/{host_only}"

        if ep:
            pw = decrypt_password(ep)
            if pw:
                subprocess.run(
                    ["cmdkey", f"/generic:{tgt}", f"/user:{u}", f"/pass:{pw}"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                subprocess.Popen(["mstsc", f"/v:{ip}"] + mm_flag)
                self.root.after(10000, lambda t=tgt: self._delete_cmdkey(t))
                return
        if u:
            temp_rdp = os.path.join(os.environ.get("TEMP", APP_DIR), "temp_connect.rdp")
            with open(temp_rdp, "w", encoding="utf-8") as f:
                f.write(f"full address:s:{ip}\nusername:s:{u}\n")
                if c.get("multimon"):
                    f.write("use multimon:i:1\n")
            subprocess.Popen(["mstsc", temp_rdp])
        else:
            subprocess.Popen(["mstsc", f"/v:{ip}"] + mm_flag)

    def connect_ssh(self):
        idx = self.selected_idx["ssh"]
        if idx is None:
            return
        c = self.connections["ssh"][idx]
        ip = c["ip"]
        port = int(c.get("port", 22))
        user = c.get("user") or "root"
        key_path = c.get("key_path", "")
        enc_pass = c.get("enc_pass", "")

        ssh_args = ["ssh", "-p", str(port)]
        if key_path:
            ssh_args.extend(["-i", key_path])
        ssh_args.append(f"{user}@{ip}")

        if enc_pass and not key_path:
            pw = decrypt_password(enc_pass)
            if pw:
                self.root.clipboard_clear()
                self.root.clipboard_append(pw)
                self.root.update()
                messagebox.showinfo("SSH Password", "Password copied to clipboard (paste in the SSH terminal).")

        try:
            subprocess.Popen(["cmd.exe", "/k"] + ssh_args, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        except Exception as e:
            messagebox.showerror("SSH Error", f"Failed to launch SSH:\n{e}")


if __name__ == "__main__":
    root = tk.Tk()
    RDPManagerApp(root)
    root.mainloop()