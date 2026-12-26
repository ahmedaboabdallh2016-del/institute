# -*- coding: utf-8 -*-
"""
نافذة التقارير (شهري، سنوي، تقرير انتهاء الدورة) مع دعم تصدير Excel
تعمل مع database.py و app.py في نفس المجلد على Pydroid 3
"""

import os
import sys
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

try:
    import arabic_reshaper
    from bidi.algorithm import get_display

    ARABIC_SUPPORT = True
except ImportError:
    ARABIC_SUPPORT = False

from database import InstituteDB


def ar(text) -> str:
    if text is None:
        return ""
    s = str(text)
    if not s or not ARABIC_SUPPORT:
        return s
    try:
        return get_display(arabic_reshaper.reshape(s))
    except Exception:
        return s


def format_report_text(rep: Dict) -> str:
    lines = [
        f"=== {rep.get('title', 'تقرير')} ===",
        "",
        f"إجمالي المسجلين: {rep.get('total', 0)}",
        f"أنهوا الدورة: {rep.get('completed', 0)}",
        f"ضمن الدورة الجارية: {rep.get('ongoing', 0)}",
        f"منزل: {rep.get('dropped', 0)}  |  مستبدل: {rep.get('replaced', 0)}",
        f"متوسط النسبة: {rep.get('avg_score', 0.0)}%",
    ]

    binfo = rep.get("batch_info")
    if binfo:
        lines.extend([
            "",
            "--- بيانات ومدة الدورة ---",
            f"الموقع: {binfo.get('location', '-')}",
            f"من تاريخ: {binfo.get('start_date') or '-'}  إلى: {binfo.get('end_date') or '-'}",
            f"المدة: {binfo.get('duration_days') or '-'} يوم",
        ])

    if rep.get("top3"):
        lines.extend(["", "--- الأوائل ---"])
        for idx, t in enumerate(rep["top3"], start=1):
            st = t.get("standing") or f"المركز {idx}"
            lines.append(f"{st}: {t['full_name']} ({t['score']} - {t['grade']})")

    if rep.get("grades"):
        lines.extend(["", "--- توزيع التقديرات ---"])
        for g, cnt in rep["grades"].items():
            lines.append(f"{g}: {cnt}")

    if rep.get("attendance"):
        lines.extend(["", "--- ملخص الحضور والغياب ---"])
        for st, cnt in rep["attendance"].items():
            lines.append(f"{st}: {cnt}")

    if rep.get("courses"):
        lines.extend(["", "--- الدورات ---"])
        for c in rep["courses"][:15]:
            lines.append(f"{c['course_name']}: {c['cnt']} متدرب (متوسط {c['avg_score'] or 0}%)")

    return "\n".join(lines)


class ReportsWindow(tk.Toplevel):
    """نافذة التقارير الشاملة: شهري، سنوي، وانتهاء الدورة."""

    def __init__(self, parent, db: InstituteDB):
        super().__init__(parent)
        self.db = db
        self.last_report: Dict[str, Optional[Dict]] = {
            "monthly": None,
            "annual": None,
            "completion": None,
        }

        self.title(ar("التقارير"))
        sw = max(self.winfo_screenwidth(), 460)
        sh = max(self.winfo_screenheight(), 720)
        w = int(sw * 0.98)
        h = int(sh * 0.92)
        self.geometry(f"{w}x{h}+{(sw - w)//2}+{(sh - h)//4}")
        self.configure(bg="#f4f6f9")

        header = tk.Frame(self, bg="#1f4e78", padx=10, pady=8)
        header.pack(fill="x")
        tk.Label(
            header,
            text=ar("نافذة التقارير والإحصائيات"),
            bg="#1f4e78",
            fg="white",
            font=("Arial", 12, "bold"),
        ).pack(side="right")
        tk.Button(
            header,
            text=ar("رجوع"),
            bg="#ffffff",
            fg="#1f4e78",
            font=("Arial", 9, "bold"),
            command=self.destroy,
            padx=10,
        ).pack(side="left")

        style = ttk.Style(self)
        style.configure("TNotebook.Tab", padding=(8, 6), font=("Arial", 9, "bold"))

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=4, pady=4)

        self.tab_m = tk.Frame(self.tabs, bg="#f4f6f9")
        self.tab_y = tk.Frame(self.tabs, bg="#f4f6f9")
        self.tab_c = tk.Frame(self.tabs, bg="#f4f6f9")

        self.tabs.add(self.tab_m, text=ar("تقرير شهري"))
        self.tabs.add(self.tab_y, text=ar("تقرير سنوي"))
        self.tabs.add(self.tab_c, text=ar("انتهاء الدورة"))

        self.years = self.db.get_available_years()
        self._build_monthly_tab()
        self._build_annual_tab()
        self._build_completion_tab()

    def _make_text_area(self, parent) -> tk.Text:
        host = tk.Frame(parent, bg="#f4f6f9", padx=6, pady=4)
        host.pack(fill="both", expand=True)
        sb = tk.Scrollbar(host, orient="vertical", width=26)
        sb.pack(side="right", fill="y")
        txt = tk.Text(
            host,
            wrap="word",
            font=("Arial", 9),
            bg="#ffffff",
            fg="#000000",
            yscrollcommand=sb.set,
            padx=10,
            pady=10,
        )
        txt.pack(side="left", fill="both", expand=True)
        sb.config(command=txt.yview)
        return txt

    def _set_text(self, widget: tk.Text, content: str):
        widget.config(state="normal")
        widget.delete("1.0", "end")
        for line in content.split("\n"):
            widget.insert("end", ar(line) + "\n")
        widget.config(state="disabled")

    def _export(self, key: str, default_name: str):
        rep = self.last_report.get(key)
        if not rep:
            messagebox.showinfo(ar("تنبيه"), ar("يرجى عرض التقرير أولًا قبل التصدير."), parent=self)
            return
        path = filedialog.asksaveasfilename(
            title=ar("حفظ التقرير Excel"),
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx")],
            initialfile=default_name,
            parent=self,
        )
        if not path:
            return
        try:
            cnt = self.db.export_report_to_excel(rep, path)
            messagebox.showinfo(ar("تم التصدير"), f"{ar(f'تم تصدير التقرير ({cnt} صف) إلى:')}\n{path}", parent=self)
        except ModuleNotFoundError:
            messagebox.showerror(ar("مكتبة ناقصة"), ar("يرجى تثبيت openpyxl من Pip لتصدير Excel."), parent=self)
        except Exception as exc:
            messagebox.showerror(ar("خطأ"), f"{ar('تعذّر تصدير التقرير:')}\n{exc}", parent=self)

    # ---------- 1) تقرير شهري ----------
    def _build_monthly_tab(self):
        top = tk.Frame(self.tab_m, bg="#ffffff", padx=10, pady=8, bd=1, relief="solid")
        top.pack(fill="x", padx=6, pady=6)

        row = tk.Frame(top, bg="#ffffff")
        row.pack(fill="x", pady=4)
        self.m_year_var = tk.StringVar(value=self.years[0])
        ttk.Combobox(row, textvariable=self.m_year_var, values=self.years, state="readonly", width=8, justify="center").pack(side="right", padx=4)
        tk.Label(row, text=ar("السنة:"), bg="#ffffff", font=("Arial", 9, "bold")).pack(side="right")

        months = [f"{i:02d}" for i in range(1, 13)]
        self.m_month_var = tk.StringVar(value=f"{datetime.now().month:02d}")
        ttk.Combobox(row, textvariable=self.m_month_var, values=months, state="readonly", width=6, justify="center").pack(side="left", padx=4)
        tk.Label(row, text=ar("الشهر:"), bg="#ffffff", font=("Arial", 9, "bold")).pack(side="left")

        btns = tk.Frame(top, bg="#ffffff")
        btns.pack(fill="x", pady=4)
        tk.Button(btns, text=ar("عرض التقرير"), bg="#1f4e78", fg="white", font=("Arial", 9, "bold"), command=self._run_monthly, pady=6).pack(side="right", padx=2, expand=True, fill="x")
        tk.Button(btns, text=ar("تصدير Excel"), bg="#15803d", fg="white", font=("Arial", 9, "bold"), command=lambda: self._export("monthly", f"تقرير_شهري_{self.m_year_var.get()}_{self.m_month_var.get()}.xlsx"), pady=6).pack(side="left", padx=2, expand=True, fill="x")

        self.m_txt = self._make_text_area(self.tab_m)
        self._run_monthly()

    def _run_monthly(self):
        ym = f"{self.m_year_var.get()}-{self.m_month_var.get()}"
        rep = self.db.get_monthly_report(ym)
        self.last_report["monthly"] = rep
        self._set_text(self.m_txt, format_report_text(rep))

    # ---------- 2) تقرير سنوي ----------
    def _build_annual_tab(self):
        top = tk.Frame(self.tab_y, bg="#ffffff", padx=10, pady=8, bd=1, relief="solid")
        top.pack(fill="x", padx=6, pady=6)

        row = tk.Frame(top, bg="#ffffff")
        row.pack(fill="x", pady=4)
        self.y_year_var = tk.StringVar(value=self.years[0])
        ttk.Combobox(row, textvariable=self.y_year_var, values=self.years, state="readonly", width=10, justify="center").pack(side="right", padx=4)
        tk.Label(row, text=ar("اختر السنة:"), bg="#ffffff", font=("Arial", 9, "bold")).pack(side="right")

        btns = tk.Frame(top, bg="#ffffff")
        btns.pack(fill="x", pady=4)
        tk.Button(btns, text=ar("عرض التقرير"), bg="#1f4e78", fg="white", font=("Arial", 9, "bold"), command=self._run_annual, pady=6).pack(side="right", padx=2, expand=True, fill="x")
        tk.Button(btns, text=ar("تصدير Excel"), bg="#15803d", fg="white", font=("Arial", 9, "bold"), command=lambda: self._export("annual", f"تقرير_سنوي_{self.y_year_var.get()}.xlsx"), pady=6).pack(side="left", padx=2, expand=True, fill="x")

        self.y_txt = self._make_text_area(self.tab_y)
        self._run_annual()

    def _run_annual(self):
        rep = self.db.get_annual_report(self.y_year_var.get())
        self.last_report["annual"] = rep
        self._set_text(self.y_txt, format_report_text(rep))

    # ---------- 3) تقرير انتهاء الدورة ----------
    def _build_completion_tab(self):
        top = tk.Frame(self.tab_c, bg="#ffffff", padx=10, pady=8, bd=1, relief="solid")
        top.pack(fill="x", padx=6, pady=6)

        tk.Label(top, text=ar("اختر الدورة / الدفعة:"), bg="#ffffff", font=("Arial", 9, "bold"), anchor="e").pack(fill="x")
        batches = self.db.get_batches_list()
        self.rep_batch_map: Dict[str, int] = {}
        labels: List[str] = []
        for b in batches:
            lbl = ar(f"{b['course_name']} — دفعة {b['batch_no']} ({b['trainees_count']})")
            self.rep_batch_map[lbl] = b["id"]
            labels.append(lbl)

        self.c_batch_var = tk.StringVar(value=labels[0] if labels else "")
        cb = ttk.Combobox(top, textvariable=self.c_batch_var, values=labels, state="readonly", justify="right")
        cb.pack(fill="x", pady=(2, 6))
        cb.bind("<<ComboboxSelected>>", lambda *_: self._run_completion())

        btns = tk.Frame(top, bg="#ffffff")
        btns.pack(fill="x", pady=4)
        tk.Button(btns, text=ar("عرض التقرير"), bg="#1f4e78", fg="white", font=("Arial", 9, "bold"), command=self._run_completion, pady=6).pack(side="right", padx=2, expand=True, fill="x")
        tk.Button(btns, text=ar("تصدير Excel"), bg="#15803d", fg="white", font=("Arial", 9, "bold"), command=lambda: self._export("completion", "تقرير_انتهاء_الدورة.xlsx"), pady=6).pack(side="left", padx=2, expand=True, fill="x")

        self.c_txt = self._make_text_area(self.tab_c)
        if labels:
            self._run_completion()

    def _run_completion(self):
        bid = self.rep_batch_map.get(self.c_batch_var.get())
        if not bid:
            return
        rep = self.db.get_course_completion_report(bid)
        self.last_report["completion"] = rep
        self._set_text(self.c_txt, format_report_text(rep))