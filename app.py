import sys
import time
import threading
import os
import tkinter as tk

from bank_statement_processor.controller import run
from bank_statement_processor.logger_utils import ( 
    setup_logger, log_exception, is_trial_expired, has_valid_license
)
from tkinter import filedialog, ttk, messagebox

from bank_statement_processor.messages import *


class StatementProcessorApp(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title(APP_NAME)
        self.geometry("460x350")
        self.resizable(False, False)
        self.eval("tk::PlaceWindow . center")

        self.container = tk.Frame(self, padx=30, pady=20)
        self.container.pack(expand=True, fill="both")

        self.bank_var = tk.StringVar(value="Select Bank")

        self.build_ui()
        self.show_landing()

    def build_ui(self):
        tk.Label(
            self.container,
            text=APP_NAME,
            font=("Segoe UI", 18, "bold")
        ).pack(pady=(0, 4))

        tk.Label(
            self.container,
            text=TAGLINE,
            font=("Segoe UI", 10),
            fg="gray"
        ).pack(pady=(0, 10))

        # Bank dropdown
        tk.OptionMenu(
            self.container,
            self.bank_var,
            "Axis Bank",
            "SBI Bank",
            "Union Bank",
            "South Indian Bank",
            "ICICI Bank"
        ).pack(pady=(0, 10))

        self.status_label = tk.Label(
            self.container,
            font=("Segoe UI", 10),
            wraplength=380,
            justify="center"
        )
        self.status_label.pack(pady=(0, 12))

        self.progress = ttk.Progressbar(
            self.container,
            orient="horizontal",
            length=320,
            mode="determinate"
        )

        self.button_frame = tk.Frame(self.container)
        self.button_frame.pack(pady=15)

        tk.Label(
            self.container,
            text=FOOTER_DISCLAIMER,
            font=("Segoe UI", 8),
            fg="gray",
            justify="center",
            wraplength=380
        ).pack(side="bottom", pady=(10, 0))

    def clear_buttons(self):
        for w in self.button_frame.winfo_children():
            w.destroy()

    # ---------- STATES ----------

    def show_landing(self):
        self.status_label.config(text=LANDING_TEXT)
        self.progress.pack_forget()
        self.clear_buttons()

        tk.Button(
            self.button_frame,
            text="Select Bank Statement (CSV)",
            font=("Segoe UI", 11, "bold"),
            width=26,
            height=2,
            command=self.select_file
        ).pack()

    def show_processing(self):
        self.status_label.config(text=PROCESSING_TEXT)
        self.progress["value"] = 0
        self.progress.pack(pady=(10, 0))
        self.clear_buttons()

    def show_success(self, output_path):
        filename = os.path.basename(output_path)

        self.status_label.config(
            text=f"{SUCCESS_TITLE}\n\n{SUCCESS_SUBTEXT}\n\n{filename}"
        )

        self.progress.pack_forget()
        self.clear_buttons()

        tk.Button(
            self.button_frame,
            text="Process Another Statement",
            width=22,
            command=self.show_landing
        ).pack(side="left", padx=10)

        tk.Button(
            self.button_frame,
            text="Exit Application",
            width=14,
            command=self.destroy
        ).pack(side="right", padx=10)

    def show_error(self, error_key):
        msg = ERRORS.get(error_key, ERRORS["unknown"])
        self.status_label.config(text=msg)
        self.progress.pack_forget()
        self.clear_buttons()

        tk.Button(
            self.button_frame,
            text="Back",
            width=12,
            command=self.show_landing
        ).pack()

    # ---------- ACTIONS ----------

    def select_file(self):
        if is_trial_expired() and not has_valid_license():
            self.show_error("license_required")
            return
        
        if self.bank_var.get() == "Select Bank":
            self.show_error("bank_mismatch")
            return

        path = filedialog.askopenfilename(
            title="Select bank statement CSV",
            filetypes=[("CSV Files", "*.csv")],
            defaultextension=".csv"
        )

        if not path:
            return

        # Check if output already exists
        output_path = path.replace(".csv", "_updated.csv")
        if os.path.exists(output_path):
            replace = messagebox.askyesno(
                "File Exists",
                "An updated file already exists.\n\nDo you want to replace it?"
            )
            if not replace:
                return

        self.show_processing()

        threading.Thread(
            target=self.run_processing,
            args=(path, self.bank_var.get()),
            daemon=True
        ).start()

    def run_processing(self, path, bank_name):
        try:
            # Visual-only progress
            for i in range(1, 7):
                time.sleep(0.35)
                self.progress["value"] = i * 15

            output = run(path, bank_name)

            self.progress["value"] = 100
            time.sleep(0.3)

            self.after(0, lambda: self.show_success(output))

        # except ValueError as ve:
        #     msg = str(ve)
        #     self.after(0, lambda m=msg: self.show_error(m))

        except Exception as e:
            log_exception("UI_RUN_PROCESSING", e)
            self.after(0, lambda: self.show_error("processing_error"))


if __name__ == "__main__":
    setup_logger()
    app = StatementProcessorApp()
    app.mainloop()
