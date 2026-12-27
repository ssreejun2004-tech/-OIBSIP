"""Password generator (advanced tier): tkinter GUI."""
import secrets
import string
import tkinter as tk
from collections import deque
from tkinter import messagebox, ttk

try:
    import pyperclip
except ImportError:
    pyperclip = None

MIN_LENGTH, MAX_LENGTH = 8, 64
AMBIGUOUS = set("0O1lI")
CHARACTER_SETS = {
    "Uppercase (A-Z)": string.ascii_uppercase,
    "Lowercase (a-z)": string.ascii_lowercase,
    "Numbers (0-9)": string.digits,
    "Symbols (!@#...)": string.punctuation,
}


# ---------- logic (no GUI code) ----------
def generate_password(length, sets, exclude_ambiguous=False):
    if not MIN_LENGTH <= length <= MAX_LENGTH:
        raise ValueError(f"Length must be {MIN_LENGTH}-{MAX_LENGTH}.")
    if len(sets) < 2:
        raise ValueError("Select at least 2 character types.")
    if exclude_ambiguous:
        sets = ["".join(c for c in s if c not in AMBIGUOUS) for s in sets]

    # Guarantee one of each selected type, fill, then securely shuffle
    password = [secrets.choice(s) for s in sets]
    pool = "".join(sets)
    password += [secrets.choice(pool) for _ in range(length - len(password))]
    secrets.SystemRandom().shuffle(password)
    return "".join(password)


def strength(length, type_count):
    score = (length >= 10) + (length >= 12) + (length >= 16) + (type_count - 1)
    if score >= 4:
        return "Strong", "#2e7d32", 1.0
    if score >= 2:
        return "Medium", "#f9a825", 0.66
    return "Weak", "#c62828", 0.33


# ---------- GUI ----------
class App:
    def __init__(self, root):
        self.root = root
        root.title("Password Generator")
        root.resizable(False, False)

        self.history = deque(maxlen=5)  # memory only, never saved to disk
        self.length_text = tk.StringVar(value="16")
        self.password = tk.StringVar()
        self.status = tk.StringVar()
        self.exclude = tk.BooleanVar()
        self.choices = {name: tk.BooleanVar(value=True) for name in CHARACTER_SETS}

        main = ttk.Frame(root, padding=16)
        main.grid()

        ttk.Label(main, text="Length").grid(row=0, column=0, sticky="w")
        self.scale = tk.Scale(main, from_=MIN_LENGTH, to=MAX_LENGTH,
                              orient="horizontal", length=220, showvalue=False,
                              command=self.length_text.set)
        self.scale.set(16)
        self.scale.grid(row=0, column=1, padx=8)
        ttk.Spinbox(main, from_=MIN_LENGTH, to=MAX_LENGTH, width=5,
                    textvariable=self.length_text).grid(row=0, column=2)
        self.length_text.trace_add("write", self.sync_scale)

        row = 1
        for name, var in self.choices.items():
            ttk.Checkbutton(main, text=name, variable=var).grid(
                row=row, column=0, columnspan=3, sticky="w")
            row += 1
        ttk.Checkbutton(main, text="Exclude ambiguous (0 O 1 l I)",
                        variable=self.exclude).grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(4, 8))

        ttk.Button(main, text="Generate", command=self.generate).grid(
            row=row + 1, column=0, columnspan=3, sticky="ew")
        ttk.Entry(main, textvariable=self.password, state="readonly",
                  font=("Courier", 12), width=34).grid(
            row=row + 2, column=0, columnspan=3, pady=8, sticky="ew")
        ttk.Button(main, text="Copy to Clipboard",
                   command=lambda: self.copy(self.password.get())).grid(
            row=row + 3, column=0, columnspan=3, sticky="ew")

        self.bar = tk.Canvas(main, width=300, height=12, bg="#ddd",
                             highlightthickness=0)
        self.bar.grid(row=row + 4, column=0, columnspan=3, pady=(10, 2))
        self.strength_label = ttk.Label(main, text="Strength: -")
        self.strength_label.grid(row=row + 5, column=0, columnspan=3)

        ttk.Label(main, text="Last 5 (double-click to copy)").grid(
            row=row + 6, column=0, columnspan=3, sticky="w", pady=(10, 2))
        self.listbox = tk.Listbox(main, height=5, font=("Courier", 10))
        self.listbox.grid(row=row + 7, column=0, columnspan=3, sticky="ew")
        self.listbox.bind("<Double-Button-1>", self.copy_from_history)

        ttk.Label(main, textvariable=self.status).grid(
            row=row + 8, column=0, columnspan=3, pady=(8, 0))

        # Auto-generate controls
        self.auto = tk.BooleanVar()
        self.interval = tk.StringVar(value="30")
        self.countdown = tk.StringVar()
        self.timer_id = None
        self.seconds_left = 0

        timer = ttk.Frame(main)
        timer.grid(row=row + 9, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Checkbutton(timer, text="Auto-generate every", variable=self.auto,
                        command=self.toggle_auto).pack(side="left")
        ttk.Combobox(timer, textvariable=self.interval, width=6,
                     values=("10", "30", "60", "120", "300")).pack(side="left", padx=4)
        ttk.Label(timer, text="seconds").pack(side="left")
        ttk.Label(main, textvariable=self.countdown).grid(
            row=row + 10, column=0, columnspan=3)

    def toggle_auto(self):
        if not self.auto.get():
            self.stop_auto()
            return
        text = self.interval.get().strip()
        if not (text.isdecimal() and 5 <= int(text) <= 3600):
            messagebox.showerror("Invalid time", "Enter 5 to 3600 seconds.")
            self.stop_auto()
            return
        if not self.generate():
            self.stop_auto()
            return
        self.seconds_left = int(text)
        self.tick()

    def tick(self):
        if self.seconds_left == 0:
            if not self.generate():
                self.stop_auto()
                return
            text = self.interval.get().strip()
            if not (text.isdecimal() and 5 <= int(text) <= 3600):
                self.stop_auto()
                return
            self.seconds_left = int(text)
        self.countdown.set(f"Next password in {self.seconds_left} s")
        self.seconds_left -= 1
        self.timer_id = self.root.after(1000, self.tick)

    def stop_auto(self):
        if self.timer_id is not None:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None
        self.auto.set(False)
        self.countdown.set("")

    def sync_scale(self, *_):
        text = self.length_text.get()
        if text.isdecimal() and MIN_LENGTH <= int(text) <= MAX_LENGTH:
            self.scale.set(int(text))

    def generate(self):
        sets = [CHARACTER_SETS[n] for n, v in self.choices.items() if v.get()]
        try:
            text = self.length_text.get().strip()
            if not text.isdecimal():
                raise ValueError("Length must be a whole number.")
            length = int(text)
            password = generate_password(length, sets, self.exclude.get())
        except ValueError as error:
            messagebox.showerror("Invalid input", str(error))
            return False

        self.password.set(password)
        label, colour, fraction = strength(length, len(sets))
        self.bar.delete("all")
        self.bar.create_rectangle(0, 0, 300 * fraction, 12, fill=colour, width=0)
        self.strength_label.config(text=f"Strength: {label}")

        self.history.appendleft(password)
        self.listbox.delete(0, "end")
        for item in self.history:
            self.listbox.insert("end", item)

        self.copy(password)  # auto-copy
        return True

    def copy(self, text):
        if not text:
            self.status.set("Generate a password first.")
            return
        try:
            if pyperclip is None:
                raise RuntimeError("pyperclip not installed")
            pyperclip.copy(text)
        except Exception:
            # Fall back to tkinter's own clipboard
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        self.status.set("Copied to clipboard.")

    def copy_from_history(self, _event):
        selected = self.listbox.curselection()
        if selected:
            self.copy(self.listbox.get(selected[0]))


if __name__ == "__main__":
    window = tk.Tk()
    App(window)
    window.mainloop()
