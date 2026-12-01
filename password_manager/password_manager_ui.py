"""Tkinter interface for the encrypted McSecurity password vault."""

from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk

from password_manager.generator import generate_password
from password_manager.password_strength import REQUIREMENTS, is_strong_password
from password_manager.vault import Vault


VAULT_FILE = "vault.json"
CLIPBOARD_CLEAR_MS = 30_000


class PasswordManagerUI:
    """GUI wrapper around the CLI's shared Vault implementation."""

    def __init__(self, root):
        self.root = root
        self.root.title("McSecurity Password Manager")
        self.root.geometry("700x520")
        self.root.minsize(620, 460)

        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")

        self.vault = None
        self._clipboard_after_id = None
        self._clipboard_secret = None
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.show_login_screen()

    def clear_window(self):
        for widget in self.root.winfo_children():
            widget.destroy()

    def show_login_screen(self):
        self.clear_window()

        frame = ttk.Frame(self.root, padding=30)
        frame.place(relx=0.5, rely=0.5, anchor="center")

        ttk.Label(frame, text="McSecurity", font=("Helvetica", 24, "bold")).pack(pady=(0, 5))
        ttk.Label(frame, text="Enter your master password", font=("Helvetica", 11)).pack(pady=(0, 20))
        ttk.Label(frame, text="Master Password:").pack(anchor="w")

        self.master_password_var = tk.StringVar()
        password_entry = ttk.Entry(frame, textvariable=self.master_password_var, show="*", width=36)
        password_entry.pack(pady=(5, 15))
        password_entry.focus()
        password_entry.bind("<Return>", lambda _event: self.login())
        ttk.Button(frame, text="Open Vault", command=self.login).pack(fill="x", pady=5)

    def login(self):
        master_password = self.master_password_var.get()
        if not master_password:
            messagebox.showwarning("Input Error", "Please enter a master password.")
            return

        vault_path = Path(VAULT_FILE)
        new_vault = not vault_path.exists()
        if new_vault and not is_strong_password(master_password):
            messagebox.showwarning(
                "Weak Master Password",
                "A new master password must meet these requirements:\n\n" + REQUIREMENTS,
            )
            return

        try:
            vault = Vault(str(vault_path), master_password)
            if new_vault:
                vault.save()
                messagebox.showinfo("New Vault Created", "The master password meets the strength requirements.")
            self.vault = vault
            self.master_password_var.set("")
            self.show_main_screen()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Unable to Open Vault", str(exc))

    def show_main_screen(self):
        self.clear_window()
        main_frame = ttk.Frame(self.root, padding=12)
        main_frame.pack(fill="both", expand=True)

        header = ttk.Frame(main_frame)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="McSecurity Vault", font=("Helvetica", 18, "bold")).pack(side="left")
        ttk.Button(header, text="Logout", command=self.logout).pack(side="right")

        controls = ttk.Frame(main_frame)
        controls.pack(fill="x", pady=(0, 10))
        ttk.Button(controls, text="+ Add", command=self.show_add_password_dialog).pack(side="left", padx=(0, 5))
        ttk.Button(controls, text="View", command=self.view_password).pack(side="left", padx=5)
        ttk.Button(controls, text="Delete", command=self.delete_password).pack(side="left", padx=5)
        ttk.Button(controls, text="Generate Password", command=self.generate_password_dialog).pack(side="left", padx=5)

        list_frame = ttk.LabelFrame(main_frame, text="Stored Sites", padding=8)
        list_frame.pack(fill="both", expand=True)
        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side="right", fill="y")
        self.services_listbox = tk.Listbox(list_frame, yscrollcommand=scrollbar.set, font=("Courier", 11))
        self.services_listbox.pack(fill="both", expand=True)
        scrollbar.config(command=self.services_listbox.yview)
        self.services_listbox.bind("<Double-Button-1>", lambda _event: self.view_password())

        self.status_var = tk.StringVar()
        ttk.Label(main_frame, textvariable=self.status_var, relief="sunken", anchor="w", padding=5).pack(
            fill="x", side="bottom", pady=(8, 0)
        )
        self.refresh_services_list()

    def refresh_services_list(self):
        self.services_listbox.delete(0, tk.END)
        for site in self.vault.sites():
            self.services_listbox.insert(tk.END, site)
        self.status_var.set(f"Stored entries: {len(self.vault.sites())}")

    def get_selected_site(self):
        selection = self.services_listbox.curselection()
        if not selection:
            messagebox.showwarning("Selection Error", "Please select a stored site.")
            return None
        return self.services_listbox.get(selection[0])

    def show_add_password_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Add or Update Password")
        dialog.geometry("460x340")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Site:").pack(anchor="w")
        site_var = tk.StringVar()
        ttk.Entry(frame, textvariable=site_var, width=45).pack(fill="x", pady=(4, 10))
        ttk.Label(frame, text="Username:").pack(anchor="w")
        username_var = tk.StringVar()
        ttk.Entry(frame, textvariable=username_var, width=45).pack(fill="x", pady=(4, 10))
        ttk.Label(frame, text="Password (leave blank to generate):").pack(anchor="w")
        password_var = tk.StringVar()
        ttk.Entry(frame, textvariable=password_var, show="*", width=45).pack(fill="x", pady=(4, 8))

        def save_password():
            site, username, password = site_var.get().strip(), username_var.get().strip(), password_var.get()
            if not site or not username:
                messagebox.showwarning("Input Error", "Site and username are required.")
                return
            if not password:
                password = generate_password()
            if is_strong_password(password):
                messagebox.showinfo("Password Strength", "Password meets strength requirements.")
            else:
                messagebox.showinfo("Password Strength", "Weak password; changing it is optional.\n\n" + REQUIREMENTS)
            old_entry = self.vault.get(site)
            if old_entry and not messagebox.askyesno("Confirm Update", f"Update the entry for '{site}'?"):
                return

            self.vault.add(site, username, password)
            try:
                self.vault.save()
            except OSError as exc:
                if old_entry:
                    self.vault.add(site, old_entry["username"], old_entry["password"])
                else:
                    self.vault.delete(site)
                messagebox.showerror("Save Failed", f"The vault could not be saved; changes were reverted.\n{exc}")
                return
            self.refresh_services_list()
            dialog.destroy()
            messagebox.showinfo("Saved", f"Credentials for '{site}' were saved securely.")

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Generate", command=lambda: password_var.set(generate_password())).pack(side="left")
        ttk.Button(buttons, text="Save", command=save_password).pack(side="right", padx=(5, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right")

    def generate_password_dialog(self):
        password = generate_password()
        dialog = tk.Toplevel(self.root)
        dialog.title("Generated Password")
        dialog.geometry("460x180")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Generated password:", font=("Helvetica", 11, "bold")).pack(anchor="w")
        value = tk.StringVar(value=password)
        ttk.Entry(frame, textvariable=value, font=("Courier", 12), width=34).pack(pady=(8, 12), fill="x")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")

        def copy_password():
            self.copy_to_clipboard(password)

        def regenerate():
            nonlocal password
            password = generate_password()
            value.set(password)

        ttk.Button(buttons, text="Copy", command=copy_password).pack(side="left")
        ttk.Button(buttons, text="Generate Another", command=regenerate).pack(side="left", padx=5)
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="right")

    def view_password(self):
        site = self.get_selected_site()
        if site is None:
            return
        entry = self.vault.get(site)
        if not entry:
            messagebox.showerror("Not Found", "The selected entry could not be found.")
            return

        password = entry["password"]
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Password for {site}")
        dialog.geometry("460x220")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"Site: {site}", font=("Helvetica", 12, "bold")).pack(anchor="w", pady=(0, 10))
        ttk.Label(frame, text=f"Username: {entry['username']}").pack(anchor="w", pady=5)
        password_frame = ttk.Frame(frame)
        password_frame.pack(fill="x", pady=8)
        ttk.Label(password_frame, text="Password:").pack(side="left")
        hidden = "•" * min(16, len(password))
        password_var = tk.StringVar(value=hidden)
        ttk.Label(password_frame, textvariable=password_var, font=("Courier", 11)).pack(side="left", padx=8)
        revealed = False

        def toggle_password():
            nonlocal revealed
            revealed = not revealed
            password_var.set(password if revealed else hidden)
            toggle_button.config(text="Hide" if revealed else "Show")

        toggle_button = ttk.Button(password_frame, text="Show", command=toggle_password)
        toggle_button.pack(side="left")
        ttk.Button(frame, text="Copy Password", command=lambda: self.copy_to_clipboard(password)).pack(
            anchor="e", pady=(12, 0)
        )

    def copy_to_clipboard(self, secret):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(secret)
            self.root.update_idletasks()
        except tk.TclError:
            messagebox.showerror("Clipboard Error", "Could not copy to the clipboard.")
            return

        if self._clipboard_after_id is not None:
            self.root.after_cancel(self._clipboard_after_id)
        self._clipboard_secret = secret
        self._clipboard_after_id = self.root.after(CLIPBOARD_CLEAR_MS, self._clear_clipboard_if_unchanged)

    def _clear_clipboard_if_unchanged(self):
        self._clipboard_after_id = None
        try:
            if self.root.clipboard_get() == self._clipboard_secret:
                self.root.clipboard_clear()
        except tk.TclError:
            pass
        self._clipboard_secret = None

    def clear_copied_clipboard(self):
        if self._clipboard_after_id is not None:
            self.root.after_cancel(self._clipboard_after_id)
            self._clipboard_after_id = None
        try:
            if self._clipboard_secret is not None and self.root.clipboard_get() == self._clipboard_secret:
                self.root.clipboard_clear()
        except tk.TclError:
            pass
        self._clipboard_secret = None

    def delete_password(self):
        site = self.get_selected_site()
        if site is None:
            return
        if not messagebox.askyesno("Confirm Delete", f"Delete the credentials for '{site}'?"):
            return
        entry = self.vault.get(site)
        if not self.vault.delete(site):
            messagebox.showerror("Not Found", f"No entry exists for '{site}'.")
            return
        try:
            self.vault.save()
        except OSError as exc:
            self.vault.add(site, entry["username"], entry["password"])
            messagebox.showerror("Save Failed", f"The vault could not be saved; deletion was reverted.\n{exc}")
            return
        self.refresh_services_list()
        messagebox.showinfo("Deleted", f"Credentials for '{site}' were deleted.")

    def logout(self):
        if messagebox.askyesno("Logout", "Lock the vault and return to the login screen?"):
            self.clear_copied_clipboard()
            self.vault = None
            self.show_login_screen()

    def close(self):
        self.clear_copied_clipboard()
        self.vault = None
        self.root.destroy()


def main():
    root = tk.Tk()
    PasswordManagerUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
