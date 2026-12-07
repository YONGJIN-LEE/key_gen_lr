"""
Key Gen LR - Windows desktop app (tkinter).

- Calculates the SDD engineer code from a seed (VIN optional).
- Optional EXPERIMENTAL "Read VIN from cable" via a J2534 pass-through device.

Build to a single .exe with:
    pyinstaller --onefile --windowed --name KeyGenLR app.py
"""

import threading
import tkinter as tk
from tkinter import ttk, messagebox

import sdd_core

try:
    import j2534
    HAVE_J2534 = True
except Exception:
    HAVE_J2534 = False

BG = "#0f172a"
CARD = "#1e293b"
FG = "#e2e8f0"
MUTED = "#94a3b8"
ACCENT = "#38bdf8"
OK = "#4ade80"
ERR = "#f87171"

BRANDS = [("Landrover", "LR"), ("Jaguar", "JAG")]  # Landrover first = default


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Key Gen LR")
        self.configure(bg=BG)
        self.geometry("460x560")
        self.resizable(False, False)

        self._build()
        self._refresh_options()

    def _label(self, parent, text):
        return tk.Label(parent, text=text, bg=CARD, fg=MUTED,
                        font=("Segoe UI", 9), anchor="w")

    def _build(self):
        tk.Label(self, text="Key Gen LR", bg=BG, fg=FG,
                 font=("Segoe UI", 18, "bold")).pack(pady=(18, 0))
        tk.Label(self, text="Jaguar / Land Rover  SDD engineer code",
                 bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(pady=(0, 12))

        card = tk.Frame(self, bg=CARD, padx=18, pady=16)
        card.pack(fill="x", padx=18)

        # VIN (optional) + "read from cable"
        self._label(card, "VIN (optional - full 17 or last 6)").pack(fill="x", pady=(0, 2))
        self.vin = self._entry(card)
        self.read_btn = tk.Button(card, text="Read VIN from cable (experimental)",
                                  command=self._read_vin, bg=CARD, fg=ACCENT,
                                  activebackground=CARD, activeforeground=ACCENT,
                                  relief="groove", font=("Segoe UI", 9))
        self.read_btn.pack(fill="x", pady=(6, 0))

        self._label(card, "Seed (10 characters, required)").pack(fill="x", pady=(14, 2))
        self.seed = self._entry(card)

        two = tk.Frame(card, bg=CARD)
        two.pack(fill="x", pady=(14, 0))
        left = tk.Frame(two, bg=CARD); left.pack(side="left", fill="x", expand=True, padx=(0, 6))
        right = tk.Frame(two, bg=CARD); right.pack(side="left", fill="x", expand=True, padx=(6, 0))

        self._label(left, "Brand").pack(fill="x")
        self.brand = ttk.Combobox(left, state="readonly",
                                  values=[b[0] for b in BRANDS], font=("Segoe UI", 10))
        self.brand.current(0)
        self.brand.pack(fill="x")
        self.brand.bind("<<ComboboxSelected>>", lambda e: self._refresh_options())

        self._label(right, "Access Option").pack(fill="x")
        self.option = ttk.Combobox(right, state="readonly", font=("Segoe UI", 10))
        self.option.pack(fill="x")

        tk.Button(card, text="Generate Password", command=self._generate,
                  bg=ACCENT, fg="#04121f", activebackground=ACCENT,
                  font=("Segoe UI", 11, "bold"), relief="flat").pack(fill="x", pady=(18, 0))

        self.result = tk.Label(self, text="", bg=BG, fg=FG, wraplength=420,
                               justify="center", font=("Segoe UI", 10))
        self.result.pack(pady=14, fill="x", padx=18)

        self.pw_value = tk.Label(self, text="", bg=BG, fg=OK,
                                 font=("Consolas", 20, "bold"))
        self.pw_value.pack()
        self.copy_btn = tk.Button(self, text="Copy", command=self._copy,
                                  bg=BG, fg=ACCENT, relief="groove", font=("Segoe UI", 9))

        if not HAVE_J2534:
            self.read_btn.configure(state="disabled",
                                    text="Read VIN from cable (Windows only)")

    def _entry(self, parent):
        e = tk.Entry(parent, font=("Consolas", 12), bg="#273449", fg=FG,
                     insertbackground=FG, relief="flat")
        e.pack(fill="x", ipady=4)
        return e

    def _current_brand(self):
        return BRANDS[self.brand.current()][1]

    def _refresh_options(self):
        brand = self._current_brand()
        opts = sdd_core.options_for(brand)
        labels = ["%s (%s)" % (v, k) for k, v in opts.items()]
        self.option["values"] = labels
        # default to CCF_EDITOR
        default_key = "CR" if brand == "JAG" else "CP"
        keys = list(opts.keys())
        self.option.current(keys.index(default_key))
        self._clear_result()

    def _selected_option_key(self):
        brand = self._current_brand()
        keys = list(sdd_core.options_for(brand).keys())
        return keys[self.option.current()]

    def _clear_result(self):
        self.result.configure(text="")
        self.pw_value.configure(text="")
        self.copy_btn.pack_forget()

    def _generate(self):
        r = sdd_core.create_sdd_engineer_code(
            self.seed.get(), self.vin.get(), self._current_brand(),
            self._selected_option_key())
        if r.get("error"):
            self.pw_value.configure(text="")
            self.copy_btn.pack_forget()
            self.result.configure(text=r["error"], fg=ERR)
            return
        # brand may have been auto-detected from a full VIN
        for i, (_, code) in enumerate(BRANDS):
            if code == r["brand"]:
                if self.brand.current() != i:
                    self.brand.current(i)
                    self._refresh_options()
        info = "VIN ending in %s  -  session time %s" % (r["seed_vin"], r["seed_time"])
        if r.get("warning"):
            info += "\n(" + r["warning"] + ")"
        self.result.configure(text=info, fg=MUTED)
        self.pw_value.configure(text=r["password"])
        self.copy_btn.pack(pady=(8, 0))

    def _copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.pw_value.cget("text"))
        self.copy_btn.configure(text="Copied")
        self.after(1500, lambda: self.copy_btn.configure(text="Copy"))

    def _read_vin(self):
        self.read_btn.configure(state="disabled", text="Reading...")
        self.result.configure(text="Talking to the cable...", fg=MUTED)

        def worker():
            vin, msg = j2534.read_vin()
            self.after(0, lambda: self._read_done(vin, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _read_done(self, vin, msg):
        self.read_btn.configure(state="normal", text="Read VIN from cable (experimental)")
        if vin:
            self.vin.delete(0, "end")
            self.vin.insert(0, vin)
            self.result.configure(text="VIN read: %s" % vin, fg=OK)
        else:
            self.result.configure(text=msg, fg=ERR)
            messagebox.showinfo("VIN read", msg)


if __name__ == "__main__":
    App().mainloop()
