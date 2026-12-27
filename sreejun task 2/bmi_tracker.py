"""
BMI Tracker - Advanced tier
---------------------------
* tkinter GUI (no command line interaction)
* Weight (kg) / height (cm) input fields with a Calculate button
* Colour-coded result (blue / green / orange / red)
* Multi-user: records are saved under a user name
* History stored in an SQLite database (bmi_data.db, next to this script)
* Trend chart per user with matplotlib (optional: pip install matplotlib)

Run:  python bmi_tracker.py
"""

import math
import sqlite3
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

DB_PATH = Path(__file__).with_name("bmi_data.db")

# category -> (strong colour for result box, light colour for history rows)
CATEGORY_COLOURS = {
    "Underweight": ("#2980b9", "#d6eaf8"),
    "Normal": ("#27ae60", "#d5f5e3"),
    "Overweight": ("#e67e22", "#fdebd0"),
    "Obese": ("#c0392b", "#f5b7b1"),
}


# --------------------------------------------------------------------------
# BMI logic
# --------------------------------------------------------------------------
def calculate_bmi(weight_kg, height_m):
    """BMI = weight / height^2"""
    return weight_kg / (height_m ** 2)


def classify_bmi(bmi):
    """Return the standard BMI category."""
    if bmi < 18.5:
        return "Underweight"
    elif bmi < 25:
        return "Normal"
    elif bmi < 30:
        return "Overweight"
    return "Obese"


def parse_positive(text, label, maximum, minimum=0):
    """Convert text to a positive float or raise ValueError with a helpful message."""
    text = text.strip().replace(",", ".")
    if not text:
        raise ValueError(f"Please enter your {label.lower()}.")
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"{label} must be a number, not text.")
    if not math.isfinite(value):
        raise ValueError(f"{label} must be a real number.")
    if value <= 0:
        raise ValueError(f"{label} must be greater than zero.")
    if value < minimum:
        raise ValueError(f"{label} looks too small (minimum {minimum:g}). Check your units.")
    if value > maximum:
        raise ValueError(f"{label} looks too large (maximum {maximum:g}). Check your units.")
    return value


# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------
class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(str(path))
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS records (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                username    TEXT    NOT NULL,
                recorded_at TEXT    NOT NULL,
                weight_kg   REAL    NOT NULL,
                height_m    REAL    NOT NULL,
                bmi         REAL    NOT NULL,
                category    TEXT    NOT NULL
            )
            """
        )
        self.conn.commit()

    def add_record(self, username, weight, height, bmi, category):
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute(
            "INSERT INTO records (username, recorded_at, weight_kg, height_m, bmi, category) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (username, stamp, weight, height, bmi, category),
        )
        self.conn.commit()

    def get_users(self):
        rows = self.conn.execute(
            "SELECT DISTINCT username FROM records ORDER BY username COLLATE NOCASE"
        ).fetchall()
        return [r[0] for r in rows]

    def get_records(self, username):
        return self.conn.execute(
            "SELECT id, recorded_at, weight_kg, height_m, bmi, category "
            "FROM records WHERE username = ? COLLATE NOCASE ORDER BY recorded_at, id",
            (username,),
        ).fetchall()

    def delete_record(self, record_id):
        self.conn.execute("DELETE FROM records WHERE id = ?", (record_id,))
        self.conn.commit()

    def close(self):
        self.conn.close()


# --------------------------------------------------------------------------
# GUI
# --------------------------------------------------------------------------
class BMIApp:
    def __init__(self, root, db):
        self.root = root
        self.db = db

        root.title("BMI Tracker")
        root.geometry("700x620")
        root.minsize(640, 560)

        self.user_var = tk.StringVar()
        self.weight_var = tk.StringVar()
        self.height_var = tk.StringVar()

        self._build_ui()
        self.refresh_users()
        root.bind("<Return>", lambda event: self.on_calculate())
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---- layout ----------------------------------------------------------
    def _build_ui(self):
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill="both", expand=True)

        # Input section
        form = ttk.LabelFrame(main, text="New measurement", padding=10)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)

        ttk.Label(form, text="User name:").grid(row=0, column=0, sticky="w", pady=4)
        self.user_combo = ttk.Combobox(form, textvariable=self.user_var)
        self.user_combo.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=4)
        self.user_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_history())
        self.user_combo.bind("<FocusOut>", lambda e: self.refresh_history())

        ttk.Label(form, text="Weight (kg):").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(form, textvariable=self.weight_var).grid(
            row=1, column=1, sticky="ew", padx=(8, 0), pady=4
        )

        ttk.Label(form, text="Height (cm):").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(form, textvariable=self.height_var).grid(
            row=2, column=1, sticky="ew", padx=(8, 0), pady=4
        )

        ttk.Button(form, text="Calculate", command=self.on_calculate).grid(
            row=3, column=0, columnspan=2, pady=(8, 0)
        )

        # Error message + colour-coded result
        self.error_label = ttk.Label(main, text="", foreground="#c0392b")
        self.error_label.pack(fill="x", pady=(8, 0))

        self.result_label = tk.Label(
            main,
            text="Enter your details and press Calculate",
            font=("Helvetica", 15, "bold"),
            bg="#ecf0f1",
            fg="#2c3e50",
            pady=16,
        )
        self.result_label.pack(fill="x", pady=(4, 10))

        # History section
        self.history_frame = ttk.LabelFrame(main, text="History", padding=8)
        self.history_frame.pack(fill="both", expand=True)

        columns = ("date", "weight", "height", "bmi", "category")
        self.tree = ttk.Treeview(
            self.history_frame, columns=columns, show="headings", selectmode="browse"
        )
        headings = {
            "date": ("Date", 150),
            "weight": ("Weight (kg)", 90),
            "height": ("Height (cm)", 90),
            "bmi": ("BMI", 70),
            "category": ("Category", 110),
        }
        for col, (text, width) in headings.items():
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="center")
        for category, (_, light) in CATEGORY_COLOURS.items():
            self.tree.tag_configure(category, background=light, foreground="#000000")

        scrollbar = ttk.Scrollbar(self.history_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        buttons = ttk.Frame(self.history_frame)
        buttons.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Button(buttons, text="Show trend chart", command=self.show_trend).pack(side="left")
        ttk.Button(buttons, text="Delete selected", command=self.delete_selected).pack(side="right")

        self.history_frame.rowconfigure(0, weight=1)
        self.history_frame.columnconfigure(0, weight=1)

    # ---- actions ---------------------------------------------------------
    def current_user(self):
        """Current name, using the stored spelling if the user already exists."""
        name = self.user_var.get().strip()
        for existing in self.db.get_users():
            if existing.lower() == name.lower():
                return existing
        return name

    def on_calculate(self):
        self.error_label.config(text="")
        try:
            name = self.current_user()
            if not name:
                raise ValueError("Please enter a user name.")
            weight = parse_positive(self.weight_var.get(), "Weight", 500)
            height_cm = parse_positive(
                self.height_var.get(), "Height (cm)", maximum=300, minimum=50
            )
            height = height_cm / 100  # the formula needs metres
        except ValueError as error:
            self.error_label.config(text=f"Error: {error}")
            return

        bmi = calculate_bmi(weight, height)
        category = classify_bmi(bmi)
        colour = CATEGORY_COLOURS[category][0]

        self.result_label.config(
            text=f"BMI: {bmi:.2f}  -  {category}", bg=colour, fg="white"
        )

        self.db.add_record(name, weight, height, round(bmi, 2), category)
        self.user_var.set(name)
        self.refresh_users()
        self.refresh_history()

    def refresh_users(self):
        self.user_combo["values"] = self.db.get_users()

    def refresh_history(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

        name = self.current_user()
        if not name:
            self.history_frame.config(text="History")
            return

        records = self.db.get_records(name)
        self.history_frame.config(text=f"History - {name} ({len(records)} records)")
        for rec_id, stamp, weight, height, bmi, category in records:
            self.tree.insert(
                "",
                "end",
                iid=str(rec_id),
                values=(stamp, f"{weight:g}", f"{height * 100:g}", f"{bmi:.2f}", category),
                tags=(category,),
            )

    def delete_selected(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo("Delete record", "Select a record in the history first.")
            return
        if messagebox.askyesno("Delete record", "Delete the selected record?"):
            self.db.delete_record(int(selection[0]))
            self.refresh_users()
            self.refresh_history()

    def show_trend(self):
        name = self.current_user()
        if not name:
            messagebox.showinfo("Trend chart", "Enter or select a user name first.")
            return
        records = self.db.get_records(name)
        if not records:
            messagebox.showinfo("Trend chart", f"No records saved for '{name}' yet.")
            return

        try:
            import matplotlib.dates as mdates
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
            from matplotlib.figure import Figure
        except ImportError:
            messagebox.showinfo(
                "Matplotlib not installed",
                "The trend chart needs matplotlib.\n\nInstall it with:\n    pip install matplotlib",
            )
            return

        dates = [datetime.strptime(r[1], "%Y-%m-%d %H:%M:%S") for r in records]
        values = [r[4] for r in records]

        low = min(15, min(values) - 1)
        high = max(35, max(values) + 1)

        figure = Figure(figsize=(7, 4), dpi=100)
        ax = figure.add_subplot(111)

        # Coloured category bands
        ax.axhspan(low, 18.5, color=CATEGORY_COLOURS["Underweight"][0], alpha=0.12)
        ax.axhspan(18.5, 25, color=CATEGORY_COLOURS["Normal"][0], alpha=0.12)
        ax.axhspan(25, 30, color=CATEGORY_COLOURS["Overweight"][0], alpha=0.12)
        ax.axhspan(30, high, color=CATEGORY_COLOURS["Obese"][0], alpha=0.12)

        ax.plot(dates, values, marker="o", color="#2c3e50", linewidth=2)
        ax.set_ylim(low, high)
        ax.set_title(f"BMI trend - {name}")
        ax.set_ylabel("BMI")
        ax.grid(True, alpha=0.3)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b %Y"))
        figure.autofmt_xdate()
        figure.tight_layout()

        window = tk.Toplevel(self.root)
        window.title(f"BMI trend - {name}")
        canvas = FigureCanvasTkAgg(figure, master=window)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

    def on_close(self):
        self.db.close()
        self.root.destroy()


def main():
    db = Database(DB_PATH)
    root = tk.Tk()
    BMIApp(root, db)
    root.mainloop()


if __name__ == "__main__":
    main()
