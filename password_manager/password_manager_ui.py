"""Modern dark-themed Tkinter GUI backed by the encrypted PBKDF2/Fernet Vault."""
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from password_manager.audit import DEFAULT_AUDIT_FILE, log_event, read_events
from password_manager.generator import generate_password
from password_manager.password_strength import REQUIREMENTS, is_strong_password
from password_manager.vault import Vault

VAULT_FILE = "vault.json"
AUDIT_FILE = DEFAULT_AUDIT_FILE
AUTO_LOCK_MS = 5 * 60 * 1000
CLIPBOARD_CLEAR_MS = 20 * 1000

BG_DARK = "#0F172A"
CARD_BG = "#1E293B"
ROW_ALT_BG = "#162033"
INPUT_BG = "#0B1220"
BORDER = "#334155"
TEXT_PRIMARY = "#F8FAFC"
TEXT_MUTED = "#94A3B8"
ACCENT = "#10B981"
ACCENT_HOVER = "#059669"
SECONDARY = "#334155"
SECONDARY_HOVER = "#475569"
DANGER = "#EF4444"
DANGER_HOVER = "#DC2626"
WARNING = "#F59E0B"
INFO = "#38BDF8"


def _strength_details(password: str) -> list[tuple[str, bool]]:
    """Return individual password strength rule results for live UI feedback."""
    return [
        ("12+ chars", len(password) >= 12),
        ("Uppercase", any(c.isupper() for c in password)),
        ("Lowercase", any(c.islower() for c in password)),
        ("Number", any(c.isdigit() for c in password)),
        ("Symbol", any(not c.isalnum() and not c.isspace() for c in password)),
    ]


class PasswordManagerUI:
    """GUI for the McSecurity Password Manager using tkinter and Vault."""

    def __init__(
        self,
        root: tk.Tk,
        vault_path: str | Path = VAULT_FILE,
        audit_path: str | Path = AUDIT_FILE,
        idle_timeout_ms: int = AUTO_LOCK_MS,
    ):
        self.root = root
        self.vault_path = Path(vault_path)
        self.audit_path = Path(audit_path)
        self.idle_timeout_ms = idle_timeout_ms

        self.root.title("McSecurity — Password Manager")
        self.root.geometry("840x560")
        self.root.minsize(680, 480)
        self.root.configure(bg=BG_DARK)

        self.vault: Vault | None = None
        self._open_dialogs: list[tk.Toplevel] = []
        self._idle_after_id: str | None = None
        self._clipboard_after_id: str | None = None
        self._last_copied_secret: str | None = None
        self._activity_bound = False

        self._configure_ttk_styles()
        self.show_login_screen()

    def _configure_ttk_styles(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "Vault.Treeview",
            background=INPUT_BG,
            foreground=TEXT_PRIMARY,
            fieldbackground=INPUT_BG,
            borderwidth=0,
            rowheight=32,
            font=("Segoe UI", 10),
        )
        style.map(
            "Vault.Treeview",
            background=[("selected", "#1D4ED8")],
            foreground=[("selected", TEXT_PRIMARY)],
        )
        style.configure(
            "Vault.Treeview.Heading",
            background=CARD_BG,
            foreground=TEXT_MUTED,
            relief="flat",
            borderwidth=0,
            font=("Segoe UI", 9, "bold"),
            padding=(10, 8),
        )
        style.map("Vault.Treeview.Heading", background=[("active", SECONDARY)])
        style.configure(
            "Dark.Vertical.TScrollbar",
            background=SECONDARY,
            troughcolor=INPUT_BG,
            borderwidth=0,
            arrowcolor=TEXT_MUTED,
        )

    def _make_button(
        self,
        parent: tk.Misc,
        text: str,
        command,
        bg: str = SECONDARY,
        hover_bg: str = SECONDARY_HOVER,
        fg: str = TEXT_PRIMARY,
        padx: int = 14,
        pady: int = 7,
        font=("Segoe UI", 9, "bold"),
    ) -> tk.Button:
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=hover_bg,
            activeforeground=fg,
            relief="flat",
            bd=0,
            padx=padx,
            pady=pady,
            font=font,
            cursor="hand2",
        )
        btn.bind("<Enter>", lambda _e: btn.configure(bg=hover_bg))
        btn.bind("<Leave>", lambda _e: btn.configure(bg=bg))
        return btn

    def _make_entry(self, parent: tk.Misc, textvariable: tk.StringVar, show: str = "") -> tk.Entry:
        return tk.Entry(
            parent,
            textvariable=textvariable,
            show=show,
            bg=INPUT_BG,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=INFO,
            font=("Segoe UI", 10),
        )

    def _track_dialog(self, dialog: tk.Toplevel) -> None:
        self._open_dialogs.append(dialog)
        dialog.bind("<Destroy>", lambda e: self._untrack_dialog(dialog) if e.widget is dialog else None)

    def _untrack_dialog(self, dialog: tk.Toplevel) -> None:
        if dialog in self._open_dialogs:
            self._open_dialogs.remove(dialog)

    def _close_open_dialogs(self) -> None:
        for dialog in list(self._open_dialogs):
            try:
                if dialog.winfo_exists():
                    dialog.destroy()
            except tk.TclError:
                pass
        self._open_dialogs.clear()

    def _center_dialog(self, dialog: tk.Toplevel, width: int, height: int) -> None:
        self.root.update_idletasks()
        root_x = self.root.winfo_rootx()
        root_y = self.root.winfo_rooty()
        root_w = self.root.winfo_width() or 840
        root_h = self.root.winfo_height() or 560
        pos_x = max(0, root_x + (root_w - width) // 2)
        pos_y = max(0, root_y + (root_h - height) // 2)
        dialog.geometry(f"{width}x{height}+{pos_x}+{pos_y}")

    def show_login_screen(self) -> None:
        """Display the master password unlock or first-time vault creation screen."""
        self._cancel_idle_timer()
        self.clear_window()

        is_new_vault = not self.vault_path.exists()
        outer = tk.Frame(self.root, bg=BG_DARK)
        outer.pack(fill=tk.BOTH, expand=True)

        card = tk.Frame(
            outer,
            bg=CARD_BG,
            padx=34,
            pady=28,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        card.place(relx=0.5, rely=0.5, anchor=tk.CENTER, width=440)

        tk.Label(
            card,
            text="McSecurity",
            bg=CARD_BG,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", 22, "bold"),
        ).pack(anchor=tk.W)

        subtitle = (
            "First-time setup — create a strong master password to encrypt your new vault."
            if is_new_vault
            else "Vault locked — enter your master password to decrypt your credentials."
        )
        tk.Label(
            card,
            text=subtitle,
            bg=CARD_BG,
            fg=TEXT_MUTED,
            font=("Segoe UI", 9),
            wraplength=370,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(4, 18))

        tk.Label(
            card,
            text="Master Password",
            bg=CARD_BG,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor=tk.W, pady=(0, 4))

        pw_row = tk.Frame(card, bg=CARD_BG)
        pw_row.pack(fill=tk.X, pady=(0, 10))
        self.master_password_var = tk.StringVar()
        self.master_entry = self._make_entry(pw_row, self.master_password_var, show="*")
        self.master_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=7)
        self.master_entry.focus_set()

        self.confirm_password_var = tk.StringVar()
        self.confirm_entry: tk.Entry | None = None
        show_state = {"visible": False}

        def toggle_master_visibility():
            show_state["visible"] = not show_state["visible"]
            mask = "" if show_state["visible"] else "*"
            self.master_entry.configure(show=mask)
            if self.confirm_entry is not None:
                self.confirm_entry.configure(show=mask)
            toggle_btn.configure(text="Hide" if show_state["visible"] else "Show")

        toggle_btn = self._make_button(pw_row, "Show", toggle_master_visibility, padx=10, pady=6)
        toggle_btn.pack(side=tk.LEFT, padx=(8, 0))

        self.login_strength_var = tk.StringVar()
        if is_new_vault:
            tk.Label(
                card,
                text="Confirm Master Password",
                bg=CARD_BG,
                fg=TEXT_PRIMARY,
                font=("Segoe UI", 9, "bold"),
            ).pack(anchor=tk.W, pady=(4, 4))
            self.confirm_entry = self._make_entry(card, self.confirm_password_var, show="*")
            self.confirm_entry.pack(fill=tk.X, ipady=7, pady=(0, 10))
            self.confirm_entry.bind("<Return>", lambda _e: self.login())

            strength_lbl = tk.Label(
                card,
                textvariable=self.login_strength_var,
                bg=CARD_BG,
                fg=TEXT_MUTED,
                font=("Segoe UI", 8),
                wraplength=370,
                justify=tk.LEFT,
            )
            strength_lbl.pack(anchor=tk.W, pady=(0, 10))

            def update_master_strength(*_args):
                pw = self.master_password_var.get()
                checks = _strength_details(pw)
                passed = sum(1 for _, ok in checks if ok)
                missing = [name for name, ok in checks if not ok]
                if not pw:
                    self.login_strength_var.set(f"Strength: 0/5 — {REQUIREMENTS}")
                    strength_lbl.configure(fg=TEXT_MUTED)
                elif not missing:
                    self.login_strength_var.set("Strength: Strong (5/5) — Meets all requirements.")
                    strength_lbl.configure(fg=ACCENT)
                else:
                    self.login_strength_var.set(
                        f"Strength: {passed}/5 — Needs: {', '.join(missing)}"
                    )
                    strength_lbl.configure(fg=WARNING)

            self.master_password_var.trace_add("write", update_master_strength)
            update_master_strength()

        self.login_error_var = tk.StringVar()
        tk.Label(
            card,
            textvariable=self.login_error_var,
            bg=CARD_BG,
            fg=DANGER,
            font=("Segoe UI", 9),
            wraplength=370,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 8))

        btn_label = "Create Encrypted Vault" if is_new_vault else "Unlock Vault"
        self._make_button(
            card,
            btn_label,
            self.login,
            bg=ACCENT,
            hover_bg=ACCENT_HOVER,
            fg="#052E16",
            pady=10,
            font=("Segoe UI", 10, "bold"),
        ).pack(fill=tk.X, pady=(4, 6))

        tk.Label(
            card,
            text="PBKDF2-HMAC-SHA256 (600,000 iterations) • AES-128-CBC + HMAC-SHA256",
            bg=CARD_BG,
            fg=TEXT_MUTED,
            font=("Segoe UI", 8),
        ).pack(anchor=tk.CENTER, pady=(8, 0))

        self.master_entry.bind("<Return>", lambda _e: self.login())

    def login(self) -> bool:
        """Authenticate against Vault or create a new encrypted vault."""
        master_password = self.master_password_var.get()
        if not master_password:
            self.login_error_var.set("Please enter a master password.")
            return False

        is_new_vault = not self.vault_path.exists()
        if is_new_vault:
            if not is_strong_password(master_password):
                self.login_error_var.set(f"Weak master password. {REQUIREMENTS}")
                return False
            confirm = self.confirm_password_var.get()
            if master_password != confirm:
                self.login_error_var.set("Master passwords do not match.")
                return False

        try:
            vault = Vault(self.vault_path, master_password)
            if is_new_vault:
                vault.save()
                log_event("vault_created", interface="gui", details=self.vault_path.name, path=self.audit_path)
            else:
                log_event("login_success", interface="gui", details=self.vault_path.name, path=self.audit_path)
        except ValueError as exc:
            log_event("login_failed", interface="gui", details=str(exc), path=self.audit_path)
            self.login_error_var.set(str(exc))
            self.master_password_var.set("")
            if self.confirm_entry is not None:
                self.confirm_password_var.set("")
            return False
        except OSError as exc:
            log_event("login_failed", interface="gui", details=str(exc), path=self.audit_path)
            self.login_error_var.set(f"Storage error: {exc}")
            return False

        self.vault = vault
        self.master_password_var.set("")
        self.confirm_password_var.set("")
        self.show_main_screen()
        return True

    def show_main_screen(self) -> None:
        """Display the main unlocked password manager dashboard."""
        self.clear_window()
        self._bind_activity_hooks()
        self._reset_idle_timer()

        container = tk.Frame(self.root, bg=BG_DARK, padx=22, pady=18)
        container.pack(fill=tk.BOTH, expand=True)

        # Header
        header = tk.Frame(container, bg=BG_DARK)
        header.pack(fill=tk.X, pady=(0, 14))

        title_col = tk.Frame(header, bg=BG_DARK)
        title_col.pack(side=tk.LEFT)
        tk.Label(
            title_col,
            text="McSecurity Vault",
            bg=BG_DARK,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", 18, "bold"),
        ).pack(anchor=tk.W)
        tk.Label(
            title_col,
            text=f"Encrypted store: {self.vault_path.name}  •  PBKDF2-SHA256",
            bg=BG_DARK,
            fg=TEXT_MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor=tk.W)

        header_actions = tk.Frame(header, bg=BG_DARK)
        header_actions.pack(side=tk.RIGHT)
        self._make_button(
            header_actions,
            "Audit Log",
            self.show_audit_log_dialog,
            bg=SECONDARY,
            hover_bg=SECONDARY_HOVER,
        ).pack(side=tk.LEFT, padx=(0, 8))
        self._make_button(
            header_actions,
            "Lock Vault",
            self.logout,
            bg=DANGER,
            hover_bg=DANGER_HOVER,
        ).pack(side=tk.LEFT)

        # Search + Action Toolbar
        toolbar = tk.Frame(
            container,
            bg=CARD_BG,
            padx=12,
            pady=10,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        toolbar.pack(fill=tk.X, pady=(0, 12))

        tk.Label(
            toolbar,
            text="Search:",
            bg=CARD_BG,
            fg=TEXT_MUTED,
            font=("Segoe UI", 9, "bold"),
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.search_var = tk.StringVar()
        search_entry = self._make_entry(toolbar, self.search_var)
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=5, padx=(0, 10))
        self.search_var.trace_add("write", lambda *_args: self.refresh_services_list())

        self._make_button(
            toolbar,
            "+ Add",
            lambda: self.show_entry_dialog(mode="add"),
            bg=ACCENT,
            hover_bg=ACCENT_HOVER,
            fg="#052E16",
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_button(toolbar, "View", self.view_password).pack(side=tk.LEFT, padx=(0, 6))
        self._make_button(toolbar, "Edit", self.edit_selected_password).pack(side=tk.LEFT, padx=(0, 6))
        self._make_button(toolbar, "Copy", self.copy_selected_password).pack(side=tk.LEFT, padx=(0, 6))
        self._make_button(
            toolbar,
            "Delete",
            self.delete_password,
            bg=DANGER,
            hover_bg=DANGER_HOVER,
        ).pack(side=tk.LEFT)

        # Credentials Treeview Card
        table_card = tk.Frame(
            container,
            bg=CARD_BG,
            padx=1,
            pady=1,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        table_card.pack(fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(table_card, orient=tk.VERTICAL, style="Dark.Vertical.TScrollbar")
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.services_tree = ttk.Treeview(
            table_card,
            columns=("service", "username", "strength"),
            show="headings",
            style="Vault.Treeview",
            yscrollcommand=scrollbar.set,
            selectmode="browse",
        )
        self.services_tree.heading("service", text="Service / Site", anchor=tk.W)
        self.services_tree.heading("username", text="Username / Email", anchor=tk.W)
        self.services_tree.heading("strength", text="Password Strength", anchor=tk.W)

        self.services_tree.column("service", width=250, anchor=tk.W)
        self.services_tree.column("username", width=280, anchor=tk.W)
        self.services_tree.column("strength", width=150, anchor=tk.W)

        self.services_tree.tag_configure("strong_even", background=INPUT_BG, foreground=TEXT_PRIMARY)
        self.services_tree.tag_configure("strong_odd", background=ROW_ALT_BG, foreground=TEXT_PRIMARY)
        self.services_tree.tag_configure("weak_even", background=INPUT_BG, foreground=WARNING)
        self.services_tree.tag_configure("weak_odd", background=ROW_ALT_BG, foreground=WARNING)

        self.services_tree.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.services_tree.yview)

        self.services_tree.bind("<Double-Button-1>", lambda _e: self.view_password())
        self.services_tree.bind("<Return>", lambda _e: self.view_password())

        # Status Bar
        status_bar = tk.Frame(container, bg=BG_DARK)
        status_bar.pack(fill=tk.X, pady=(10, 0))

        self.status_var = tk.StringVar()
        tk.Label(
            status_bar,
            textvariable=self.status_var,
            bg=BG_DARK,
            fg=TEXT_MUTED,
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT)

        idle_mins = max(1, self.idle_timeout_ms // 60_000)
        tk.Label(
            status_bar,
            text=f"Auto-lock: {idle_mins}m idle  •  Clipboard auto-clears in {CLIPBOARD_CLEAR_MS // 1000}s",
            bg=BG_DARK,
            fg=TEXT_MUTED,
            font=("Segoe UI", 8),
        ).pack(side=tk.RIGHT)

        self.refresh_services_list()

    def refresh_services_list(self) -> None:
        """Refresh the credentials table using the current search filter."""
        if self.vault is None:
            return
        for item in self.services_tree.get_children():
            self.services_tree.delete(item)

        query = self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""
        all_sites = self.vault.sites()
        shown = 0
        for site in all_sites:
            entry = self.vault.get(site) or {}
            username = entry.get("username", "")
            password = entry.get("password", "")
            if query and query not in site.lower() and query not in username.lower():
                continue
            strong = is_strong_password(password)
            strength_label = "Strong" if strong else "Weak (Review)"
            parity = "even" if shown % 2 == 0 else "odd"
            tag = f"{'strong' if strong else 'weak'}_{parity}"
            self.services_tree.insert("", tk.END, iid=site, values=(site, username, strength_label), tags=(tag,))
            shown += 1

        if hasattr(self, "status_var"):
            total = len(all_sites)
            if query:
                self.status_var.set(f"Showing {shown} of {total} entries")
            else:
                self.status_var.set(f"Total entries: {total}")

    def _selected_service(self) -> str | None:
        selection = self.services_tree.selection()
        return selection[0] if selection else None

    def show_entry_dialog(self, mode: str = "add", existing_service: str | None = None) -> None:
        """Show a modern modal dialog to add or edit a credential entry."""
        if self.vault is None:
            return
        is_edit = mode == "edit" and existing_service is not None
        existing_entry = self.vault.get(existing_service) if is_edit else None
        if is_edit and existing_entry is None:
            messagebox.showwarning("Not Found", f"'{existing_service}' no longer exists.")
            return

        dialog = tk.Toplevel(self.root)
        dialog.title(f"Edit '{existing_service}'" if is_edit else "Add Credential")
        dialog.configure(bg=CARD_BG)
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        self._center_dialog(dialog, 460, 410)
        self._track_dialog(dialog)

        frame = tk.Frame(dialog, bg=CARD_BG, padx=24, pady=20)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            frame,
            text="Edit Credential" if is_edit else "Add New Credential",
            bg=CARD_BG,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor=tk.W, pady=(0, 14))

        service_var = tk.StringVar(value=existing_service or "")
        username_var = tk.StringVar(value=(existing_entry or {}).get("username", ""))
        password_var = tk.StringVar(value=(existing_entry or {}).get("password", ""))

        tk.Label(frame, text="Service / Site", bg=CARD_BG, fg=TEXT_PRIMARY, font=("Segoe UI", 9, "bold")).pack(
            anchor=tk.W, pady=(0, 4)
        )
        service_entry = self._make_entry(frame, service_var)
        service_entry.pack(fill=tk.X, ipady=6, pady=(0, 10))
        service_entry.focus_set()

        tk.Label(frame, text="Username / Email", bg=CARD_BG, fg=TEXT_PRIMARY, font=("Segoe UI", 9, "bold")).pack(
            anchor=tk.W, pady=(0, 4)
        )
        username_entry = self._make_entry(frame, username_var)
        username_entry.pack(fill=tk.X, ipady=6, pady=(0, 10))

        tk.Label(frame, text="Password", bg=CARD_BG, fg=TEXT_PRIMARY, font=("Segoe UI", 9, "bold")).pack(
            anchor=tk.W, pady=(0, 4)
        )
        pw_row = tk.Frame(frame, bg=CARD_BG)
        pw_row.pack(fill=tk.X, pady=(0, 8))
        password_entry = self._make_entry(pw_row, password_var, show="*")
        password_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6)

        pw_visible = {"shown": False}

        def toggle_pw():
            pw_visible["shown"] = not pw_visible["shown"]
            password_entry.configure(show="" if pw_visible["shown"] else "*")
            show_btn.configure(text="Hide" if pw_visible["shown"] else "Show")

        def fill_generated():
            password_var.set(generate_password())
            if not pw_visible["shown"]:
                toggle_pw()

        show_btn = self._make_button(pw_row, "Show", toggle_pw, padx=10, pady=5)
        show_btn.pack(side=tk.LEFT, padx=(6, 0))
        self._make_button(pw_row, "Generate", fill_generated, bg=INFO, hover_bg="#0284C7", fg="#082F49", padx=10, pady=5).pack(
            side=tk.LEFT, padx=(6, 0)
        )

        strength_lbl = tk.Label(
            frame,
            text="",
            bg=CARD_BG,
            fg=TEXT_MUTED,
            font=("Segoe UI", 8),
            wraplength=410,
            justify=tk.LEFT,
        )
        strength_lbl.pack(anchor=tk.W, pady=(0, 6))

        def update_strength(*_args):
            pw = password_var.get()
            checks = _strength_details(pw)
            missing = [name for name, ok in checks if not ok]
            if not pw:
                strength_lbl.configure(text=REQUIREMENTS, fg=TEXT_MUTED)
            elif not missing:
                strength_lbl.configure(text="Strength: Strong — meets all strength requirements.", fg=ACCENT)
            else:
                strength_lbl.configure(
                    text=f"Weak password (saving is allowed, changing is optional). Missing: {', '.join(missing)}",
                    fg=WARNING,
                )

        password_var.trace_add("write", update_strength)
        update_strength()

        error_var = tk.StringVar()
        tk.Label(frame, textvariable=error_var, bg=CARD_BG, fg=DANGER, font=("Segoe UI", 9)).pack(
            anchor=tk.W, pady=(0, 8)
        )

        def save_entry():
            service = service_var.get().strip()
            username = username_var.get().strip()
            password = password_var.get()

            if not service or not username or not password:
                error_var.set("Please fill in Service, Username, and Password.")
                return

            if (not is_edit or service != existing_service) and self.vault.get(service) is not None:
                if not messagebox.askyesno("Confirm Overwrite", f"'{service}' already exists. Overwrite?", parent=dialog):
                    return

            if not is_strong_password(password):
                proceed = messagebox.askyesno(
                    "Weak Password Reminder",
                    f"This password is weak; changing it is optional.\n\n{REQUIREMENTS}\n\nSave anyway?",
                    parent=dialog,
                )
                if not proceed:
                    return

            try:
                if is_edit and service != existing_service:
                    self.vault.delete(existing_service)
                self.vault.add(service, username, password)
                self.vault.save()
            except Exception as exc:
                error_var.set(f"Failed to save entry: {exc}")
                return

            dialog.destroy()
            self.refresh_services_list()
            if service in self.services_tree.get_children():
                self.services_tree.selection_set(service)
            status_note = "meets strength requirements" if is_strong_password(password) else "saved (weak password)"
            self.status_var.set(f"Saved '{service}' ({status_note}) • Total entries: {len(self.vault.sites())}")

        btn_row = tk.Frame(frame, bg=CARD_BG)
        btn_row.pack(fill=tk.X, pady=(6, 0))
        self._make_button(
            btn_row,
            "Save Changes" if is_edit else "Save Credential",
            save_entry,
            bg=ACCENT,
            hover_bg=ACCENT_HOVER,
            fg="#052E16",
            pady=8,
        ).pack(side=tk.LEFT, padx=(0, 8))
        self._make_button(btn_row, "Cancel", dialog.destroy, pady=8).pack(side=tk.LEFT)

    def show_add_password_dialog(self) -> None:
        """Backward-compatible wrapper for opening the Add Credential dialog."""
        self.show_entry_dialog(mode="add")

    def edit_selected_password(self) -> None:
        service = self._selected_service()
        if not service:
            messagebox.showwarning("Selection Required", "Please select a service to edit.")
            return
        self.show_entry_dialog(mode="edit", existing_service=service)

    def copy_selected_password(self) -> None:
        if self.vault is None:
            return
        service = self._selected_service()
        if not service:
            messagebox.showwarning("Selection Required", "Please select a service to copy.")
            return
        entry = self.vault.get(service)
        if not entry:
            messagebox.showerror("Error", f"'{service}' could not be loaded.")
            return
        self._copy_secret_to_clipboard(entry["password"], service)

    def _copy_secret_to_clipboard(self, secret: str, label: str = "Password") -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(secret)
        self._last_copied_secret = secret
        if self._clipboard_after_id is not None:
            self.root.after_cancel(self._clipboard_after_id)
        self._clipboard_after_id = self.root.after(CLIPBOARD_CLEAR_MS, self._clear_clipboard_if_unchanged)
        if hasattr(self, "status_var"):
            self.status_var.set(f"Copied '{label}' to clipboard — auto-clears in {CLIPBOARD_CLEAR_MS // 1000}s")

    def _clear_clipboard_if_unchanged(self) -> None:
        self._clipboard_after_id = None
        if self._last_copied_secret is None:
            return
        try:
            current = self.root.clipboard_get()
        except tk.TclError:
            current = None
        if current == self._last_copied_secret:
            self.root.clipboard_clear()
            if hasattr(self, "status_var") and self.vault is not None:
                self.status_var.set("Clipboard cleared for security")
        self._last_copied_secret = None

    def view_password(self) -> None:
        """Open a modal dialog displaying the selected credential with local show/hide state."""
        if self.vault is None:
            return
        service = self._selected_service()
        if not service:
            messagebox.showwarning("Selection Required", "Please select a service to view.")
            return
        entry = self.vault.get(service)
        if not entry:
            messagebox.showerror("Error", f"'{service}' could not be loaded.")
            return

        username = entry["username"]
        password = entry["password"]

        view_window = tk.Toplevel(self.root)
        view_window.title(f"Credential — {service}")
        view_window.configure(bg=CARD_BG)
        view_window.resizable(False, False)
        view_window.transient(self.root)
        self._center_dialog(view_window, 440, 270)
        self._track_dialog(view_window)

        frame = tk.Frame(view_window, bg=CARD_BG, padx=24, pady=20)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            frame,
            text=service,
            bg=CARD_BG,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor=tk.W, pady=(0, 14))

        # Username row
        user_row = tk.Frame(frame, bg=INPUT_BG, padx=12, pady=10, highlightthickness=1, highlightbackground=BORDER)
        user_row.pack(fill=tk.X, pady=(0, 10))
        tk.Label(user_row, text="Username:", bg=INPUT_BG, fg=TEXT_MUTED, font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
        tk.Label(user_row, text=username, bg=INPUT_BG, fg=TEXT_PRIMARY, font=("Consolas", 10)).pack(
            side=tk.LEFT, padx=(8, 0)
        )

        def copy_user():
            self.root.clipboard_clear()
            self.root.clipboard_append(username)
            if hasattr(self, "status_var"):
                self.status_var.set(f"Copied username for '{service}'")

        self._make_button(user_row, "Copy", copy_user, padx=10, pady=3).pack(side=tk.RIGHT)

        # Password row (local state, never shared across dialogs)
        pw_row = tk.Frame(frame, bg=INPUT_BG, padx=12, pady=10, highlightthickness=1, highlightbackground=BORDER)
        pw_row.pack(fill=tk.X, pady=(0, 16))
        tk.Label(pw_row, text="Password:", bg=INPUT_BG, fg=TEXT_MUTED, font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)

        password_var = tk.StringVar(value="••••••••••••")
        shown = {"value": False}
        tk.Label(pw_row, textvariable=password_var, bg=INPUT_BG, fg=TEXT_PRIMARY, font=("Consolas", 10)).pack(
            side=tk.LEFT, padx=(8, 0)
        )

        def toggle_password():
            shown["value"] = not shown["value"]
            password_var.set(password if shown["value"] else "••••••••••••")
            show_btn.configure(text="Hide" if shown["value"] else "Show")

        self._make_button(
            pw_row,
            "Copy",
            lambda: self._copy_secret_to_clipboard(password, service),
            bg=ACCENT,
            hover_bg=ACCENT_HOVER,
            fg="#052E16",
            padx=10,
            pady=3,
        ).pack(side=tk.RIGHT, padx=(6, 0))
        show_btn = self._make_button(pw_row, "Show", toggle_password, padx=10, pady=3)
        show_btn.pack(side=tk.RIGHT)

        footer = tk.Frame(frame, bg=CARD_BG)
        footer.pack(fill=tk.X)
        strength_txt = "Strong password" if is_strong_password(password) else "Weak password — consider updating"
        strength_color = ACCENT if is_strong_password(password) else WARNING
        tk.Label(footer, text=strength_txt, bg=CARD_BG, fg=strength_color, font=("Segoe UI", 9)).pack(side=tk.LEFT)
        self._make_button(footer, "Close", view_window.destroy, padx=14, pady=5).pack(side=tk.RIGHT)

    def delete_password(self) -> None:
        """Delete the selected credential after confirmation."""
        if self.vault is None:
            return
        service = self._selected_service()
        if not service:
            messagebox.showwarning("Selection Required", "Please select a service to delete.")
            return
        if messagebox.askyesno("Confirm Delete", f"Permanently delete '{service}'?"):
            if self.vault.delete(service):
                self.vault.save()
                self.refresh_services_list()
                self.status_var.set(f"Deleted '{service}' • Total entries: {len(self.vault.sites())}")

    def show_audit_log_dialog(self) -> None:
        """Display authentication and session events from audit.log."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Security Audit Log")
        dialog.configure(bg=CARD_BG)
        dialog.resizable(True, True)
        dialog.transient(self.root)
        self._center_dialog(dialog, 640, 380)
        self._track_dialog(dialog)

        frame = tk.Frame(dialog, bg=CARD_BG, padx=20, pady=16)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            frame,
            text="Authentication & Session Audit Log (Newest First)",
            bg=CARD_BG,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor=tk.W, pady=(0, 8))

        text_box = tk.Text(
            frame,
            bg=INPUT_BG,
            fg=TEXT_PRIMARY,
            font=("Consolas", 9),
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            wrap=tk.NONE,
        )
        text_box.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        def load_lines():
            events = read_events(self.audit_path, limit=200)
            text_box.configure(state=tk.NORMAL)
            text_box.delete("1.0", tk.END)
            text_box.insert("1.0", "\n".join(events) if events else "(No audit events recorded yet)")
            text_box.configure(state=tk.DISABLED)

        load_lines()
        btn_row = tk.Frame(frame, bg=CARD_BG)
        btn_row.pack(fill=tk.X)
        self._make_button(btn_row, "Refresh", load_lines, padx=12, pady=5).pack(side=tk.LEFT)
        self._make_button(btn_row, "Close", dialog.destroy, padx=14, pady=5).pack(side=tk.RIGHT)

    def _bind_activity_hooks(self) -> None:
        if self._activity_bound:
            return
        self.root.bind("<KeyPress>", lambda _e: self._reset_idle_timer(), add="+")
        self.root.bind("<ButtonPress>", lambda _e: self._reset_idle_timer(), add="+")
        self._activity_bound = True

    def _cancel_idle_timer(self) -> None:
        if self._idle_after_id is not None:
            try:
                self.root.after_cancel(self._idle_after_id)
            except tk.TclError:
                pass
            self._idle_after_id = None

    def _reset_idle_timer(self) -> None:
        if self.vault is None or self.idle_timeout_ms <= 0:
            return
        self._cancel_idle_timer()
        self._idle_after_id = self.root.after(
            self.idle_timeout_ms,
            lambda: self.logout(reason="Idle timeout reached", event="auto_lock"),
        )

    def logout(self, reason: str = "User locked vault", event: str = "logout") -> None:
        """Close child dialogs, wipe sensitive in-memory state, log event, and lock vault."""
        self._cancel_idle_timer()
        if self._clipboard_after_id is not None:
            try:
                self.root.after_cancel(self._clipboard_after_id)
            except tk.TclError:
                pass
            self._clipboard_after_id = None
        if self._last_copied_secret is not None:
            self._clear_clipboard_if_unchanged()
        self._close_open_dialogs()
        if self.vault is not None:
            self.vault.clear()
            self.vault = None
            log_event(event, interface="gui", details=reason, path=self.audit_path)
        self.show_login_screen()

    def clear_window(self) -> None:
        """Clear all widgets from the root window."""
        for widget in self.root.winfo_children():
            widget.destroy()


def main() -> None:
    """Main entry point for the GUI application."""
    root = tk.Tk()
    PasswordManagerUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
