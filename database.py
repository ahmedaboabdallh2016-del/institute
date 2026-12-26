# -*- coding: utf-8 -*-
"""
قاعدة بيانات نظام إدارة الدورات التدريبية (SQLite)
متوافق مع ملف: كشف الدورات التدريبية
جاهز للتشغيل على Pydroid 3 وأجهزة الكمبيوتر
"""

import hashlib
import os
import shutil
import re
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional, Tuple

DB_DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "institute.db")

DEFAULT_STATUSES = [
    "ضمن الدورة الجارية",
    "أنهى الدورة",
    "منزل",
    "مستبدل",
]

RANK_LABELS = {
    1: "الأول",
    2: "الثاني",
    3: "الثالث",
}


def clean_text(value) -> str:
    """تنظيف النصوص من المسافات الزائدة والتطويل وتوحيد بعض الصيغ."""
    if value is None:
        return ""
    s = str(value).strip()
    s = re.sub(r"\s+", " ", s)
    s = s.replace("ـ", "")  # إزالة التطويل مثل الثالثـة
    return s


def normalize_status(value: str) -> str:
    s = clean_text(value)
    if s in ("أنهئ الدورة", "انهى الدورة", "انهئ الدورة"):
        return "أنهى الدورة"
    return s if s else "ضمن الدورة الجارية"


def parse_date(value) -> str:
    """تحويل التواريخ إلى الصيغة الموحدة YYYY-MM-DD."""
    if value is None or str(value).strip() == "":
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    s = clean_text(value).replace("م", "").replace(".", "/").replace("-", "/")
    for fmt in ("%Y/%m/%d", "%d/%m/%Y", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return s


def calculate_grade(score: Optional[float]) -> str:
    """حساب التقدير تلقائيًا حسب السلم المعتمد في المعهد."""
    if score is None:
        return ""
    if score >= 90:
        return "ممتاز"
    if score >= 80:
        return "جيد جداً"
    if score >= 65:
        return "جيد"
    if score >= 50:
        return "مقبول"
    return "ضعيف"


class InstituteDB:
    def __init__(self, db_path: str = DB_DEFAULT_PATH):
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.init_schema()

    def init_schema(self):
        cur = self.conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS divisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL
            );

            CREATE TABLE IF NOT EXISTS units (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                division_id INTEGER,
                name TEXT NOT NULL,
                UNIQUE(division_id, name),
                FOREIGN KEY (division_id) REFERENCES divisions(id)
            );

            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                default_location TEXT DEFAULT 'المركز التدريبي'
            );

            CREATE TABLE IF NOT EXISTS batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER NOT NULL,
                batch_no INTEGER NOT NULL,
                location TEXT DEFAULT 'المركز التدريبي',
                start_date TEXT,
                end_date TEXT,
                UNIQUE(course_id, batch_no),
                FOREIGN KEY (course_id) REFERENCES courses(id)
            );

            CREATE TABLE IF NOT EXISTS trainees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                external_id INTEGER UNIQUE,
                full_name TEXT NOT NULL,
                financial_no TEXT,
                division_id INTEGER,
                unit_id INTEGER,
                phone TEXT,
                notes TEXT,
                FOREIGN KEY (division_id) REFERENCES divisions(id),
                FOREIGN KEY (unit_id) REFERENCES units(id)
            );

            CREATE TABLE IF NOT EXISTS enrollments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trainee_id INTEGER NOT NULL,
                batch_id INTEGER NOT NULL,
                score REAL,
                grade TEXT,
                standing TEXT,
                status TEXT DEFAULT 'ضمن الدورة الجارية',
                notes TEXT,
                updated_at TEXT,
                updated_by TEXT,
                selected INTEGER DEFAULT 0,
                UNIQUE(trainee_id, batch_id),
                FOREIGN KEY (trainee_id) REFERENCES trainees(id) ON DELETE CASCADE,
                FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'admin'
            );

            CREATE TABLE IF NOT EXISTS lessons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER NOT NULL,
                lesson_order INTEGER DEFAULT 1,
                title TEXT NOT NULL,
                content TEXT DEFAULT '',
                created_at TEXT,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trainee_id INTEGER NOT NULL,
                batch_id INTEGER NOT NULL,
                att_date TEXT NOT NULL,
                status TEXT DEFAULT 'حاضر',
                note TEXT DEFAULT '',
                recorded_by TEXT DEFAULT 'المسؤول',
                UNIQUE(trainee_id, batch_id, att_date),
                FOREIGN KEY (trainee_id) REFERENCES trainees(id) ON DELETE CASCADE,
                FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS discipline_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trainee_id INTEGER NOT NULL,
                log_date TEXT NOT NULL,
                log_type TEXT DEFAULT 'ملاحظة',
                description TEXT NOT NULL,
                recorded_by TEXT DEFAULT 'المسؤول',
                FOREIGN KEY (trainee_id) REFERENCES trainees(id) ON DELETE CASCADE
            );
            """
        )
        self.conn.commit()

    def close(self):
        self.conn.close()

    # ---------- دوال مساعدة للجداول المرجعية ----------
    def get_or_create_division(self, name: str) -> Optional[int]:
        name = clean_text(name)
        if not name:
            return None
        row = self.conn.execute("SELECT id FROM divisions WHERE name = ?", (name,)).fetchone()
        if row:
            return row["id"]
        cur = self.conn.execute("INSERT INTO divisions (name) VALUES (?)", (name,))
        return cur.lastrowid

    def get_or_create_unit(self, division_id: Optional[int], name: str) -> Optional[int]:
        name = clean_text(name)
        if not name:
            return None
        row = self.conn.execute(
            "SELECT id FROM units WHERE division_id IS ? AND name = ?",
            (division_id, name),
        ).fetchone()
        if row:
            return row["id"]
        cur = self.conn.execute(
            "INSERT INTO units (division_id, name) VALUES (?, ?)",
            (division_id, name),
        )
        return cur.lastrowid

    def get_or_create_course(self, name: str, location: str = "المركز التدريبي") -> int:
        name = clean_text(name) or "دورة غير محددة"
        location = clean_text(location) or "المركز التدريبي"
        row = self.conn.execute("SELECT id FROM courses WHERE name = ?", (name,)).fetchone()
        if row:
            return row["id"]
        cur = self.conn.execute(
            "INSERT INTO courses (name, default_location) VALUES (?, ?)",
            (name, location),
        )
        return cur.lastrowid

    def get_or_create_batch(
        self,
        course_id: int,
        batch_no: int,
        location: str = "المركز التدريبي",
        start_date: str = "",
        end_date: str = "",
    ) -> int:
        location = clean_text(location) or "المركز التدريبي"
        start_date = parse_date(start_date)
        end_date = parse_date(end_date)
        row = self.conn.execute(
            "SELECT id FROM batches WHERE course_id = ? AND batch_no = ?",
            (course_id, batch_no),
        ).fetchone()
        if row:
            return row["id"]
        cur = self.conn.execute(
            """
            INSERT INTO batches (course_id, batch_no, location, start_date, end_date)
            VALUES (?, ?, ?, ?, ?)
            """,
            (course_id, batch_no, location, start_date, end_date),
        )
        return cur.lastrowid

    # ---------- إضافة / تعديل / حذف سجل ----------
    def save_enrollment_record(
        self,
        full_name: str,
        division: str,
        unit: str,
        course_name: str,
        batch_no: int,
        score: Optional[float] = None,
        status: str = "ضمن الدورة الجارية",
        location: str = "المركز التدريبي",
        start_date: str = "",
        end_date: str = "",
        financial_no: str = "",
        notes: str = "",
        updated_by: str = "المسؤول",
        external_id: Optional[int] = None,
        standing: str = "",
        updated_at: Optional[str] = None,
        selected: int = 0,
        enrollment_id: Optional[int] = None,
    ) -> int:
        full_name = clean_text(full_name)
        financial_no = clean_text(financial_no)
        notes = clean_text(notes)
        updated_by = clean_text(updated_by) or "المسؤول"
        status = normalize_status(status)
        standing = clean_text(standing)
        grade = calculate_grade(score)
        ts = updated_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        div_id = self.get_or_create_division(division)
        unit_id = self.get_or_create_unit(div_id, unit)
        course_id = self.get_or_create_course(course_name, location)
        batch_id = self.get_or_create_batch(course_id, int(batch_no or 1), location, start_date, end_date)

        # إذا كان تعديل سجل موجود
        if enrollment_id is not None:
            row = self.conn.execute(
                "SELECT trainee_id FROM enrollments WHERE id = ?",
                (enrollment_id,),
            ).fetchone()
            if row:
                trainee_id = row["trainee_id"]
                self.conn.execute(
                    """
                    UPDATE trainees
                    SET full_name = ?, financial_no = ?, division_id = ?, unit_id = ?
                    WHERE id = ?
                    """,
                    (full_name, financial_no, div_id, unit_id, trainee_id),
                )
                self.conn.execute(
                    """
                    UPDATE enrollments
                    SET batch_id = ?, score = ?, grade = ?, standing = ?, status = ?,
                        notes = ?, updated_at = ?, updated_by = ?, selected = ?
                    WHERE id = ?
                    """,
                    (batch_id, score, grade, standing, status, notes, ts, updated_by, selected, enrollment_id),
                )
                self.conn.commit()
                return enrollment_id

        # البحث عن المتدرب بالمعرف الخارجي أو الرقم المالي أو الاسم
        trainee_id = None
        if external_id is not None:
            r = self.conn.execute("SELECT id FROM trainees WHERE external_id = ?", (external_id,)).fetchone()
            if r:
                trainee_id = r["id"]
        if trainee_id is None and financial_no:
            r = self.conn.execute("SELECT id FROM trainees WHERE financial_no = ?", (financial_no,)).fetchone()
            if r:
                trainee_id = r["id"]
        if trainee_id is None:
            r = self.conn.execute("SELECT id FROM trainees WHERE full_name = ?", (full_name,)).fetchone()
            if r:
                trainee_id = r["id"]

        if trainee_id is None:
            cur = self.conn.execute(
                """
                INSERT INTO trainees (external_id, full_name, financial_no, division_id, unit_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (external_id, full_name, financial_no, div_id, unit_id),
            )
            trainee_id = cur.lastrowid
        else:
            self.conn.execute(
                """
                UPDATE trainees
                SET full_name = ?, financial_no = COALESCE(NULLIF(?, ''), financial_no),
                    division_id = COALESCE(?, division_id),
                    unit_id = COALESCE(?, unit_id)
                WHERE id = ?
                """,
                (full_name, financial_no, div_id, unit_id, trainee_id),
            )

        existing = self.conn.execute(
            "SELECT id FROM enrollments WHERE trainee_id = ? AND batch_id = ?",
            (trainee_id, batch_id),
        ).fetchone()
        if existing:
            self.conn.execute(
                """
                UPDATE enrollments
                SET score = ?, grade = ?, standing = ?, status = ?, notes = ?,
                    updated_at = ?, updated_by = ?, selected = ?
                WHERE id = ?
                """,
                (score, grade, standing, status, notes, ts, updated_by, selected, existing["id"]),
            )
            eid = existing["id"]
        else:
            cur = self.conn.execute(
                """
                INSERT INTO enrollments (
                    trainee_id, batch_id, score, grade, standing, status,
                    notes, updated_at, updated_by, selected
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (trainee_id, batch_id, score, grade, standing, status, notes, ts, updated_by, selected),
            )
            eid = cur.lastrowid

        self.conn.commit()
        return eid

    def delete_enrollment(self, enrollment_id: int):
        self.conn.execute("DELETE FROM enrollments WHERE id = ?", (enrollment_id,))
        self.conn.commit()

    # ---------- حساب المراتب (الأوائل) تلقائيًا ----------
    def recalculate_standings(self, batch_id: Optional[int] = None) -> int:
        """حساب الأول والثاني والثالث لكل دفعة بناءً على النسبة."""
        if batch_id is not None:
            batch_ids = [batch_id]
        else:
            batch_ids = [r["id"] for r in self.conn.execute("SELECT id FROM batches").fetchall()]

        updated = 0
        for bid in batch_ids:
            self.conn.execute("UPDATE enrollments SET standing = '' WHERE batch_id = ?", (bid,))
            rows = self.conn.execute(
                """
                SELECT id, score FROM enrollments
                WHERE batch_id = ? AND score IS NOT NULL
                ORDER BY score DESC, id ASC
                """,
                (bid,),
            ).fetchall()
            for idx, r in enumerate(rows[:3], start=1):
                self.conn.execute(
                    "UPDATE enrollments SET standing = ? WHERE id = ?",
                    (RANK_LABELS[idx], r["id"]),
                )
                updated += 1
        self.conn.commit()
        return updated

    # ---------- الاستعلامات والتصفية ----------
    def count_records(
        self,
        search: str = "",
        division: str = "",
        course: str = "",
        status: str = "",
    ) -> int:
        sql = """
            SELECT COUNT(*)
            FROM enrollments e
            JOIN trainees t ON t.id = e.trainee_id
            JOIN batches b ON b.id = e.batch_id
            JOIN courses c ON c.id = b.course_id
            LEFT JOIN divisions d ON d.id = t.division_id
            WHERE 1=1
        """
        params: List = []
        if search:
            q = f"%{clean_text(search)}%"
            sql += " AND (t.full_name LIKE ? OR t.financial_no LIKE ? OR CAST(COALESCE(t.external_id, t.id) AS TEXT) LIKE ?)"
            params.extend([q, q, q])
        if division and division != "الكل":
            sql += " AND d.name = ?"
            params.append(division)
        if course and course != "الكل":
            sql += " AND c.name = ?"
            params.append(course)
        if status and status != "الكل":
            sql += " AND e.status = ?"
            params.append(status)
        return self.conn.execute(sql, params).fetchone()[0]

    def fetch_records(
        self,
        search: str = "",
        division: str = "",
        course: str = "",
        status: str = "",
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> List[sqlite3.Row]:
        sql = """
            SELECT
                e.id AS enrollment_id,
                e.selected,
                COALESCE(t.external_id, t.id) AS display_id,
                t.full_name,
                COALESCE(t.financial_no, '') AS financial_no,
                COALESCE(d.name, '') AS division,
                COALESCE(u.name, '') AS unit,
                c.name AS course_name,
                b.location,
                b.batch_no,
                COALESCE(e.grade, '') AS grade,
                COALESCE(e.standing, '') AS standing,
                e.score,
                COALESCE(b.start_date, '') AS start_date,
                COALESCE(b.end_date, '') AS end_date,
                COALESCE(e.status, '') AS status,
                COALESCE(e.notes, '') AS notes,
                COALESCE(e.updated_at, '') AS updated_at,
                COALESCE(e.updated_by, '') AS updated_by
            FROM enrollments e
            JOIN trainees t ON t.id = e.trainee_id
            JOIN batches b ON b.id = e.batch_id
            JOIN courses c ON c.id = b.course_id
            LEFT JOIN divisions d ON d.id = t.division_id
            LEFT JOIN units u ON u.id = t.unit_id
            WHERE 1=1
        """
        params: List = []
        if search:
            q = f"%{clean_text(search)}%"
            sql += " AND (t.full_name LIKE ? OR t.financial_no LIKE ? OR CAST(COALESCE(t.external_id, t.id) AS TEXT) LIKE ?)"
            params.extend([q, q, q])
        if division and division != "الكل":
            sql += " AND d.name = ?"
            params.append(division)
        if course and course != "الكل":
            sql += " AND c.name = ?"
            params.append(course)
        if status and status != "الكل":
            sql += " AND e.status = ?"
            params.append(status)

        sql += " ORDER BY b.start_date DESC, e.score DESC, t.full_name ASC"
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            params.extend([int(limit), int(offset)])
        return self.conn.execute(sql, params).fetchall()

    def get_summary_stats(self) -> Dict[str, object]:
        total = self.conn.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0]
        completed = self.conn.execute(
            "SELECT COUNT(*) FROM enrollments WHERE status = 'أنهى الدورة'"
        ).fetchone()[0]
        ongoing = self.conn.execute(
            "SELECT COUNT(*) FROM enrollments WHERE status = 'ضمن الدورة الجارية'"
        ).fetchone()[0]
        avg_score = self.conn.execute(
            "SELECT AVG(score) FROM enrollments WHERE score IS NOT NULL"
        ).fetchone()[0]
        return {
            "total": total,
            "completed": completed,
            "ongoing": ongoing,
            "avg_score": round(avg_score, 1) if avg_score is not None else 0.0,
        }

    def get_filter_options(self) -> Dict[str, List[str]]:
        divisions = [r["name"] for r in self.conn.execute("SELECT name FROM divisions ORDER BY name").fetchall()]
        units = [r["name"] for r in self.conn.execute("SELECT DISTINCT name FROM units ORDER BY name").fetchall()]
        courses = [r["name"] for r in self.conn.execute("SELECT name FROM courses ORDER BY name").fetchall()]
        locations = [r["location"] for r in self.conn.execute("SELECT DISTINCT location FROM batches ORDER BY location").fetchall()]
        if "المركز التدريبي" not in locations:
            locations.insert(0, "المركز التدريبي")
        return {
            "divisions": divisions,
            "units": units,
            "courses": courses,
            "locations": locations,
            "statuses": DEFAULT_STATUSES,
        }



    # ---------- دوال المرحلة الأولى: النسخ الاحتياطي وملف المتدرب والصلاحيات ----------
    def backup_database(self, backup_dir: Optional[str] = None) -> str:
        """إنشاء نسخة احتياطية مؤرّخة من قاعدة البيانات لحمايتها من الضياع."""
        if not backup_dir:
            backup_dir = os.path.join(os.path.dirname(os.path.abspath(self.db_path)), "backups")
        os.makedirs(backup_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = os.path.join(backup_dir, f"institute_backup_{stamp}.db")
        self.conn.commit()
        shutil.copy2(self.db_path, dest)
        return dest

    def get_trainee_history(self, full_name: str, financial_no: str = "") -> List[sqlite3.Row]:
        """استرجاع جميع الدورات والتقييمات الخاصة بمتدرب واحد."""
        if financial_no:
            return self.conn.execute(
                """
                SELECT c.name AS course_name, b.batch_no, b.location, b.start_date, b.end_date,
                       e.score, e.grade, e.standing, e.status, e.notes,
                       COALESCE(d.name, '') AS division, COALESCE(u.name, '') AS unit
                FROM enrollments e
                JOIN trainees t ON t.id = e.trainee_id
                JOIN batches b ON b.id = e.batch_id
                JOIN courses c ON c.id = b.course_id
                LEFT JOIN divisions d ON d.id = t.division_id
                LEFT JOIN units u ON u.id = t.unit_id
                WHERE t.financial_no = ? OR t.full_name = ?
                ORDER BY b.start_date DESC
                """,
                (clean_text(financial_no), clean_text(full_name)),
            ).fetchall()
        return self.conn.execute(
            """
            SELECT c.name AS course_name, b.batch_no, b.location, b.start_date, b.end_date,
                   e.score, e.grade, e.standing, e.status, e.notes,
                   COALESCE(d.name, '') AS division, COALESCE(u.name, '') AS unit
            FROM enrollments e
            JOIN trainees t ON t.id = e.trainee_id
            JOIN batches b ON b.id = e.batch_id
            JOIN courses c ON c.id = b.course_id
            LEFT JOIN divisions d ON d.id = t.division_id
            LEFT JOIN units u ON u.id = t.unit_id
            WHERE t.full_name = ?
            ORDER BY b.start_date DESC
            """,
            (clean_text(full_name),),
        ).fetchall()

    @staticmethod
    def _hash_password(password: str) -> str:
        return hashlib.sha256(password.encode("utf-8")).hexdigest()

    def ensure_default_admin(self):
        cnt = self.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if cnt == 0:
            self.conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                ("admin", self._hash_password("1234"), "admin"),
            )
            self.conn.commit()

    def verify_user(self, username: str, password: str) -> Optional[str]:
        """التحقق من اسم المستخدم وكلمة المرور وإرجاع الصلاحية (admin/editor/viewer)."""
        self.ensure_default_admin()
        row = self.conn.execute(
            "SELECT role, password_hash FROM users WHERE username = ?",
            (clean_text(username),),
        ).fetchone()
        if row and row["password_hash"] == self._hash_password(password):
            return row["role"]
        return None

    def list_users(self) -> List[sqlite3.Row]:
        self.ensure_default_admin()
        return self.conn.execute(
            "SELECT id, username, role FROM users ORDER BY id ASC"
        ).fetchall()

    def create_user(self, username: str, password: str, role: str = "editor") -> bool:
        username = clean_text(username)
        if not username or not password:
            return False
        if role not in ("admin", "editor", "viewer"):
            role = "editor"
        try:
            self.conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (username, self._hash_password(password), role),
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            self.conn.execute(
                "UPDATE users SET password_hash = ?, role = ? WHERE username = ?",
                (self._hash_password(password), role, username),
            )
            self.conn.commit()
            return True

    def delete_user(self, user_id: int) -> bool:
        row = self.conn.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row or row["username"] == "admin":
            return False
        self.conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        self.conn.commit()
        return True

    # ---------- دوال المرحلة الثانية: الدروس والمناهج ----------
    def get_courses_list(self) -> List[sqlite3.Row]:
        return self.conn.execute(
            "SELECT id, name, default_location FROM courses ORDER BY name"
        ).fetchall()

    def get_lessons(self, course_id: int) -> List[sqlite3.Row]:
        return self.conn.execute(
            """
            SELECT id, course_id, lesson_order, title, content, created_at
            FROM lessons
            WHERE course_id = ?
            ORDER BY lesson_order ASC, id ASC
            """,
            (course_id,),
        ).fetchall()

    def save_lesson(
        self,
        course_id: int,
        title: str,
        content: str = "",
        lesson_order: int = 1,
        lesson_id: Optional[int] = None,
    ) -> int:
        title = clean_text(title)
        content = content.strip()
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if lesson_id is not None:
            self.conn.execute(
                """
                UPDATE lessons
                SET course_id = ?, lesson_order = ?, title = ?, content = ?
                WHERE id = ?
                """,
                (course_id, int(lesson_order or 1), title, content, lesson_id),
            )
            self.conn.commit()
            return lesson_id
        cur = self.conn.execute(
            """
            INSERT INTO lessons (course_id, lesson_order, title, content, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (course_id, int(lesson_order or 1), title, content, ts),
        )
        self.conn.commit()
        return cur.lastrowid

    def delete_lesson(self, lesson_id: int):
        self.conn.execute("DELETE FROM lessons WHERE id = ?", (lesson_id,))
        self.conn.commit()

    # ---------- دوال المرحلة الثانية: الحضور اليومي ----------
    def get_batches_list(self) -> List[sqlite3.Row]:
        return self.conn.execute(
            """
            SELECT b.id, c.name AS course_name, b.batch_no, b.location, b.start_date, b.end_date,
                   COUNT(e.id) AS trainees_count
            FROM batches b
            JOIN courses c ON c.id = b.course_id
            LEFT JOIN enrollments e ON e.batch_id = b.id
            GROUP BY b.id
            ORDER BY b.start_date DESC, c.name ASC, b.batch_no DESC
            """
        ).fetchall()

    def get_batch_attendance(self, batch_id: int, att_date: str) -> List[sqlite3.Row]:
        att_date = parse_date(att_date) or datetime.now().strftime("%Y-%m-%d")
        return self.conn.execute(
            """
            SELECT
                t.id AS trainee_id,
                COALESCE(t.external_id, t.id) AS display_id,
                t.full_name,
                COALESCE(a.status, 'حاضر') AS status,
                COALESCE(a.note, '') AS note
            FROM enrollments e
            JOIN trainees t ON t.id = e.trainee_id
            LEFT JOIN attendance a
                ON a.trainee_id = t.id AND a.batch_id = e.batch_id AND a.att_date = ?
            WHERE e.batch_id = ?
            ORDER BY t.full_name ASC
            """,
            (att_date, batch_id),
        ).fetchall()

    def set_attendance(
        self,
        trainee_id: int,
        batch_id: int,
        att_date: str,
        status: str,
        note: str = "",
        recorded_by: str = "المسؤول",
    ):
        att_date = parse_date(att_date) or datetime.now().strftime("%Y-%m-%d")
        status = clean_text(status) or "حاضر"
        note = clean_text(note)
        self.conn.execute(
            """
            INSERT INTO attendance (trainee_id, batch_id, att_date, status, note, recorded_by)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(trainee_id, batch_id, att_date)
            DO UPDATE SET status = excluded.status, note = excluded.note, recorded_by = excluded.recorded_by
            """,
            (trainee_id, batch_id, att_date, status, note, clean_text(recorded_by) or "المسؤول"),
        )
        self.conn.commit()

    def get_attendance_summary(self, batch_id: int, att_date: str) -> Dict[str, int]:
        rows = self.get_batch_attendance(batch_id, att_date)
        counts = {"حاضر": 0, "غائب": 0, "متأخر": 0, "إجازة": 0}
        for r in rows:
            s = r["status"]
            counts[s] = counts.get(s, 0) + 1
        return counts

    # ---------- دوال المرحلة الثانية: الانضباط والملاحظات ----------
    def search_trainees_quick(self, query: str, limit: int = 30) -> List[sqlite3.Row]:
        q = f"%{clean_text(query)}%"
        return self.conn.execute(
            """
            SELECT id, COALESCE(external_id, id) AS display_id, full_name
            FROM trainees
            WHERE full_name LIKE ? OR financial_no LIKE ? OR CAST(COALESCE(external_id, id) AS TEXT) LIKE ?
            ORDER BY full_name ASC
            LIMIT ?
            """,
            (q, q, q, limit),
        ).fetchall()

    def get_discipline_logs(self, search: str = "", limit: int = 100) -> List[sqlite3.Row]:
        sql = """
            SELECT
                l.id,
                l.log_date,
                l.log_type,
                l.description,
                l.recorded_by,
                t.id AS trainee_id,
                COALESCE(t.external_id, t.id) AS display_id,
                t.full_name
            FROM discipline_logs l
            JOIN trainees t ON t.id = l.trainee_id
            WHERE 1=1
        """
        params: List = []
        if search:
            q = f"%{clean_text(search)}%"
            sql += " AND (t.full_name LIKE ? OR l.description LIKE ?)"
            params.extend([q, q])
        sql += " ORDER BY l.log_date DESC, l.id DESC LIMIT ?"
        params.append(limit)
        return self.conn.execute(sql, params).fetchall()

    def add_discipline_log(
        self,
        trainee_id: int,
        log_type: str,
        description: str,
        log_date: str = "",
        recorded_by: str = "المسؤول",
    ) -> int:
        log_date = parse_date(log_date) or datetime.now().strftime("%Y-%m-%d")
        cur = self.conn.execute(
            """
            INSERT INTO discipline_logs (trainee_id, log_date, log_type, description, recorded_by)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                trainee_id,
                log_date,
                clean_text(log_type) or "ملاحظة",
                clean_text(description),
                clean_text(recorded_by) or "المسؤول",
            ),
        )
        self.conn.commit()
        return cur.lastrowid

    def delete_discipline_log(self, log_id: int):
        self.conn.execute("DELETE FROM discipline_logs WHERE id = ?", (log_id,))
        self.conn.commit()


    def get_batch_info(self, batch_id: int) -> Optional[Dict]:
        row = self.conn.execute(
            """
            SELECT b.id, c.name AS course_name, b.batch_no, b.location,
                   COALESCE(b.start_date, '') AS start_date,
                   COALESCE(b.end_date, '') AS end_date,
                   COUNT(e.id) AS trainees_count
            FROM batches b
            JOIN courses c ON c.id = b.course_id
            LEFT JOIN enrollments e ON e.batch_id = b.id
            WHERE b.id = ?
            GROUP BY b.id
            """,
            (batch_id,),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["duration_days"] = None
        if d["start_date"] and d["end_date"]:
            try:
                dt1 = datetime.strptime(d["start_date"], "%Y-%m-%d")
                dt2 = datetime.strptime(d["end_date"], "%Y-%m-%d")
                d["duration_days"] = max((dt2 - dt1).days + 1, 1)
            except ValueError:
                pass
        return d

    def set_batch_attendance_all(
        self,
        batch_id: int,
        att_date: str,
        status: str = "حاضر",
        recorded_by: str = "المسؤول",
    ) -> int:
        """تحضير أو تحديث حالة جميع المتدربين في دفعة واحدة لتاريخ محدد."""
        att_date = parse_date(att_date) or datetime.now().strftime("%Y-%m-%d")
        status = clean_text(status) or "حاضر"
        user = clean_text(recorded_by) or "المسؤول"
        rows = self.conn.execute(
            "SELECT trainee_id FROM enrollments WHERE batch_id = ?",
            (batch_id,),
        ).fetchall()
        for r in rows:
            self.conn.execute(
                """
                INSERT INTO attendance (trainee_id, batch_id, att_date, status, note, recorded_by)
                VALUES (?, ?, ?, ?, '', ?)
                ON CONFLICT(trainee_id, batch_id, att_date)
                DO UPDATE SET status = excluded.status, recorded_by = excluded.recorded_by
                """,
                (r["trainee_id"], batch_id, att_date, status, user),
            )
        self.conn.commit()
        return len(rows)

    def get_batch_attendance_totals(self, batch_id: int) -> Dict[int, Dict[str, int]]:
        """إجمالي الحضور والغياب لكل متدرب على مدار مدة الدورة."""
        rows = self.conn.execute(
            """
            SELECT trainee_id, status, COUNT(*) AS cnt
            FROM attendance
            WHERE batch_id = ?
            GROUP BY trainee_id, status
            """,
            (batch_id,),
        ).fetchall()
        out: Dict[int, Dict[str, int]] = {}
        for r in rows:
            tid = r["trainee_id"]
            out.setdefault(tid, {"حاضر": 0, "غائب": 0, "متأخر": 0, "إجازة": 0})
            out[tid][r["status"]] = r["cnt"]
        return out

    # ---------- دوال التقارير (شهري، سنوي، انتهاء الدورة) ----------
    def get_available_years(self) -> List[str]:
        rows = self.conn.execute(
            """
            SELECT DISTINCT substr(start_date, 1, 4) AS y
            FROM batches
            WHERE start_date IS NOT NULL AND length(start_date) >= 4
            ORDER BY y DESC
            """
        ).fetchall()
        years = [r["y"] for r in rows if r["y"] and r["y"].isdigit()]
        cur_y = str(datetime.now().year)
        if cur_y not in years:
            years.insert(0, cur_y)
        return years

    def _build_period_report(self, where_sql: str, params: tuple, title: str) -> Dict:
        summary = self.conn.execute(
            f"""
            SELECT
                COUNT(e.id) AS total,
                SUM(CASE WHEN e.status = 'أنهى الدورة' THEN 1 ELSE 0 END) AS completed,
                SUM(CASE WHEN e.status = 'ضمن الدورة الجارية' THEN 1 ELSE 0 END) AS ongoing,
                SUM(CASE WHEN e.status = 'منزل' THEN 1 ELSE 0 END) AS dropped,
                SUM(CASE WHEN e.status = 'مستبدل' THEN 1 ELSE 0 END) AS replaced,
                AVG(e.score) AS avg_score
            FROM enrollments e
            JOIN batches b ON b.id = e.batch_id
            WHERE {where_sql}
            """,
            params,
        ).fetchone()

        grade_rows = self.conn.execute(
            f"""
            SELECT COALESCE(e.grade, 'غير محدد') AS g, COUNT(*) AS cnt
            FROM enrollments e
            JOIN batches b ON b.id = e.batch_id
            WHERE {where_sql}
            GROUP BY g
            ORDER BY cnt DESC
            """,
            params,
        ).fetchall()

        course_rows = self.conn.execute(
            f"""
            SELECT c.name AS course_name, COUNT(e.id) AS cnt, ROUND(AVG(e.score), 1) AS avg_score
            FROM enrollments e
            JOIN batches b ON b.id = e.batch_id
            JOIN courses c ON c.id = b.course_id
            WHERE {where_sql}
            GROUP BY c.id
            ORDER BY cnt DESC
            """,
            params,
        ).fetchall()

        att_rows = self.conn.execute(
            f"""
            SELECT a.status, COUNT(*) AS cnt
            FROM attendance a
            JOIN batches b ON b.id = a.batch_id
            WHERE {where_sql}
            GROUP BY a.status
            """,
            params,
        ).fetchall()

        detail_rows = self.conn.execute(
            f"""
            SELECT
                t.full_name,
                COALESCE(d.name, '') AS division,
                c.name AS course_name,
                b.batch_no,
                e.score,
                COALESCE(e.grade, '') AS grade,
                COALESCE(e.standing, '') AS standing,
                COALESCE(e.status, '') AS status,
                COALESCE(b.start_date, '') AS start_date,
                COALESCE(b.end_date, '') AS end_date
            FROM enrollments e
            JOIN trainees t ON t.id = e.trainee_id
            JOIN batches b ON b.id = e.batch_id
            JOIN courses c ON c.id = b.course_id
            LEFT JOIN divisions d ON d.id = t.division_id
            WHERE {where_sql}
            ORDER BY b.start_date DESC, e.score DESC
            """,
            params,
        ).fetchall()

        return {
            "title": title,
            "total": summary["total"] or 0,
            "completed": summary["completed"] or 0,
            "ongoing": summary["ongoing"] or 0,
            "dropped": summary["dropped"] or 0,
            "replaced": summary["replaced"] or 0,
            "avg_score": round(summary["avg_score"], 1) if summary["avg_score"] is not None else 0.0,
            "grades": {r["g"]: r["cnt"] for r in grade_rows},
            "courses": [dict(r) for r in course_rows],
            "attendance": {r["status"]: r["cnt"] for r in att_rows},
            "rows": [dict(r) for r in detail_rows],
        }

    def get_monthly_report(self, year_month: str) -> Dict:
        ym = clean_text(year_month)
        return self._build_period_report(
            "substr(b.start_date, 1, 7) = ?",
            (ym,),
            f"التقرير الشهري — {ym}",
        )

    def get_annual_report(self, year: str) -> Dict:
        y = clean_text(year)
        return self._build_period_report(
            "substr(b.start_date, 1, 4) = ?",
            (y,),
            f"التقرير السنوي — {y}",
        )

    def get_course_completion_report(self, batch_id: int) -> Dict:
        info = self.get_batch_info(batch_id)
        title = (
            f"تقرير انتهاء الدورة — {info['course_name']} (دفعة {info['batch_no']})"
            if info
            else "تقرير انتهاء الدورة"
        )
        rep = self._build_period_report("b.id = ?", (batch_id,), title)
        rep["batch_info"] = info
        top_rows = self.conn.execute(
            """
            SELECT t.full_name, e.score, e.grade, e.standing
            FROM enrollments e
            JOIN trainees t ON t.id = e.trainee_id
            WHERE e.batch_id = ? AND e.score IS NOT NULL
            ORDER BY e.score DESC, t.full_name ASC
            LIMIT 3
            """,
            (batch_id,),
        ).fetchall()
        rep["top3"] = [dict(r) for r in top_rows]
        return rep

    def export_report_to_excel(self, report: Dict, xlsx_path: str) -> int:
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "ملخص التقرير"
        ws.views.sheetView[0].rightToLeft = True

        title_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        ws.merge_cells("A1:B1")
        tcell = ws.cell(1, 1, report.get("title", "تقرير"))
        tcell.fill = title_fill
        tcell.font = Font(color="FFFFFF", bold=True, size=13)
        tcell.alignment = Alignment(horizontal="center")

        summary_items = [
            ("إجمالي المسجلين", report.get("total", 0)),
            ("أنهوا الدورة", report.get("completed", 0)),
            ("ضمن الدورة الجارية", report.get("ongoing", 0)),
            ("منزل", report.get("dropped", 0)),
            ("مستبدل", report.get("replaced", 0)),
            ("متوسط النسبة", f"{report.get('avg_score', 0.0)}%"),
        ]
        binfo = report.get("batch_info")
        if binfo:
            summary_items.extend([
                ("تاريخ البدء", binfo.get("start_date", "")),
                ("تاريخ النهاية", binfo.get("end_date", "")),
                ("مدة الدورة (يوم)", binfo.get("duration_days") or "-"),
            ])

        r_idx = 3
        for k, v in summary_items:
            ws.cell(r_idx, 1, k).font = Font(bold=True)
            ws.cell(r_idx, 2, v)
            r_idx += 1

        if report.get("grades"):
            r_idx += 1
            ws.cell(r_idx, 1, "توزيع التقديرات").font = Font(bold=True, color="1F4E78")
            r_idx += 1
            for g, cnt in report["grades"].items():
                ws.cell(r_idx, 1, g)
                ws.cell(r_idx, 2, cnt)
                r_idx += 1

        ws.column_dimensions["A"].width = 28
        ws.column_dimensions["B"].width = 22

        # ورقة التفاصيل
        ws2 = wb.create_sheet("كشف التفاصيل")
        ws2.views.sheetView[0].rightToLeft = True
        headers = ["الاسم", "الفرقة", "الدورة", "الدفعة", "النسبة", "التقدير", "المرتبة", "الحالة", "البدء", "النهاية"]
        for c_idx, h in enumerate(headers, start=1):
            cell = ws2.cell(1, c_idx, h)
            cell.fill = title_fill
            cell.font = Font(color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal="center")

        rows = report.get("rows", [])
        for r_i, rd in enumerate(rows, start=2):
            vals = [
                rd.get("full_name", ""),
                rd.get("division", ""),
                rd.get("course_name", ""),
                rd.get("batch_no", ""),
                rd.get("score", ""),
                rd.get("grade", ""),
                rd.get("standing", ""),
                rd.get("status", ""),
                rd.get("start_date", ""),
                rd.get("end_date", ""),
            ]
            for c_i, val in enumerate(vals, start=1):
                c = ws2.cell(r_i, c_i, val)
                c.alignment = Alignment(horizontal="center")

        wb.save(xlsx_path)
        return len(rows)

    # ---------- استيراد وتصدير Excel ----------
    def import_from_excel(self, xlsx_path: str, sheet_name: Optional[str] = None) -> Tuple[int, int]:
        """استيراد البيانات من ملف Excel بنفس أعمدة كشف الدورات التدريبية."""
        import openpyxl

        wb = openpyxl.load_workbook(xlsx_path, data_only=True)
        ws = wb[sheet_name] if sheet_name and sheet_name in wb.sheetnames else wb.active

        imported = 0
        skipped = 0
        for r in range(2, ws.max_row + 1):
            full_name = clean_text(ws.cell(r, 3).value)
            if not full_name:
                skipped += 1
                continue

            selected = 1 if ws.cell(r, 1).value else 0
            raw_ext_id = ws.cell(r, 2).value
            ext_id = int(raw_ext_id) if str(raw_ext_id).strip().isdigit() else None
            financial_no = clean_text(ws.cell(r, 4).value)
            division = clean_text(ws.cell(r, 5).value)
            unit = clean_text(ws.cell(r, 6).value)
            course_name = clean_text(ws.cell(r, 7).value)
            location = clean_text(ws.cell(r, 8).value) or "المركز التدريبي"
            raw_batch = ws.cell(r, 9).value
            batch_no = int(raw_batch) if str(raw_batch).strip().isdigit() else 1
            standing = clean_text(ws.cell(r, 11).value)
            raw_score = ws.cell(r, 12).value
            score = None
            if raw_score is not None and str(raw_score).strip() != "":
                try:
                    score = float(raw_score)
                except ValueError:
                    score = None
            start_date = parse_date(ws.cell(r, 13).value)
            end_date = parse_date(ws.cell(r, 14).value)
            status = normalize_status(ws.cell(r, 15).value)
            notes = clean_text(ws.cell(r, 16).value)
            updated_at = parse_date(ws.cell(r, 17).value)
            updated_by = clean_text(ws.cell(r, 18).value) or "المسؤول"

            self.save_enrollment_record(
                full_name=full_name,
                division=division,
                unit=unit,
                course_name=course_name,
                batch_no=batch_no,
                score=score,
                status=status,
                location=location,
                start_date=start_date,
                end_date=end_date,
                financial_no=financial_no,
                notes=notes,
                updated_by=updated_by,
                external_id=ext_id,
                standing=standing,
                updated_at=updated_at,
                selected=selected,
            )
            imported += 1
        return imported, skipped

    def export_to_excel(
        self,
        xlsx_path: str,
        search: str = "",
        division: str = "",
        course: str = "",
        status: str = "",
    ) -> int:
        """تصدير البيانات الحالية إلى ملف Excel بنفس الأعمدة المعتمدة."""
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill

        rows = self.fetch_records(search=search, division=division, course=course, status=status)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "كشف الدورات التدريبية"
        ws.views.sheetView[0].rightToLeft = True

        headers = [
            "محدد", "Id", "الأسم", "الرقم المالي", "أسم الفرقة", "أسم الوحدة",
            "أسم الدورة", "موقع الدورة", "رقم الدورة", "التقدير", "المرتبة",
            "النسبة", "تاريخ بدء الدورة", "تاريخ نهاية الدورة", "الحالة",
            "ملاحظة", "تاريخ التعديل", "أسم المستخدم",
        ]
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        center = Alignment(horizontal="center", vertical="center")

        for col_idx, h in enumerate(headers, start=1):
            cell = ws.cell(1, col_idx, h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = center

        for row_idx, r in enumerate(rows, start=2):
            values = [
                bool(r["selected"]),
                r["display_id"],
                r["full_name"],
                r["financial_no"],
                r["division"],
                r["unit"],
                r["course_name"],
                r["location"],
                r["batch_no"],
                r["grade"],
                r["standing"],
                r["score"],
                r["start_date"],
                r["end_date"],
                r["status"],
                r["notes"],
                r["updated_at"],
                r["updated_by"],
            ]
            for col_idx, val in enumerate(values, start=1):
                c = ws.cell(row_idx, col_idx, val)
                c.alignment = center

        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 40)

        wb.save(xlsx_path)
        return len(rows)