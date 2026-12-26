"""Tkinter desktop GUI for the standalone OULAD student performance prediction demo.

Design principles:
  - Clean, conventional desktop layout with scrollable form and clear results panel.
  - Zero prediction-day / horizon selector displayed anywhere in the input form.
  - Zero classroom-attendance input (online platform activity only, explicitly labelled).
  - Never silently fills missing inputs with fabricated values or zeros.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from .config import RESEARCH_SCOPE_NOTICE
from .inference import (
    OPTIONAL_FEATURES_BY_SECTION,
    PRIMARY_FEATURES_BY_SECTION,
    InputValidationError,
    PredictionResult,
    StandaloneOuladPredictor,
    get_field_spec,
    get_gui_field_description,
)

SECTION_TITLES: dict[str, tuple[str, str]] = {
    "student": (
        "1. Student Information",
        "Optional demographic details recorded at registration. Leave blank if unavailable.",
    ),
    "course": (
        "2. Course & Registration Information",
        "Required course load and attempt history (plus optional course length and registration day).",
    ),
    "assessment": (
        "3. Assessment Information",
        "Course assessment counts and marks (0–100 scale). Leave score fields blank if none graded yet.",
    ),
    "vle": (
        "4. Learning Engagement Information (Online Platform Only)",
        "Online learning platform activity counts. This is NOT physical classroom attendance.",
    ),
}


class OuladDesktopApp:
    """Self-contained Tkinter window wrapping StandaloneOuladPredictor."""

    def __init__(self, root: tk.Tk, predictor: StandaloneOuladPredictor) -> None:
        self.root = root
        self.predictor = predictor
        self.vars: dict[str, tk.StringVar] = {}
        self.show_advanced = tk.BooleanVar(value=False)
        self.advanced_frames: list[ttk.Frame] = []

        self.root.title("OULAD Student Performance Prediction — Research Demonstration")
        self.root.geometry("980x760")
        self.root.minsize(780, 600)
        self.root.configure(bg="#F4F6F9")

        self._configure_styles()
        self._build_layout()

    def _configure_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("App.TFrame", background="#F4F6F9")
        style.configure("Card.TFrame", background="#FFFFFF", relief="solid", borderwidth=1)
        style.configure("Header.TFrame", background="#0F2747")
        style.configure("HeaderTitle.TLabel", background="#0F2747", foreground="#FFFFFF", font=("Segoe UI", 14, "bold"))
        style.configure("HeaderSub.TLabel", background="#0F2747", foreground="#CBD5E1", font=("Segoe UI", 9))
        style.configure("SectionTitle.TLabel", background="#FFFFFF", foreground="#0F2747", font=("Segoe UI", 11, "bold"))
        style.configure("SectionSub.TLabel", background="#FFFFFF", foreground="#475569", font=("Segoe UI", 9))
        style.configure("FieldLabel.TLabel", background="#FFFFFF", foreground="#1E293B", font=("Segoe UI", 9, "bold"))
        style.configure("FieldHelp.TLabel", background="#FFFFFF", foreground="#64748B", font=("Segoe UI", 8))
        style.configure("Body.TLabel", background="#FFFFFF", foreground="#1E293B", font=("Segoe UI", 9))
        style.configure("Warn.TLabel", background="#FEF3C7", foreground="#92400E", font=("Segoe UI", 9))
        style.configure("Err.TLabel", background="#FEE2E2", foreground="#991B1B", font=("Segoe UI", 9))
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), padding=(16, 7))
        style.configure("Secondary.TButton", font=("Segoe UI", 9), padding=(12, 6))

    def _build_layout(self) -> None:
        # Top Header
        header = ttk.Frame(self.root, style="Header.TFrame", padding=(18, 12))
        header.pack(fill="x")
        ttk.Label(
            header,
            text="OULAD Student Performance Prediction",
            style="HeaderTitle.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            header,
            text=RESEARCH_SCOPE_NOTICE,
            style="HeaderSub.TLabel",
            wraplength=920,
        ).pack(anchor="w", pady=(2, 0))

        # Main scrollable body
        body_outer = ttk.Frame(self.root, style="App.TFrame")
        body_outer.pack(fill="both", expand=True, padx=14, pady=10)

        canvas = tk.Canvas(body_outer, bg="#F4F6F9", highlightthickness=0)
        vscroll = ttk.Scrollbar(body_outer, orient="vertical", command=canvas.yview)
        self.form_container = ttk.Frame(canvas, style="App.TFrame")

        self.form_container.bind(
            "<Configure>",
            lambda _e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas_window = canvas.create_window((0, 0), window=self.form_container, anchor="nw")
        canvas.bind(
            "<Configure>",
            lambda e: canvas.itemconfigure(canvas_window, width=e.width),
        )
        canvas.configure(yscrollcommand=vscroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        vscroll.pack(side="right", fill="y")

        # Mouse wheel scrolling
        def _on_mousewheel(event: Any) -> None:
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind_all("<MouseWheel>", _on_mousewheel)

        # Build the 4 input sections
        for section_key in ("student", "course", "assessment", "vle"):
            self._build_section(section_key)

        # Controls Bar
        controls = ttk.Frame(self.form_container, style="App.TFrame", padding=(2, 6))
        controls.pack(fill="x", pady=(2, 8))

        ttk.Checkbutton(
            controls,
            text="Show optional detailed fields",
            variable=self.show_advanced,
            command=self._toggle_advanced,
        ).pack(side="left")

        btn_frame = ttk.Frame(controls, style="App.TFrame")
        btn_frame.pack(side="right")
        ttk.Button(
            btn_frame,
            text="Clear Fields",
            style="Secondary.TButton",
            command=self._clear_fields,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            btn_frame,
            text="Generate Prediction",
            style="Primary.TButton",
            command=self._on_predict,
        ).pack(side="left")

        # Inline error banner (hidden unless validation/runtime error occurs)
        self.error_var = tk.StringVar(value="")
        self.error_label = ttk.Label(
            self.form_container,
            textvariable=self.error_var,
            style="Err.TLabel",
            padding=(12, 8),
            wraplength=900,
        )

        # Results Card
        self.results_card = ttk.Frame(self.form_container, style="Card.TFrame", padding=(16, 14))
        self.results_card.pack(fill="x", pady=(4, 14))
        self._render_empty_results()

    def _build_section(self, section_key: str) -> None:
        title, subtitle = SECTION_TITLES[section_key]
        card = ttk.Frame(self.form_container, style="Card.TFrame", padding=(14, 10))
        card.pack(fill="x", pady=(0, 8))

        ttk.Label(card, text=title, style="SectionTitle.TLabel").pack(anchor="w")
        ttk.Label(card, text=subtitle, style="SectionSub.TLabel", wraplength=880).pack(
            anchor="w", pady=(1, 8)
        )

        primary_grid = ttk.Frame(card, style="Card.TFrame")
        primary_grid.configure(relief="flat", borderwidth=0)
        primary_grid.pack(fill="x")
        self._populate_fields_grid(primary_grid, PRIMARY_FEATURES_BY_SECTION[section_key])

        opt_features = OPTIONAL_FEATURES_BY_SECTION[section_key]
        if opt_features:
            adv_frame = ttk.Frame(card, style="Card.TFrame")
            adv_frame.configure(relief="flat", borderwidth=0)
            sep = ttk.Separator(adv_frame, orient="horizontal")
            sep.pack(fill="x", pady=(10, 6))
            ttk.Label(
                adv_frame,
                text="Optional Detailed Fields (leave blank if unavailable)",
                style="FieldHelp.TLabel",
            ).pack(anchor="w", pady=(0, 4))
            adv_grid = ttk.Frame(adv_frame, style="Card.TFrame")
            adv_grid.configure(relief="flat", borderwidth=0)
            adv_grid.pack(fill="x")
            self._populate_fields_grid(adv_grid, opt_features)
            self.advanced_frames.append(adv_frame)

    def _populate_fields_grid(self, parent: ttk.Frame, features: tuple[str, ...]) -> None:
        parent.columnconfigure(0, weight=1, uniform="col")
        parent.columnconfigure(1, weight=1, uniform="col")

        for idx, feat in enumerate(features):
            spec = get_field_spec(feat)
            r = idx // 2
            c = idx % 2

            cell = ttk.Frame(parent, style="Card.TFrame", padding=(0, 3, 16, 5))
            cell.configure(relief="flat", borderwidth=0)
            cell.grid(row=r, column=c, sticky="nsew")

            req_mark = " *" if spec.required else ""
            ttk.Label(cell, text=f"{spec.excel_header}{req_mark}", style="FieldLabel.TLabel").pack(
                anchor="w"
            )

            var = tk.StringVar(value="")
            self.vars[feat] = var

            if spec.kind == "categorical":
                choices = ("", *(spec.allowed_values or ()))
                widget: tk.Widget = ttk.Combobox(
                    cell,
                    textvariable=var,
                    values=choices,
                    state="readonly",
                    width=30,
                )
            else:
                widget = ttk.Entry(cell, textvariable=var, width=32)
            widget.pack(anchor="w", fill="x", pady=(2, 1))

            range_note = ""
            if spec.min_value is not None and spec.max_value is not None:
                hi = int(spec.max_value) if spec.kind == "integer" else f"{spec.max_value:g}"
                lo = int(spec.min_value) if spec.kind == "integer" else f"{spec.min_value:g}"
                range_note = f" (Range: {lo} to {hi})"
            help_text = f"{get_gui_field_description(feat)}{range_note}"
            ttk.Label(cell, text=help_text, style="FieldHelp.TLabel", wraplength=410).pack(
                anchor="w"
            )

    def _toggle_advanced(self) -> None:
        if self.show_advanced.get():
            for f in self.advanced_frames:
                f.pack(fill="x", pady=(4, 0))
        else:
            for f in self.advanced_frames:
                f.pack_forget()

    def _clear_fields(self) -> None:
        for var in self.vars.values():
            var.set("")
        self.error_var.set("")
        self.error_label.pack_forget()
        self._render_empty_results()

    def _render_empty_results(self) -> None:
        for w in self.results_card.winfo_children():
            w.destroy()
        ttk.Label(self.results_card, text="Prediction Results", style="SectionTitle.TLabel").pack(
            anchor="w"
        )
        ttk.Label(
            self.results_card,
            text="Complete the required fields (*) above and click 'Generate Prediction' to run both saved OULAD models.",
            style="SectionSub.TLabel",
        ).pack(anchor="w", pady=(4, 0))

    def _render_results(self, res: PredictionResult) -> None:
        for w in self.results_card.winfo_children():
            w.destroy()

        ttk.Label(self.results_card, text="Prediction Results", style="SectionTitle.TLabel").pack(
            anchor="w"
        )

        # Two side-by-side prediction cards
        grid = ttk.Frame(self.results_card, style="Card.TFrame")
        grid.configure(relief="flat", borderwidth=0)
        grid.pack(fill="x", pady=(8, 8))
        grid.columnconfigure(0, weight=1, uniform="res")
        grid.columnconfigure(1, weight=1, uniform="res")

        # Task A: Binary At-Risk (XGBoost)
        left = ttk.Frame(grid, style="Card.TFrame", padding=(12, 10))
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        ttk.Label(left, text="At-Risk Prediction (Binary XGBoost)", style="FieldLabel.TLabel").pack(
            anchor="w"
        )
        risk_color = "#B91C1C" if res.risk_class_id == 1 else "#047857"
        tk.Label(
            left,
            text=f"Class {res.risk_class_id}: {res.risk_label}",
            bg="#FFFFFF",
            fg=risk_color,
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w", pady=(4, 2))
        if res.risk_class_probabilities:
            ttk.Label(
                left,
                text="Uncalibrated class probabilities:",
                style="FieldHelp.TLabel",
            ).pack(anchor="w", pady=(4, 2))
            for lbl, prob in res.risk_class_probabilities.items():
                ttk.Label(
                    left,
                    text=f"  • {lbl}: {prob * 100:.2f}%",
                    style="Body.TLabel",
                ).pack(anchor="w")

        # Task B: Final-Result (Multiclass Balanced RF)
        right = ttk.Frame(grid, style="Card.TFrame", padding=(12, 10))
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        ttk.Label(
            right,
            text="Final-Result Prediction (Balanced Random Forest)",
            style="FieldLabel.TLabel",
        ).pack(anchor="w")
        tk.Label(
            right,
            text=f"Class {res.final_result_class_id}: {res.final_result_label}",
            bg="#FFFFFF",
            fg="#0F2747",
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w", pady=(4, 2))
        if res.final_result_probabilities:
            ttk.Label(
                right,
                text="Uncalibrated class probabilities (model outputs, not guaranteed outcomes):",
                style="FieldHelp.TLabel",
                wraplength=390,
            ).pack(anchor="w", pady=(4, 2))
            for lbl, prob in res.final_result_probabilities.items():
                ttk.Label(
                    right,
                    text=f"  • {lbl}: {prob * 100:.2f}%",
                    style="Body.TLabel",
                ).pack(anchor="w")

        # Calibration & completeness transparency notes
        ttk.Label(
            self.results_card,
            text=res.calibration_notice,
            style="Warn.TLabel",
            padding=(10, 6),
            wraplength=880,
        ).pack(fill="x", pady=(4, 4))

        meta_text = (
            f"Data completeness: {res.data_completeness}  |  "
            f"Derived fields: {len(res.derived_features)}  |  "
            f"Missing fields handled by pipeline imputer: {len(res.imputed_features)}"
        )
        ttk.Label(self.results_card, text=meta_text, style="FieldHelp.TLabel").pack(anchor="w")

        for w_msg in res.warnings:
            ttk.Label(
                self.results_card,
                text=f"Note: {w_msg}",
                style="FieldHelp.TLabel",
                wraplength=880,
            ).pack(anchor="w", pady=(2, 0))

    def _on_predict(self) -> None:
        self.error_var.set("")
        self.error_label.pack_forget()

        raw_inputs = {feat: var.get() for feat, var in self.vars.items()}
        try:
            result = self.predictor.predict(raw_inputs)
            self._render_results(result)
        except InputValidationError as exc:
            summary = "Please fix the following input issue(s):\n• " + "\n• ".join(exc.errors[:8])
            if len(exc.errors) > 8:
                summary += f"\n• ...and {len(exc.errors) - 8} more."
            self.error_var.set(summary)
            self.error_label.pack(fill="x", before=self.results_card, pady=(0, 6))
        except Exception as exc:
            messagebox.showerror(
                "Prediction Error",
                f"Unable to generate prediction using the saved models.\n\nDetails: {exc}",
            )


def launch_gui(predictor: StandaloneOuladPredictor) -> None:
    root = tk.Tk()
    OuladDesktopApp(root, predictor)
    root.mainloop()

