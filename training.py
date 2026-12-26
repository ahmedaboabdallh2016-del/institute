# -*- coding: utf-8 -*-
"""
واجهة المرحلة الثانية: التعليم والتدريب (الحضور اليومي، المناهج والدروس، الانضباط)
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




def _find_arabic_font() -> Optional[str]:
    """البحث تلقائيًا عن خط يدعم العربية على أندرويد أو الكمبيوتر."""
    candidates = [
        "/system/fonts/NotoNaskhArabic-Regular.ttf",
        "/system/fonts/NotoSansArabic-Regular.ttf",
        "/system/fonts/DroidSansArabic.ttf",
        "/system/fonts/NotoNaskhArabicUI-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    # فحص أي ملف خط عربي في /system/fonts على أندرويد
    sys_fonts = "/system/fonts"
    if os.path.isdir(sys_fonts):
        for fn in os.listdir(sys_fonts):
            low = fn.lower()
            if ("arabic" in low or "naskh" in low) and low.endswith(".ttf"):
                return os.path.join(sys_fonts, fn)
    return None


def export_lessons_pdf(pdf_path: str, title: str, lessons: List[Dict]):
    """تصدير درس أو منهج كامل إلى ملف PDF مع دعم العربية."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    from reportlab.lib import colors

    font_path = _find_arabic_font()
    if font_path:
        font_name = "ArabicFont"
        if font_name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_name, font_path))
    else:
        font_name = "Helvetica"

    title_style = ParagraphStyle(
        "ArabicTitle",
        fontName=font_name,
        fontSize=16,
        leading=22,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#1f4e78"),
        spaceAfter=12,
    )
    h_style = ParagraphStyle(
        "ArabicHeading",
        fontName=font_name,
        fontSize=13,
        leading=19,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#0f766e"),
        spaceBefore=10,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "ArabicBody",
        fontName=font_name,
        fontSize=11,
        leading=18,
        alignment=TA_RIGHT,
        textColor=colors.black,
        spaceAfter=8,
    )

    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36,
    )
    story = [Paragraph(ar(title), title_style), Spacer(1, 8)]

    for les in lessons:
        heading = f"الدرس ({les.get('lesson_order', 1)}): {les.get('title', '')}"
        story.append(Paragraph(ar(heading), h_style))
        content = (les.get("content") or "").strip()
        if content:
            for line in content.splitlines():
                line = line.strip()
                if line:
                    story.append(Paragraph(ar(line), body_style))
                else:
                    story.append(Spacer(1, 6))
        else:
            story.append(Paragraph(ar("(لا يوجد محتوى نصي مسجّل لهذا الدرس)"), body_style))
        story.append(Spacer(1, 10))

    doc.build(story)




def extract_text_from_pdf(pdf_path: str) -> str:
    """استخراج النص من ملف PDF لإضافته كدرس داخل المنهج."""
    from pypdf import PdfReader

    reader = PdfReader(pdf_path)
    parts: List[str] = []
    for page in reader.pages:
        t = (page.extract_text() or "").strip()
        if t:
            parts.append(t)
    return "\n\n".join(parts)


ATT_STATUSES = ["حاضر", "غائب", "متأخر", "إجازة"]
LOG_TYPES = ["إشادة", "ملاحظة", "مخالفة"]


class TrainingHubWindow(tk.Toplevel):
    """نافذة المرحلة الثانية: الحضور، الدروس والمناهج، الانضباط."""

    def __init__(self, parent, db: InstituteDB, username: str = "admin", role: str = "admin"):
        super().__init__(parent)
        self.db = db
        self.current_user = username
        self.current_role = role

        self.title(ar("التعليم والتدريب"))
        sw = max(self.winfo_screenwidth(), 460)
        sh = max(self.winfo_screenheight(), 720)
        w = int(sw * 0.98)
        h = int(sh * 0.92)
        self.geometry(f"{w}x{h}+{(sw - w)//2}+{(sh - h)//4}")
        self.configure(bg="#f4f6f9")

        # رأس الصفحة
        header = tk.Frame(self, bg="#0f766e", padx=10, pady=8)
        header.pack(fill="x")
        tk.Label(
            header,
            text=ar("قسم التعليم والتدريب (المرحلة الثانية)"),
            bg="#0f766e",
            fg="white",
            font=("Arial", 12, "bold"),
        ).pack(side="right")
        tk.Button(
            header,
            text=ar("رجوع"),
            bg="#ffffff",
            fg="#0f766e",
            font=("Arial", 9, "bold"),
            command=self.destroy,
            padx=10,
        ).pack(side="left")

        # التبويبات
        style = ttk.Style(self)
        style.configure("TNotebook.Tab", padding=(10, 6), font=("Arial", 9, "bold"))

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=4, pady=4)

        self.tab_att = tk.Frame(self.tabs, bg="#f4f6f9")
        self.tab_lessons = tk.Frame(self.tabs, bg="#f4f6f9")
        self.tab_disc = tk.Frame(self.tabs, bg="#f4f6f9")

        self.tabs.add(self.tab_att, text=ar("الحضور اليومي"))
        self.tabs.add(self.tab_lessons, text=ar("الدروس والمناهج"))
        self.tabs.add(self.tab_disc, text=ar("الانضباط"))

        self._build_attendance_tab()
        self._build_lessons_tab()
        self._build_discipline_tab()

    # ==========================================================
    # 1) تبويب الحضور اليومي
    # ==========================================================
    def _build_attendance_tab(self):
        top = tk.Frame(self.tab_att, bg="#ffffff", padx=10, pady=8, bd=1, relief="solid")
        top.pack(fill="x", padx=6, pady=6)

        tk.Label(top, text=ar("اختر الدفعة:"), bg="#ffffff", font=("Arial", 9, "bold"), anchor="e").pack(fill="x")
        batches = self.db.get_batches_list()
        self.batch_map: Dict[str, int] = {}
        batch_labels: List[str] = []
        for b in batches:
            lbl = ar(f"{b['course_name']} — دفعة {b['batch_no']} ({b['trainees_count']})")
            self.batch_map[lbl] = b["id"]
            batch_labels.append(lbl)

        self.att_batch_var = tk.StringVar(value=batch_labels[0] if batch_labels else "")
        self.att_batch_cb = ttk.Combobox(top, textvariable=self.att_batch_var, values=batch_labels, state="readonly", justify="right")
        self.att_batch_cb.pack(fill="x", pady=(2, 6))
        self.att_batch_cb.bind("<<ComboboxSelected>>", lambda *_: self._load_attendance())

        date_row = tk.Frame(top, bg="#ffffff")
        date_row.pack(fill="x")
        tk.Label(date_row, text=ar("التاريخ:"), bg="#ffffff", font=("Arial", 9, "bold")).pack(side="right", padx=(6, 0))
        self.att_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(date_row, textvariable=self.att_date_var, width=14, justify="center").pack(side="right", padx=4)
        tk.Button(
            date_row,
            text=ar("تحميل الكشف"),
            bg="#1f4e78",
            fg="white",
            font=("Arial", 9, "bold"),
            command=self._load_attendance,
            padx=10,
        ).pack(side="left")

        # مدة الدورة المحددة
        self.att_duration_var = tk.StringVar(value=ar("مدة الدورة: -"))
        tk.Label(
            top,
            textvariable=self.att_duration_var,
            bg="#f8fafc",
            fg="#334155",
            font=("Arial", 8, "bold"),
            pady=3,
        ).pack(fill="x", pady=(6, 0))

        # زر تحضير الكل (تحديد الكل حاضر)
        bulk_row = tk.Frame(self.tab_att, bg="#f4f6f9", padx=6, pady=2)
        bulk_row.pack(fill="x")
        tk.Button(
            bulk_row,
            text=ar("تحضير الكل (تحديد الكل حاضر)"),
            bg="#0f766e",
            fg="white",
            font=("Arial", 9, "bold"),
            command=self._mark_all_present,
            pady=6,
        ).pack(fill="x")

        # ملخص الحضور
        self.att_sum_var = tk.StringVar(value=ar("حاضر: 0 | غائب: 0 | متأخر: 0 | إجازة: 0"))
        tk.Label(
            self.tab_att,
            textvariable=self.att_sum_var,
            bg="#e0f2fe",
            fg="#0369a1",
            font=("Arial", 9, "bold"),
            pady=6,
        ).pack(fill="x", padx=6, pady=(0, 4))

        # أزرار تسجيل الحالة للمحدد
        bar = tk.Frame(self.tab_att, bg="#f4f6f9", padx=6, pady=4)
        bar.pack(fill="x")
        for idx, (st, color) in enumerate([("حاضر", "#15803d"), ("غائب", "#b91c1c"), ("متأخر", "#b45309"), ("إجازة", "#1d4ed8")]):
            tk.Button(
                bar,
                text=ar(st),
                bg=color,
                fg="white",
                font=("Arial", 9, "bold"),
                command=lambda s=st: self._mark_selected_attendance(s),
                pady=6,
            ).grid(row=0, column=3 - idx, sticky="ew", padx=2)
            bar.columnconfigure(idx, weight=1)

        # قائمة المتدربين
        lframe = tk.Frame(self.tab_att, bg="#f4f6f9", padx=6, pady=4)
        lframe.pack(fill="both", expand=True)
        sb = tk.Scrollbar(lframe, orient="vertical", width=26)
        sb.pack(side="right", fill="y")
        self.att_list = tk.Listbox(lframe, font=("Arial", 9), fg="#000000", bg="#ffffff", yscrollcommand=sb.set, justify="right")
        self.att_list.pack(side="left", fill="both", expand=True)
        sb.config(command=self.att_list.yview)
        self.att_rows: List[Dict] = []

        if batch_labels:
            self._load_attendance()

    def _check_date_in_duration(self, bid: int, date_str: str) -> bool:
        info = self.db.get_batch_info(bid)
        if not info or not info.get("start_date") or not info.get("end_date"):
            return True
        if info["start_date"] <= date_str <= info["end_date"]:
            return True
        return messagebox.askyesno(
            ar("تنبيه مدة الدورة"),
            ar(f"التاريخ {date_str} خارج مدة الدورة\n({info['start_date']} إلى {info['end_date']}).\nهل تريد المتابعة؟"),
            parent=self,
        )

    def _load_attendance(self):
        self.att_list.delete(0, "end")
        self.att_rows.clear()
        bid = self.batch_map.get(self.att_batch_var.get())
        if not bid:
            return
        info = self.db.get_batch_info(bid)
        if info and info.get("start_date") and info.get("end_date"):
            dur = info.get("duration_days") or "-"
            self.att_duration_var.set(
                ar(f"مدة الدورة: {info['start_date']} إلى {info['end_date']}  ({dur} يوم)")
            )
        else:
            self.att_duration_var.set(ar("مدة الدورة: غير محددة"))

        d = self.att_date_var.get().strip()
        rows = self.db.get_batch_attendance(bid, d)
        totals = self.db.get_batch_attendance_totals(bid)
        for r in rows:
            rd = dict(r)
            self.att_rows.append(rd)
            t = totals.get(rd["trainee_id"], {"حاضر": 0, "غائب": 0})
            self.att_list.insert(
                "end",
                ar(f"[{rd['status']}]  {rd['full_name']}  (ح:{t.get('حاضر',0)}/غ:{t.get('غائب',0)})"),
            )
        counts = self.db.get_attendance_summary(bid, d)
        self.att_sum_var.set(
            ar(f"حاضر: {counts.get('حاضر', 0)} | غائب: {counts.get('غائب', 0)} | متأخر: {counts.get('متأخر', 0)} | إجازة: {counts.get('إجازة', 0)}")
        )

    def _mark_all_present(self):
        if self.current_role not in ("admin", "editor"):
            messagebox.showwarning(ar("صلاحيات غير كافية"), ar("حسابك للمشاهدة فقط."), parent=self)
            return
        bid = self.batch_map.get(self.att_batch_var.get())
        if not bid:
            return
        d = self.att_date_var.get().strip()
        if not self._check_date_in_duration(bid, d):
            return
        cnt = self.db.set_batch_attendance_all(bid, d, "حاضر", recorded_by=self.current_user)
        self._load_attendance()
        messagebox.showinfo(ar("تم التحضير"), ar(f"تم تحضير جميع المتدربين ({cnt}) ليوم {d}."), parent=self)

    def _mark_selected_attendance(self, status: str):
        if self.current_role not in ("admin", "editor"):
            messagebox.showwarning(ar("صلاحيات غير كافية"), ar("حسابك للمشاهدة فقط."), parent=self)
            return
        sel = self.att_list.curselection()
        bid = self.batch_map.get(self.att_batch_var.get())
        if not sel or not bid:
            messagebox.showinfo(ar("تنبيه"), ar("يرجى اختيار متدرب من القائمة أولًا."), parent=self)
            return
        d = self.att_date_var.get().strip()
        if not self._check_date_in_duration(bid, d):
            return
        idx = sel[0]
        rec = self.att_rows[idx]
        self.db.set_attendance(rec["trainee_id"], bid, d, status, recorded_by=self.current_user)
        self._load_attendance()
        self.att_list.selection_set(idx)
        self.att_list.see(idx)

    # ==========================================================
    # 2) تبويب الدروس والمناهج
    # ==========================================================
    def _build_lessons_tab(self):
        top = tk.Frame(self.tab_lessons, bg="#ffffff", padx=10, pady=8, bd=1, relief="solid")
        top.pack(fill="x", padx=6, pady=6)

        tk.Label(top, text=ar("اختر الدورة:"), bg="#ffffff", font=("Arial", 9, "bold"), anchor="e").pack(fill="x")
        courses = self.db.get_courses_list()
        self.course_id_map: Dict[str, int] = {}
        c_labels: List[str] = []
        for c in courses:
            lbl = ar(c["name"])
            self.course_id_map[lbl] = c["id"]
            c_labels.append(lbl)

        self.lesson_course_var = tk.StringVar(value=c_labels[0] if c_labels else "")
        cb = ttk.Combobox(top, textvariable=self.lesson_course_var, values=c_labels, state="readonly", justify="right")
        cb.pack(fill="x", pady=(2, 4))
        cb.bind("<<ComboboxSelected>>", lambda *_: self._load_lessons())

        # نموذج إضافة/عرض درس
        form = tk.Frame(self.tab_lessons, bg="#ffffff", padx=10, pady=8, bd=1, relief="solid")
        form.pack(fill="x", padx=6, pady=4)

        row1 = tk.Frame(form, bg="#ffffff")
        row1.pack(fill="x", pady=2)
        tk.Label(row1, text=ar("رقم الدرس:"), bg="#ffffff", font=("Arial", 9, "bold")).pack(side="right", padx=(6, 0))
        self.lesson_order_var = tk.StringVar(value="1")
        tk.Entry(row1, textvariable=self.lesson_order_var, width=6, justify="center").pack(side="right", padx=4)
        tk.Label(row1, text=ar("عنوان الدرس:"), bg="#ffffff", font=("Arial", 9, "bold")).pack(side="right", padx=(8, 0))
        self.lesson_title_var = tk.StringVar()
        tk.Entry(form, textvariable=self.lesson_title_var, justify="right").pack(fill="x", ipady=4, pady=3)

        tk.Label(form, text=ar("المحتوى / الملاحظات:"), bg="#ffffff", font=("Arial", 9, "bold"), anchor="e").pack(fill="x")
        self.lesson_content = tk.Text(form, height=4, font=("Arial", 9), wrap="word")
        self.lesson_content.pack(fill="x", pady=3)

        btns = tk.Frame(form, bg="#ffffff")
        btns.pack(fill="x", pady=4)
        tk.Button(btns, text=ar("حفظ درس"), bg="#15803d", fg="white", font=("Arial", 9, "bold"), command=self._save_lesson, pady=5).pack(side="right", padx=2, expand=True, fill="x")
        tk.Button(btns, text=ar("حذف المحدد"), bg="#b91c1c", fg="white", font=("Arial", 9, "bold"), command=self._delete_lesson, pady=5).pack(side="left", padx=2, expand=True, fill="x")

        pdf_btns = tk.Frame(form, bg="#ffffff")
        pdf_btns.pack(fill="x", pady=(2, 2))
        tk.Button(pdf_btns, text=ar("تصدير الدرس PDF"), bg="#1e3a8a", fg="white", font=("Arial", 9, "bold"), command=self._export_single_lesson_pdf, pady=5).pack(side="right", padx=2, expand=True, fill="x")
        tk.Button(pdf_btns, text=ar("تصدير المنهج كامل PDF"), bg="#6d28d9", fg="white", font=("Arial", 9, "bold"), command=self._export_course_pdf, pady=5).pack(side="left", padx=2, expand=True, fill="x")

        tk.Button(
            form,
            text=ar("استيراد درس من ملف PDF"),
            bg="#0f766e",
            fg="white",
            font=("Arial", 9, "bold"),
            command=self._import_lesson_pdf,
            pady=5,
        ).pack(fill="x", pady=(2, 2))

        # قائمة الدروس
        lframe = tk.Frame(self.tab_lessons, bg="#f4f6f9", padx=6, pady=4)
        lframe.pack(fill="both", expand=True)
        sb = tk.Scrollbar(lframe, orient="vertical", width=26)
        sb.pack(side="right", fill="y")
        self.lessons_list = tk.Listbox(lframe, font=("Arial", 9), fg="#000000", bg="#ffffff", yscrollcommand=sb.set, justify="right")
        self.lessons_list.pack(side="left", fill="both", expand=True)
        sb.config(command=self.lessons_list.yview)
        self.lessons_list.bind("<<ListboxSelect>>", self._on_select_lesson)
        self.lesson_rows: List[Dict] = []

        if c_labels:
            self._load_lessons()

    def _load_lessons(self):
        self.lessons_list.delete(0, "end")
        self.lesson_rows.clear()
        cid = self.course_id_map.get(self.lesson_course_var.get())
        if not cid:
            return
        for r in self.db.get_lessons(cid):
            d = dict(r)
            self.lesson_rows.append(d)
            self.lessons_list.insert("end", ar(f"({d['lesson_order']}) {d['title']}"))

    def _on_select_lesson(self, *_):
        sel = self.lessons_list.curselection()
        if not sel:
            return
        d = self.lesson_rows[sel[0]]
        self.lesson_order_var.set(str(d["lesson_order"]))
        self.lesson_title_var.set(d["title"])
        self.lesson_content.delete("1.0", "end")
        self.lesson_content.insert("1.0", d["content"] or "")

    def _save_lesson(self):
        if self.current_role not in ("admin", "editor"):
            messagebox.showwarning(ar("صلاحيات غير كافية"), ar("حسابك للمشاهدة فقط."), parent=self)
            return
        cid = self.course_id_map.get(self.lesson_course_var.get())
        title = self.lesson_title_var.get().strip()
        if not cid or not title:
            messagebox.showwarning(ar("تنبيه"), ar("يرجى اختيار الدورة وكتابة عنوان الدرس."), parent=self)
            return
        try:
            order = int(self.lesson_order_var.get().strip() or "1")
        except ValueError:
            order = 1
        content = self.lesson_content.get("1.0", "end").strip()
        self.db.save_lesson(cid, title, content, order)
        self.lesson_title_var.set("")
        self.lesson_content.delete("1.0", "end")
        self._load_lessons()
        messagebox.showinfo(ar("تم"), ar("تم حفظ الدرس بنجاح."), parent=self)

    def _delete_lesson(self):
        if self.current_role != "admin":
            messagebox.showwarning(ar("صلاحيات غير كافية"), ar("الحذف للمدير فقط."), parent=self)
            return
        sel = self.lessons_list.curselection()
        if not sel:
            return
        lid = self.lesson_rows[sel[0]]["id"]
        self.db.delete_lesson(lid)
        self._load_lessons()


    def _export_single_lesson_pdf(self):
        sel = self.lessons_list.curselection()
        if not sel:
            title = self.lesson_title_var.get().strip()
            content = self.lesson_content.get("1.0", "end").strip()
            if not title:
                messagebox.showinfo(ar("تنبيه"), ar("يرجى اختيار درس من القائمة أو كتابته أولًا."), parent=self)
                return
            try:
                order = int(self.lesson_order_var.get().strip() or "1")
            except ValueError:
                order = 1
            les = {"lesson_order": order, "title": title, "content": content}
        else:
            les = self.lesson_rows[sel[0]]

        path = filedialog.asksaveasfilename(
            title=ar("حفظ الدرس PDF"),
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf")],
            initialfile=f"lesson_{les.get('lesson_order', 1)}.pdf",
            parent=self,
        )
        if not path:
            return
        try:
            export_lessons_pdf(path, f"درس: {les['title']}", [les])
            messagebox.showinfo(ar("تم التصدير"), f"{ar('تم تصدير الدرس بنجاح إلى:')}\n{path}", parent=self)
        except ModuleNotFoundError:
            messagebox.showerror(
                ar("مكتبة ناقصة"),
                ar("يرجى تثبيت مكتبة reportlab من تبويب INSTALL في Pip داخل Pydroid."),
                parent=self,
            )
        except Exception as exc:
            messagebox.showerror(ar("خطأ"), f"{ar('تعذّر تصدير ملف PDF:')}\n{exc}", parent=self)

    def _export_course_pdf(self):
        cid = self.course_id_map.get(self.lesson_course_var.get())
        if not cid or not self.lesson_rows:
            messagebox.showinfo(ar("تنبيه"), ar("لا توجد دروس مسجلة في هذه الدورة لتصديرها."), parent=self)
            return
        course_title = next(
            (c["name"] for c in self.db.get_courses_list() if c["id"] == cid),
            "المنهج الدراسي",
        )
        path = filedialog.asksaveasfilename(
            title=ar("حفظ المنهج PDF"),
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf")],
            initialfile="course_curriculum.pdf",
            parent=self,
        )
        if not path:
            return
        try:
            export_lessons_pdf(path, f"منهج دورة: {course_title}", self.lesson_rows)
            messagebox.showinfo(
                ar("تم التصدير"),
                f"{ar(f'تم تصدير المنهج كامل ({len(self.lesson_rows)} درس) إلى:')}\n{path}",
                parent=self,
            )
        except ModuleNotFoundError:
            messagebox.showerror(
                ar("مكتبة ناقصة"),
                ar("يرجى تثبيت مكتبة reportlab من تبويب INSTALL في Pip داخل Pydroid."),
                parent=self,
            )
        except Exception as exc:
            messagebox.showerror(ar("خطأ"), f"{ar('تعذّر تصدير ملف PDF:')}\n{exc}", parent=self)


    def _import_lesson_pdf(self):
        if self.current_role not in ("admin", "editor"):
            messagebox.showwarning(ar("صلاحيات غير كافية"), ar("حسابك للمشاهدة فقط."), parent=self)
            return
        cid = self.course_id_map.get(self.lesson_course_var.get())
        if not cid:
            messagebox.showinfo(ar("تنبيه"), ar("يرجى اختيار الدورة أولًا."), parent=self)
            return
        path = filedialog.askopenfilename(
            title=ar("اختر ملف PDF للدرس"),
            filetypes=[("PDF files", "*.pdf")],
            parent=self,
        )
        if not path:
            return
        try:
            text = extract_text_from_pdf(path)
            if not text:
                messagebox.showwarning(
                    ar("تنبيه"),
                    ar("لم يُعثر على نص قابل للاستخراج (قد يكون الملف عبارة عن صور ممسوحة ضوئيًا)."),
                    parent=self,
                )
                return
            base_name = os.path.splitext(os.path.basename(path))[0].replace("_", " ").strip()
            next_order = max((r.get("lesson_order", 0) for r in self.lesson_rows), default=0) + 1
            self.lesson_order_var.set(str(next_order))
            self.lesson_title_var.set(base_name or f"درس {next_order}")
            self.lesson_content.delete("1.0", "end")
            self.lesson_content.insert("1.0", text)
            if messagebox.askyesno(
                ar("نجح الاستيراد"),
                ar(f"تم استخراج النص من الملف بنجاح.\nهل تريد حفظه مباشرة كدرس رقم ({next_order}) في هذه الدورة؟"),
                parent=self,
            ):
                self._save_lesson()
        except ModuleNotFoundError:
            messagebox.showerror(
                ar("مكتبة ناقصة"),
                ar("يرجى تثبيت مكتبة pypdf من تبويب INSTALL في Pip داخل Pydroid."),
                parent=self,
            )
        except Exception as exc:
            messagebox.showerror(ar("خطأ"), f"{ar('تعذّر استيراد ملف PDF:')}\n{exc}", parent=self)

    # ==========================================================
    # 3) تبويب الانضباط والملاحظات
    # ==========================================================
    def _build_discipline_tab(self):
        form = tk.Frame(self.tab_disc, bg="#ffffff", padx=10, pady=8, bd=1, relief="solid")
        form.pack(fill="x", padx=6, pady=6)

        srow = tk.Frame(form, bg="#ffffff")
        srow.pack(fill="x", pady=2)
        tk.Button(srow, text=ar("بحث"), bg="#1f4e78", fg="white", font=("Arial", 9, "bold"), command=self._search_trainee_disc, padx=10).pack(side="left")
        self.disc_search_var = tk.StringVar()
        tk.Entry(srow, textvariable=self.disc_search_var, justify="right").pack(side="right", fill="x", expand=True, padx=(6, 0))

        self.disc_trainee_map: Dict[str, int] = {}
        self.disc_trainee_var = tk.StringVar()
        self.disc_trainee_cb = ttk.Combobox(form, textvariable=self.disc_trainee_var, state="readonly", justify="right")
        self.disc_trainee_cb.pack(fill="x", pady=4)

        trow = tk.Frame(form, bg="#ffffff")
        trow.pack(fill="x", pady=2)
        self.disc_type_map = {ar(t): t for t in LOG_TYPES}
        self.disc_type_var = tk.StringVar(value=ar("إشادة"))
        ttk.Combobox(trow, textvariable=self.disc_type_var, values=list(self.disc_type_map.keys()), state="readonly", width=10, justify="right").pack(side="right")
        self.disc_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(trow, textvariable=self.disc_date_var, width=12, justify="center").pack(side="left")

        tk.Label(form, text=ar("الوصف / السبب:"), bg="#ffffff", font=("Arial", 9, "bold"), anchor="e").pack(fill="x")
        self.disc_desc_var = tk.StringVar()
        tk.Entry(form, textvariable=self.disc_desc_var, justify="right").pack(fill="x", ipady=4, pady=3)

        btns = tk.Frame(form, bg="#ffffff")
        btns.pack(fill="x", pady=4)
        tk.Button(btns, text=ar("تسجيل الملاحظة"), bg="#15803d", fg="white", font=("Arial", 9, "bold"), command=self._save_disc, pady=5).pack(side="right", padx=2, expand=True, fill="x")
        tk.Button(btns, text=ar("حذف المحدد"), bg="#b91c1c", fg="white", font=("Arial", 9, "bold"), command=self._delete_disc, pady=5).pack(side="left", padx=2, expand=True, fill="x")

        lframe = tk.Frame(self.tab_disc, bg="#f4f6f9", padx=6, pady=4)
        lframe.pack(fill="both", expand=True)
        sb = tk.Scrollbar(lframe, orient="vertical", width=26)
        sb.pack(side="right", fill="y")
        self.disc_list = tk.Listbox(lframe, font=("Arial", 9), fg="#000000", bg="#ffffff", yscrollcommand=sb.set, justify="right")
        self.disc_list.pack(side="left", fill="both", expand=True)
        sb.config(command=self.disc_list.yview)
        self.disc_rows: List[Dict] = []

        self._load_disc()

    def _search_trainee_disc(self):
        q = self.disc_search_var.get().strip()
        if not q:
            return
        rows = self.db.search_trainees_quick(q, limit=25)
        self.disc_trainee_map.clear()
        labels = []
        for r in rows:
            lbl = ar(f"{r['full_name']} (#{r['display_id']})")
            self.disc_trainee_map[lbl] = r["id"]
            labels.append(lbl)
        self.disc_trainee_cb["values"] = labels
        if labels:
            self.disc_trainee_var.set(labels[0])
        else:
            messagebox.showinfo(ar("تنبيه"), ar("لم يتم العثور على متدرب بهذا الاسم أو الرقم."), parent=self)

    def _load_disc(self):
        self.disc_list.delete(0, "end")
        self.disc_rows.clear()
        for r in self.db.get_discipline_logs(limit=80):
            d = dict(r)
            self.disc_rows.append(d)
            self.disc_list.insert("end", ar(f"[{d['log_type']}] {d['full_name']} — {d['description']} ({d['log_date']})"))

    def _save_disc(self):
        if self.current_role not in ("admin", "editor"):
            messagebox.showwarning(ar("صلاحيات غير كافية"), ar("حسابك للمشاهدة فقط."), parent=self)
            return
        tid = self.disc_trainee_map.get(self.disc_trainee_var.get())
        desc = self.disc_desc_var.get().strip()
        if not tid or not desc:
            messagebox.showwarning(ar("تنبيه"), ar("يرجى البحث عن متدرب وكتابة الوصف."), parent=self)
            return
        ltype = self.disc_type_map.get(self.disc_type_var.get(), "ملاحظة")
        ldate = self.disc_date_var.get().strip()
        self.db.add_discipline_log(tid, ltype, desc, ldate, self.current_user)
        self.disc_desc_var.set("")
        self._load_disc()
        messagebox.showinfo(ar("تم"), ar("تم تسجيل الملاحظة الانضباطية."), parent=self)

    def _delete_disc(self):
        if self.current_role != "admin":
            messagebox.showwarning(ar("صلاحيات غير كافية"), ar("الحذف للمدير فقط."), parent=self)
            return
        sel = self.disc_list.curselection()
        if not sel:
            return
        self.db.delete_discipline_log(self.disc_rows[sel[0]]["id"])
        self._load_disc()