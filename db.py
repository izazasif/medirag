"""SQLite storage for users, login sessions and chat history (stdlib only)."""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "medirag.db")
AVATAR_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads", "avatars")
REPORT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads", "reports")
SESSION_TTL = 7 * 24 * 3600  # seconds a login stays valid
USER_TYPES = ("patient", "doctor", "admin")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name    TEXT NOT NULL,
    last_name     TEXT,
    email         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    phone         TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    image         TEXT,
    type          TEXT NOT NULL,
    created_at    REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title      TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role            TEXT NOT NULL,
    text            TEXT NOT NULL,
    meta            TEXT,
    created_at      REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS doctor_hours (
    doctor_id    INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    days         TEXT NOT NULL,      -- weekdays worked, Monday = 0: "0,1,2,3,4"
    start_time   TEXT NOT NULL,      -- "09:00"
    end_time     TEXT NOT NULL,      -- "17:00"
    slot_minutes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS appointments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    patient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    start_at   TEXT NOT NULL,        -- local time, "YYYY-MM-DD HH:MM"
    status     TEXT NOT NULL DEFAULT 'booked',  -- booked | cancelled
    created_at REAL NOT NULL
);
-- A doctor can't have two live bookings at the same time.
CREATE UNIQUE INDEX IF NOT EXISTS idx_appt_slot ON appointments(doctor_id, start_at) WHERE status = 'booked';
CREATE INDEX IF NOT EXISTS idx_appt_patient ON appointments(patient_id, start_at);
CREATE TABLE IF NOT EXISTS test_reports (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    uploaded_by   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    title         TEXT NOT NULL,
    notes         TEXT,
    file          TEXT NOT NULL,     -- stored name in uploads/reports
    original_name TEXT NOT NULL,
    created_at    REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reports_patient ON test_reports(patient_id, created_at);
-- Audit trail for the security dashboards: who did what, from where.
CREATE TABLE IF NOT EXISTS events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         REAL NOT NULL,
    level      TEXT NOT NULL,        -- info | warn | alert
    kind       TEXT NOT NULL,        -- login, login_failed, booking, record_access, ...
    user_id    INTEGER,              -- who did it
    subject_id INTEGER,              -- who it was about (the doctor of a booking, the patient of a record)
    detail     TEXT NOT NULL,
    ip         TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
-- What a patient told the symptom intake last time, so they don't type it again (and doctors can see it).
CREATE TABLE IF NOT EXISTS health_profiles (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    age         INTEGER,
    allergies   TEXT,
    medications TEXT,
    conditions  TEXT,
    updated_at  REAL NOT NULL
);
-- A patient asking for a human: a phone callback or a chat with staff, inside one of their conversations.
CREATE TABLE IF NOT EXISTS handoffs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    kind            TEXT NOT NULL,                 -- callback | chat
    reason          TEXT NOT NULL,
    phone           TEXT,
    preferred_time  TEXT,
    status          TEXT NOT NULL DEFAULT 'open',  -- open | active | closed
    staff_id        INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at      REAL NOT NULL,
    updated_at      REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_handoff_status ON handoffs(status, updated_at);
-- One-time codes for "forgot password". Only a hash of the code is kept.
CREATE TABLE IF NOT EXISTS password_resets (
    user_id    INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    code_hash  TEXT NOT NULL,
    expires_at REAL NOT NULL,
    attempts   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_conv_user ON conversations(user_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id, id);
"""


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init() -> None:
    os.makedirs(AVATAR_DIR, exist_ok=True)
    os.makedirs(REPORT_DIR, exist_ok=True)
    with connect() as c:
        c.executescript(SCHEMA)
        cols = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
        if "specialty" not in cols:  # added after the first release
            c.execute("ALTER TABLE users ADD COLUMN specialty TEXT")


# ---------- passwords ----------

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return f"{salt}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$", 1)
    test = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return hmac.compare_digest(test.hex(), digest)


# ---------- users ----------

def public_user(row) -> dict:
    return {
        "id": row["id"],
        "first_name": row["first_name"],
        "last_name": row["last_name"],
        "email": row["email"],
        "phone": row["phone"],
        "type": row["type"],
        "specialty": row["specialty"] if "specialty" in row.keys() else None,
        "image": f"/avatars/{row['image']}" if row["image"] else None,
    }


def create_user(first_name, last_name, email, phone, password, user_type, image=None, specialty=None) -> dict:
    with connect() as c:
        try:
            cur = c.execute(
                "INSERT INTO users (first_name, last_name, email, phone, password_hash, image, type, created_at, specialty)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (first_name, last_name, email, phone, hash_password(password), image, user_type, time.time(), specialty),
            )
        except sqlite3.IntegrityError:
            raise ValueError("An account with this email already exists")
        return public_user(c.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone())


def count_users(user_type: str) -> int:
    with connect() as c:
        return c.execute("SELECT COUNT(*) FROM users WHERE type = ?", (user_type,)).fetchone()[0]


def get_user(user_id: int) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return {**public_user(row), "name": full_name(row), "created_at": row["created_at"]} if row else None


def authenticate(email: str, password: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if row and check_password(password, row["password_hash"]):
        return public_user(row)
    return None


def find_user_by_email(email: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    return public_user(row) if row else None


def set_password(user_id: int, password: str) -> None:
    """Change a password and end every session of that user, so an old login can't stay in."""
    with connect() as c:
        c.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), user_id))
        c.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        c.execute("DELETE FROM password_resets WHERE user_id = ?", (user_id,))


# ---------- password reset codes ----------

RESET_TTL = 15 * 60       # a reset code is valid for 15 minutes
RESET_MAX_ATTEMPTS = 5    # wrong guesses before the code is thrown away


def _code_hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def create_reset_code(user_id: int) -> str:
    """A new 8-digit code for this user; it replaces any earlier one."""
    code = f"{secrets.randbelow(10**8):08d}"
    with connect() as c:
        c.execute(
            "INSERT OR REPLACE INTO password_resets (user_id, code_hash, expires_at, attempts) VALUES (?, ?, ?, 0)",
            (user_id, _code_hash(code), time.time() + RESET_TTL),
        )
    return code


def check_reset_code(user_id: int, code: str) -> bool:
    """True if the code is right. Every wrong guess counts; too many, or an expired code, deletes it."""
    with connect() as c:
        row = c.execute("SELECT * FROM password_resets WHERE user_id = ?", (user_id,)).fetchone()
        if not row:
            return False
        if row["expires_at"] < time.time() or row["attempts"] >= RESET_MAX_ATTEMPTS:
            c.execute("DELETE FROM password_resets WHERE user_id = ?", (user_id,))
            return False
        if hmac.compare_digest(row["code_hash"], _code_hash(code.strip())):
            return True
        c.execute("UPDATE password_resets SET attempts = attempts + 1 WHERE user_id = ?", (user_id,))
        return False


# ---------- sessions ----------

def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    with connect() as c:
        c.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))
        c.execute("INSERT INTO sessions VALUES (?, ?, ?)", (token, user_id, time.time() + SESSION_TTL))
    return token


def user_for_token(token: str) -> dict | None:
    with connect() as c:
        row = c.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ? AND s.expires_at > ?",
            (token, time.time()),
        ).fetchone()
    return public_user(row) if row else None


def delete_session(token: str) -> None:
    with connect() as c:
        c.execute("DELETE FROM sessions WHERE token = ?", (token,))


# ---------- chat history ----------

def list_conversations(user_id: int) -> list[dict]:
    with connect() as c:
        rows = c.execute(
            "SELECT id, title, updated_at FROM conversations WHERE user_id = ? ORDER BY updated_at DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_conversation(user_id: int, conv_id: int) -> dict | None:
    with connect() as c:
        conv = c.execute(
            "SELECT id, title, updated_at FROM conversations WHERE id = ? AND user_id = ?", (conv_id, user_id)
        ).fetchone()
        if not conv:
            return None
        msgs = c.execute(
            "SELECT role, text, meta, created_at FROM messages WHERE conversation_id = ? ORDER BY id", (conv_id,)
        ).fetchall()
    return {
        **dict(conv),
        "messages": [
            {"role": m["role"], "text": m["text"], "created_at": m["created_at"], **json.loads(m["meta"] or "{}")}
            for m in msgs
        ],
    }


def create_conversation(user_id: int, title: str) -> int:
    now = time.time()
    title = " ".join(title.split())
    title = title[:60] + ("…" if len(title) > 60 else "")
    with connect() as c:
        return c.execute(
            "INSERT INTO conversations (user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (user_id, title, now, now),
        ).lastrowid


def owns_conversation(user_id: int, conv_id: int) -> bool:
    with connect() as c:
        return c.execute(
            "SELECT 1 FROM conversations WHERE id = ? AND user_id = ?", (conv_id, user_id)
        ).fetchone() is not None


def add_message(conv_id: int, role: str, text: str, meta: dict | None = None) -> None:
    now = time.time()
    with connect() as c:
        c.execute(
            "INSERT INTO messages (conversation_id, role, text, meta, created_at) VALUES (?, ?, ?, ?, ?)",
            (conv_id, role, text, json.dumps(meta) if meta else None, now),
        )
        c.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))


def delete_conversation(user_id: int, conv_id: int) -> bool:
    with connect() as c:
        return c.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?", (conv_id, user_id)
        ).rowcount > 0


# ---------- doctors and appointments ----------

DEFAULT_HOURS = {"days": [0, 1, 2, 3, 4], "start_time": "09:00", "end_time": "17:00", "slot_minutes": 30}
SLOT_FORMAT = "%Y-%m-%d %H:%M"


def full_name(row) -> str:
    return " ".join(p for p in (row["first_name"], row["last_name"]) if p)


def set_specialty(doctor_id: int, specialty: str) -> None:
    with connect() as c:
        c.execute("UPDATE users SET specialty = ? WHERE id = ? AND type = 'doctor'", (specialty, doctor_id))


def get_hours(doctor_id: int) -> dict:
    with connect() as c:
        row = c.execute("SELECT * FROM doctor_hours WHERE doctor_id = ?", (doctor_id,)).fetchone()
    if not row:
        return dict(DEFAULT_HOURS)
    return {
        "days": [int(d) for d in row["days"].split(",") if d],
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "slot_minutes": row["slot_minutes"],
    }


def set_hours(doctor_id: int, days: list[int], start_time: str, end_time: str, slot_minutes: int) -> dict:
    with connect() as c:
        c.execute(
            "INSERT OR REPLACE INTO doctor_hours VALUES (?, ?, ?, ?, ?)",
            (doctor_id, ",".join(str(d) for d in sorted(set(days))), start_time, end_time, slot_minutes),
        )
    return get_hours(doctor_id)


def list_doctors() -> list[dict]:
    with connect() as c:
        rows = c.execute("SELECT * FROM users WHERE type = 'doctor' ORDER BY first_name, last_name").fetchall()
    return [{**public_user(r), "name": full_name(r), "hours": get_hours(r["id"])} for r in rows]


def get_doctor(doctor_id: int) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM users WHERE id = ? AND type = 'doctor'", (doctor_id,)).fetchone()
    return {**public_user(row), "name": full_name(row)} if row else None


def available_slots(doctor_id: int, days_ahead: int = 14) -> list[dict]:
    """Free slots from now on, grouped by day: [{date, slots: ["09:00", ...]}]."""
    hours = get_hours(doctor_id)
    now = datetime.now()
    with connect() as c:
        taken = {
            r["start_at"]
            for r in c.execute(
                "SELECT start_at FROM appointments WHERE doctor_id = ? AND status = 'booked' AND start_at >= ?",
                (doctor_id, now.strftime(SLOT_FORMAT)),
            )
        }
    step = timedelta(minutes=hours["slot_minutes"])
    out = []
    for i in range(days_ahead):
        day = date.today() + timedelta(days=i)
        if day.weekday() not in hours["days"]:
            continue
        t = datetime.combine(day, datetime.strptime(hours["start_time"], "%H:%M").time())
        end = datetime.combine(day, datetime.strptime(hours["end_time"], "%H:%M").time())
        slots = []
        while t + step <= end:
            if t > now and t.strftime(SLOT_FORMAT) not in taken:
                slots.append(t.strftime("%H:%M"))
            t += step
        if slots:
            out.append({"date": day.isoformat(), "slots": slots})
    return out


def book_appointment(doctor_id: int, patient_id: int, start_at: str) -> dict:
    day, hhmm = start_at.split(" ")
    if not any(d["date"] == day and hhmm in d["slots"] for d in available_slots(doctor_id, days_ahead=60)):
        raise ValueError("That time is no longer available. Please pick another slot.")
    with connect() as c:
        try:
            cur = c.execute(
                "INSERT INTO appointments (doctor_id, patient_id, start_at, created_at) VALUES (?, ?, ?, ?)",
                (doctor_id, patient_id, start_at, time.time()),
            )
        except sqlite3.IntegrityError:  # someone else booked it a moment ago
            raise ValueError("That time was just booked by someone else. Please pick another slot.")
    return get_appointment(cur.lastrowid)


APPT_SELECT = """
SELECT a.id, a.start_at, a.status, a.doctor_id, a.patient_id,
       d.first_name AS d_first, d.last_name AS d_last, d.image AS d_image,
       p.first_name AS p_first, p.last_name AS p_last, p.email AS p_email, p.phone AS p_phone
FROM appointments a JOIN users d ON d.id = a.doctor_id JOIN users p ON p.id = a.patient_id
"""


def _appt(r) -> dict:
    return {
        "id": r["id"],
        "start_at": r["start_at"],
        "status": r["status"],
        "doctor": {
            "id": r["doctor_id"],
            "name": " ".join(x for x in (r["d_first"], r["d_last"]) if x),
            "image": f"/avatars/{r['d_image']}" if r["d_image"] else None,
        },
        "patient": {
            "id": r["patient_id"],
            "name": " ".join(x for x in (r["p_first"], r["p_last"]) if x),
            "email": r["p_email"],
            "phone": r["p_phone"],
        },
    }


def get_appointment(appt_id: int) -> dict | None:
    with connect() as c:
        r = c.execute(APPT_SELECT + " WHERE a.id = ?", (appt_id,)).fetchone()
    return _appt(r) if r else None


def list_appointments(user: dict) -> list[dict]:
    """Patients see their own bookings, doctors the ones made with them, admins all of them."""
    where, args = {"patient": ("a.patient_id = ?", (user["id"],)), "doctor": ("a.doctor_id = ?", (user["id"],))}.get(
        user["type"], ("1 = 1", ())
    )
    with connect() as c:
        rows = c.execute(APPT_SELECT + f" WHERE {where} ORDER BY a.start_at", args).fetchall()
    return [_appt(r) for r in rows]


def cancel_appointment(user: dict, appt_id: int) -> dict | None:
    appt = get_appointment(appt_id)
    if not appt or (user["type"] != "admin" and user["id"] not in (appt["doctor"]["id"], appt["patient"]["id"])):
        return None
    with connect() as c:
        c.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (appt_id,))
    return get_appointment(appt_id)


# ---------- test reports ----------

def _report(r) -> dict:
    return {
        "id": r["id"],
        "patient_id": r["patient_id"],
        "title": r["title"],
        "notes": r["notes"],
        "original_name": r["original_name"],
        "created_at": r["created_at"],
        "uploaded_by": {"id": r["uploaded_by"], "name": " ".join(x for x in (r["u_first"], r["u_last"]) if x) or None,
                        "type": r["u_type"]},
    }


REPORT_SELECT = """
SELECT r.*, u.first_name AS u_first, u.last_name AS u_last, u.type AS u_type
FROM test_reports r LEFT JOIN users u ON u.id = r.uploaded_by
"""


def add_report(patient_id: int, uploaded_by: int, title: str, notes: str | None, file: str, original_name: str) -> dict:
    with connect() as c:
        cur = c.execute(
            "INSERT INTO test_reports (patient_id, uploaded_by, title, notes, file, original_name, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (patient_id, uploaded_by, title, notes, file, original_name, time.time()),
        )
        return _report(c.execute(REPORT_SELECT + " WHERE r.id = ?", (cur.lastrowid,)).fetchone())


def list_reports(patient_id: int) -> list[dict]:
    with connect() as c:
        rows = c.execute(REPORT_SELECT + " WHERE r.patient_id = ? ORDER BY r.created_at DESC", (patient_id,)).fetchall()
    return [_report(r) for r in rows]


def get_report_row(report_id: int):
    with connect() as c:
        return c.execute("SELECT * FROM test_reports WHERE id = ?", (report_id,)).fetchone()


def delete_report(report_id: int) -> None:
    with connect() as c:
        c.execute("DELETE FROM test_reports WHERE id = ?", (report_id,))


# ---------- audit events ----------

def log_event(kind: str, detail: str, user_id=None, subject_id=None, ip=None, level: str = "info") -> None:
    with connect() as c:
        c.execute(
            "INSERT INTO events (ts, level, kind, user_id, subject_id, detail, ip) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (time.time(), level, kind, user_id, subject_id, detail, ip),
        )


def count_events(kind: str, detail: str, seconds: int) -> int:
    with connect() as c:
        return c.execute(
            "SELECT COUNT(*) FROM events WHERE kind = ? AND detail = ? AND ts >= ?", (kind, detail, time.time() - seconds)
        ).fetchone()[0]


def list_events(limit: int = 100, involving: int | None = None, since: float = 0) -> list[dict]:
    where, args = "e.ts >= ?", [since]
    if involving is not None:
        where += " AND (e.user_id = ? OR e.subject_id = ?)"
        args += [involving, involving]
    with connect() as c:
        rows = c.execute(
            "SELECT e.*, u.first_name, u.last_name, u.type FROM events e LEFT JOIN users u ON u.id = e.user_id"
            f" WHERE {where} ORDER BY e.id DESC LIMIT ?",
            (*args, limit),
        ).fetchall()
    return [
        {
            "id": r["id"], "ts": r["ts"], "level": r["level"], "kind": r["kind"], "detail": r["detail"], "ip": r["ip"],
            "user": {"id": r["user_id"], "name": " ".join(x for x in (r["first_name"], r["last_name"]) if x) or None,
                     "type": r["type"]} if r["user_id"] else None,
        }
        for r in rows
    ]


# ---------- admin views ----------

def list_users(user_type: str) -> list[dict]:
    """Users of one type with a few activity numbers for the admin tables."""
    with connect() as c:
        rows = c.execute(
            """SELECT u.*,
                 (SELECT COUNT(*) FROM appointments a WHERE a.patient_id = u.id OR a.doctor_id = u.id) AS appts,
                 (SELECT COUNT(*) FROM appointments a WHERE (a.patient_id = u.id OR a.doctor_id = u.id)
                     AND a.status = 'booked' AND a.start_at >= ?) AS upcoming,
                 (SELECT COUNT(*) FROM conversations v WHERE v.user_id = u.id) AS chats,
                 (SELECT COUNT(*) FROM test_reports r WHERE r.patient_id = u.id) AS reports,
                 (SELECT MAX(ts) FROM events e WHERE e.user_id = u.id) AS last_seen
               FROM users u WHERE u.type = ? ORDER BY u.id""",
            (datetime.now().strftime(SLOT_FORMAT), user_type),
        ).fetchall()
    out = []
    for r in rows:
        u = {**public_user(r), "name": full_name(r), "created_at": r["created_at"], "appointments": r["appts"],
             "upcoming": r["upcoming"], "conversations": r["chats"], "reports": r["reports"], "last_seen": r["last_seen"]}
        if user_type == "doctor":
            u["hours"] = get_hours(r["id"])
        out.append(u)
    return out


def overview() -> dict:
    now = datetime.now()
    now_key = now.strftime(SLOT_FORMAT)
    today = now.date()
    first, last = today - timedelta(days=13), today + timedelta(days=14)
    with connect() as c:
        users = dict(c.execute("SELECT type, COUNT(*) FROM users GROUP BY type").fetchall())
        appts = c.execute(
            """SELECT
                 SUM(status = 'booked' AND start_at >= ?) AS upcoming,
                 SUM(status = 'booked' AND start_at < ?)  AS completed,
                 SUM(status = 'cancelled')                AS cancelled,
                 SUM(status = 'booked' AND substr(start_at, 1, 10) = ?) AS today
               FROM appointments""",
            (now_key, now_key, today.isoformat()),
        ).fetchone()
        per_day = c.execute(
            """SELECT substr(start_at, 1, 10) AS day, SUM(status = 'booked'), SUM(status = 'cancelled')
               FROM appointments WHERE substr(start_at, 1, 10) BETWEEN ? AND ? GROUP BY day""",
            (first.isoformat(), last.isoformat()),
        ).fetchall()
        levels = dict(c.execute(
            "SELECT level, COUNT(*) FROM events WHERE ts >= ? GROUP BY level", (time.time() - 86400,)
        ).fetchall())
        chats = c.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
        messages = c.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        reports = c.execute("SELECT COUNT(*) FROM test_reports").fetchone()[0]
        active = c.execute("SELECT COUNT(DISTINCT user_id) FROM sessions WHERE expires_at > ?", (time.time(),)).fetchone()[0]
    by_day = {d: (b or 0, x or 0) for d, b, x in per_day}
    return {
        "users": {t: users.get(t, 0) for t in USER_TYPES},
        "appointments": {k: appts[k] or 0 for k in ("upcoming", "completed", "cancelled", "today")},
        "per_day": [
            {"date": (first + timedelta(days=i)).isoformat(),
             "booked": by_day.get((first + timedelta(days=i)).isoformat(), (0, 0))[0],
             "cancelled": by_day.get((first + timedelta(days=i)).isoformat(), (0, 0))[1]}
            for i in range((last - first).days + 1)
        ],
        "events_24h": {lvl: levels.get(lvl, 0) for lvl in ("info", "warn", "alert")},
        "conversations": chats,
        "messages": messages,
        "reports": reports,
        "active_sessions": active,
    }


# ---------- health profile (from the symptom intake) ----------

HEALTH_FIELDS = ("age", "allergies", "medications", "conditions")


def get_health(user_id: int) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM health_profiles WHERE user_id = ?", (user_id,)).fetchone()
    return {k: row[k] for k in (*HEALTH_FIELDS, "updated_at")} if row else None


def set_health(user_id: int, age, allergies, medications, conditions) -> None:
    with connect() as c:
        c.execute(
            "INSERT OR REPLACE INTO health_profiles (user_id, age, allergies, medications, conditions, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, age, allergies, medications, conditions, time.time()),
        )


# ---------- handoffs: callback requests and chats with staff ----------

HANDOFF_KINDS = ("callback", "chat")


def _handoff(c, r) -> dict:
    patient = c.execute("SELECT * FROM users WHERE id = ?", (r["patient_id"],)).fetchone()
    staff = c.execute("SELECT * FROM users WHERE id = ?", (r["staff_id"],)).fetchone() if r["staff_id"] else None
    last = None
    if r["conversation_id"]:
        last = c.execute(
            "SELECT role, text, created_at FROM messages WHERE conversation_id = ? AND created_at >= ? ORDER BY id DESC LIMIT 1",
            (r["conversation_id"], r["created_at"]),
        ).fetchone()
    return {
        **{k: r[k] for k in ("id", "conversation_id", "kind", "reason", "phone", "preferred_time", "status", "created_at", "updated_at")},
        "patient": {"id": patient["id"], "name": full_name(patient), "phone": patient["phone"], "email": patient["email"],
                    "image": f"/avatars/{patient['image']}" if patient["image"] else None},
        "staff": {"id": staff["id"], "name": full_name(staff), "type": staff["type"]} if staff else None,
        "last": dict(last) if last else None,
    }


def create_handoff(patient_id: int, conversation_id: int, kind: str, reason: str, phone: str | None,
                   preferred_time: str | None) -> dict:
    now = time.time()
    with connect() as c:
        hid = c.execute(
            "INSERT INTO handoffs (patient_id, conversation_id, kind, reason, phone, preferred_time, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (patient_id, conversation_id, kind, reason, phone, preferred_time, now, now),
        ).lastrowid
        return _handoff(c, c.execute("SELECT * FROM handoffs WHERE id = ?", (hid,)).fetchone())


def get_handoff(handoff_id: int) -> dict | None:
    with connect() as c:
        r = c.execute("SELECT * FROM handoffs WHERE id = ?", (handoff_id,)).fetchone()
        return _handoff(c, r) if r else None


def list_handoffs(user: dict, limit: int = 200) -> list[dict]:
    """Staff see every request, newest activity first; a patient sees their own."""
    with connect() as c:
        if user["type"] == "patient":
            rows = c.execute("SELECT * FROM handoffs WHERE patient_id = ? ORDER BY updated_at DESC LIMIT ?",
                             (user["id"], limit)).fetchall()
        else:
            rows = c.execute("SELECT * FROM handoffs ORDER BY status = 'closed', updated_at DESC LIMIT ?",
                             (limit,)).fetchall()
        return [_handoff(c, r) for r in rows]


def count_open_handoffs(patient_id: int | None = None) -> int:
    with connect() as c:
        if patient_id is None:
            return c.execute("SELECT COUNT(*) FROM handoffs WHERE status != 'closed'").fetchone()[0]
        return c.execute("SELECT COUNT(*) FROM handoffs WHERE status != 'closed' AND patient_id = ?",
                         (patient_id,)).fetchone()[0]


def update_handoff(handoff_id: int, status: str | None = None, staff_id: int | None = None) -> None:
    with connect() as c:
        if status:
            c.execute("UPDATE handoffs SET status = ? WHERE id = ?", (status, handoff_id))
        if staff_id:
            c.execute("UPDATE handoffs SET staff_id = ? WHERE id = ?", (staff_id, handoff_id))
        c.execute("UPDATE handoffs SET updated_at = ? WHERE id = ?", (time.time(), handoff_id))
