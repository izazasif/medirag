import html
import os
import shutil
import tempfile
import logging
import re
import secrets
from datetime import datetime
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
import db
import rag
import symptoms

app = FastAPI(title="Simple RAG API")
log = logging.getLogger("uvicorn.error")
ALLOWED = {".pdf", ".txt", ".md"}
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
MAX_IMAGE_BYTES = 2 * 1024 * 1024
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9 ()-]{7,20}$")
REPORT_TYPES = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".txt"}
MAX_REPORT_BYTES = 10 * 1024 * 1024
MAX_FAILED_LOGINS = 5  # per email in LOCKOUT_SECONDS, then logins for it are refused
LOCKOUT_SECONDS = 15 * 60

db.init()
bearer = HTTPBearer(auto_error=False)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    user = db.user_for_token(creds.credentials) if creds else None
    if not user:
        raise HTTPException(401, "Please log in")
    return user


def require(*roles: str):
    """Dependency: the logged-in user, who must have one of these types."""
    def check(user: dict = Depends(current_user)) -> dict:
        if user["type"] not in roles:
            raise HTTPException(403, "You don't have access to this")
        return user
    return check


admin_only = require("admin")
staff_only = require("doctor", "admin")


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def audit(request: Request, kind: str, detail: str, user: dict | None = None, subject_id=None, level="info"):
    db.log_event(kind, detail, user["id"] if user else None, subject_id, client_ip(request), level)


class Question(BaseModel):
    question: str
    k: int = 4
    conversation_id: int | None = None


class Booking(BaseModel):
    doctor_id: int
    start_at: str  # "YYYY-MM-DD HH:MM", one of the slots from /doctors/{id}/slots
    conversation_id: int | None = None


class Hours(BaseModel):
    days: list[int]
    start_time: str
    end_time: str
    slot_minutes: int = 30


class Assessment(BaseModel):
    symptoms: str                 # the main complaint
    duration: str = "1-3 days"
    severity: str = "moderate"    # ignored when score is given
    score: int | None = None      # 1-10
    other: str = ""               # other symptoms
    age: int | None = None
    allergies: str = ""
    medications: str = ""
    conditions: str = ""
    conversation_id: int | None = None


class IntakeCheck(BaseModel):
    text: str
    conversation_id: int | None = None


class HandoffRequest(BaseModel):
    kind: str                     # callback | chat
    reason: str
    phone: str | None = None
    preferred_time: str | None = None
    conversation_id: int | None = None


class HandoffMessage(BaseModel):
    text: str


class Profile(BaseModel):
    specialty: str


class Login(BaseModel):
    email: str
    password: str


class ForgotPassword(BaseModel):
    email: str


class ResetPassword(BaseModel):
    email: str
    code: str
    password: str


class NewPassword(BaseModel):
    password: str


# ---------- auth ----------

@app.post("/auth/register")
def register(
    request: Request,
    first_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    password: str = Form(...),
    type: str = Form(...),
    last_name: str = Form(""),
    specialty: str = Form(""),
    image: UploadFile | None = File(None),
):
    first_name, last_name, email, phone = first_name.strip(), last_name.strip(), email.strip().lower(), phone.strip()
    if not first_name:
        raise HTTPException(400, "Name is required")
    if not EMAIL_RE.match(email):
        raise HTTPException(400, "Enter a valid email address")
    if not PHONE_RE.match(phone):
        raise HTTPException(400, "Enter a valid phone number")
    if len(password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    if type not in db.USER_TYPES:
        raise HTTPException(400, f"Type must be one of: {', '.join(db.USER_TYPES)}")
    if type == "admin" and db.count_users("admin") > 0:
        # Only the very first admin can sign up; otherwise anyone could give themselves full access.
        raise HTTPException(403, "Admin accounts can't be self-registered. Ask an existing admin.")
    if type == "doctor":
        specialty = specialty or "General medicine"
        if specialty not in symptoms.SPECIALTIES:
            raise HTTPException(400, "Pick a specialty from the list")
    else:
        specialty = ""

    image_name = None
    if image and image.filename:
        ext = os.path.splitext(image.filename)[1].lower()
        if ext not in IMAGE_TYPES:
            raise HTTPException(400, f"Image must be one of: {', '.join(sorted(IMAGE_TYPES))}")
        data = image.file.read(MAX_IMAGE_BYTES + 1)
        if len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(400, "Image must be 2 MB or smaller")
        image_name = secrets.token_hex(12) + ext
        with open(os.path.join(db.AVATAR_DIR, image_name), "wb") as f:
            f.write(data)

    try:
        user = db.create_user(first_name, last_name or None, email, phone, password, type, image_name, specialty or None)
    except ValueError as e:
        if image_name:
            os.remove(os.path.join(db.AVATAR_DIR, image_name))
        raise HTTPException(409, str(e))
    audit(request, "register", f"New {type} account {email}", user, level="warn" if type == "admin" else "info")
    return {"token": db.create_session(user["id"]), "user": user}


@app.post("/auth/login")
def login(body: Login, request: Request):
    email = body.email.strip().lower()
    failed = f"Failed login for {email}"
    if db.count_events("login_failed", failed, LOCKOUT_SECONDS) >= MAX_FAILED_LOGINS:
        audit(request, "login_blocked", f"Blocked login for {email}: too many failed attempts", level="alert")
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")
    user = db.authenticate(email, body.password)
    if not user:
        audit(request, "login_failed", failed, level="warn")
        raise HTTPException(401, "Wrong email or password")
    audit(request, "login", f"{user['type'].title()} {email} logged in", user)
    return {"token": db.create_session(user["id"]), "user": user}


@app.post("/auth/logout")
def logout(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if creds:
        user = db.user_for_token(creds.credentials)
        db.delete_session(creds.credentials)
        if user:
            audit(request, "logout", f"{user['email']} logged out", user)
    return {"ok": True}


MAX_RESET_REQUESTS = 3  # per email in LOCKOUT_SECONDS
FORGOT_REPLY = (
    "If this is an admin account, a reset code is now in the server console (the terminal running the backend). "
    "Doctors and patients: your administrator can reset your password from the dashboard."
)


def show_reset_code(email: str, code: str) -> None:
    # No email server: the code goes to whoever can see the backend's terminal, i.e. whoever runs the system.
    line = "=" * 64
    log.warning("\n%s\n  PASSWORD RESET CODE for %s: %s\n  Valid for %d minutes. Enter it on the login page.\n%s",
                line, email, code, db.RESET_TTL // 60, line)


@app.post("/auth/forgot-password")
def forgot_password(body: ForgotPassword, request: Request):
    """Same reply whatever the email, so the form can't be used to find out who has an account."""
    email = body.email.strip().lower()
    detail = f"Password reset requested for {email}"
    if db.count_events("reset_requested", detail, LOCKOUT_SECONDS) >= MAX_RESET_REQUESTS:
        raise HTTPException(429, "Too many reset requests. Try again in 15 minutes.")
    user = db.find_user_by_email(email)
    if user:
        audit(request, "reset_requested", detail, user, level="warn" if user["type"] == "admin" else "info")
        if user["type"] == "admin":
            show_reset_code(email, db.create_reset_code(user["id"]))
    return {"ok": True, "message": FORGOT_REPLY}


@app.post("/auth/reset-password")
def reset_password(body: ResetPassword, request: Request):
    email = body.email.strip().lower()
    if len(body.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    user = db.find_user_by_email(email)
    if not user or user["type"] != "admin" or not db.check_reset_code(user["id"], body.code):
        audit(request, "reset_failed", f"Wrong or expired reset code for {email}", user, level="warn")
        raise HTTPException(400, "That code is wrong or has expired. Request a new one.")
    db.set_password(user["id"], body.password)
    audit(request, "password_reset", f"Admin {email} reset their password with a recovery code", user, level="alert")
    return {"token": db.create_session(user["id"]), "user": user}


@app.get("/auth/can-register-admin")
def can_register_admin():
    """The register form only offers the admin type while no admin exists."""
    return {"allowed": db.count_users("admin") == 0}


@app.get("/auth/me")
def me(user: dict = Depends(current_user)):
    return {"user": user}


@app.get("/avatars/{name}")
def avatar(name: str):
    path = os.path.join(db.AVATAR_DIR, os.path.basename(name))
    if not os.path.isfile(path):
        raise HTTPException(404, "Not found")
    return FileResponse(path)


# ---------- dashboards: patients, test reports, admin views ----------

@app.get("/patients/{patient_id}")
def patient_record(patient_id: int, request: Request, user: dict = Depends(staff_only)):
    """A patient's profile, appointments and test reports, looked up by patient ID."""
    patient = db.get_user(patient_id)
    if not patient or patient["type"] != "patient":
        audit(request, "record_lookup_miss", f"Lookup of unknown patient ID {patient_id}", user, level="warn")
        raise HTTPException(404, f"No patient with ID {patient_id}")
    audit(request, "record_access", f"{user['first_name']} opened the record of patient #{patient_id}", user, patient_id)
    appts = [a for a in db.list_appointments({"id": patient_id, "type": "patient"})]
    return {"patient": patient, "appointments": appts, "reports": db.list_reports(patient_id),
            "health": db.get_health(patient_id)}


@app.post("/patients/{patient_id}/reports")
def upload_report(
    patient_id: int,
    request: Request,
    title: str = Form(...),
    notes: str = Form(""),
    file: UploadFile = File(...),
    user: dict = Depends(staff_only),
):
    patient = db.get_user(patient_id)
    if not patient or patient["type"] != "patient":
        raise HTTPException(404, f"No patient with ID {patient_id}")
    if not title.strip():
        raise HTTPException(400, "Give the report a title")
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in REPORT_TYPES:
        raise HTTPException(400, f"Report must be one of: {', '.join(sorted(REPORT_TYPES))}")
    data = file.file.read(MAX_REPORT_BYTES + 1)
    if len(data) > MAX_REPORT_BYTES:
        raise HTTPException(400, "Report must be 10 MB or smaller")
    stored = secrets.token_hex(16) + ext
    with open(os.path.join(db.REPORT_DIR, stored), "wb") as f:
        f.write(data)
    report = db.add_report(patient_id, user["id"], title.strip(), notes.strip() or None, stored, file.filename)
    audit(request, "report_upload", f"Test report '{title.strip()}' added to patient #{patient_id}", user, patient_id)
    return {"report": report}


@app.get("/reports/{report_id}/file")
def report_file(report_id: int, request: Request, user: dict = Depends(current_user)):
    row = db.get_report_row(report_id)
    if not row or (user["type"] == "patient" and row["patient_id"] != user["id"]):
        raise HTTPException(404, "Report not found")
    audit(request, "report_view", f"{user['first_name']} opened test report #{report_id}", user, row["patient_id"])
    return FileResponse(os.path.join(db.REPORT_DIR, row["file"]), filename=row["original_name"])


@app.delete("/reports/{report_id}")
def remove_report(report_id: int, request: Request, user: dict = Depends(staff_only)):
    row = db.get_report_row(report_id)
    if not row:
        raise HTTPException(404, "Report not found")
    if user["type"] != "admin" and row["uploaded_by"] != user["id"]:
        raise HTTPException(403, "Only the doctor who uploaded a report, or an admin, can delete it")
    db.delete_report(report_id)
    path = os.path.join(db.REPORT_DIR, row["file"])
    if os.path.isfile(path):
        os.remove(path)
    audit(request, "report_delete", f"Test report #{report_id} of patient #{row['patient_id']} deleted", user,
          row["patient_id"], level="warn")
    return {"deleted": report_id}


@app.get("/events")
def events(limit: int = 100, user: dict = Depends(staff_only)):
    """Audit log: admins see everything, doctors only events that involve them."""
    involving = None if user["type"] == "admin" else user["id"]
    return {"events": db.list_events(max(1, min(limit, 500)), involving)}


@app.get("/admin/overview")
def admin_overview(user: dict = Depends(admin_only)):
    sources = rag.list_sources()
    return {**db.overview(), "documents": len(sources), "chunks": rag.collection.count()}


@app.get("/admin/users")
def admin_users(type: str, user: dict = Depends(admin_only)):
    if type not in db.USER_TYPES:
        raise HTTPException(400, f"Type must be one of: {', '.join(db.USER_TYPES)}")
    return {"users": db.list_users(type)}


@app.post("/admin/users/{user_id}/password")
def admin_set_password(user_id: int, body: NewPassword, request: Request, user: dict = Depends(admin_only)):
    target = db.get_user(user_id)
    if not target:
        raise HTTPException(404, "User not found")
    if len(body.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    db.set_password(user_id, body.password)
    audit(request, "password_reset", f"Admin {user['email']} set a new password for {target['email']}", user,
          subject_id=user_id, level="warn")
    return {"ok": True}


# ---------- chat history ----------

@app.get("/conversations")
def conversations(user: dict = Depends(current_user)):
    return {"conversations": db.list_conversations(user["id"])}


@app.get("/conversations/{conv_id}")
def conversation(conv_id: int, user: dict = Depends(current_user)):
    conv = db.get_conversation(user["id"], conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    return conv


@app.delete("/conversations/{conv_id}")
def delete_conversation(conv_id: int, user: dict = Depends(current_user)):
    if not db.delete_conversation(user["id"], conv_id):
        raise HTTPException(404, "Conversation not found")
    return {"deleted": conv_id}


# ---------- doctors and appointments ----------

def pretty_time(start_at: str) -> str:
    return datetime.strptime(start_at, db.SLOT_FORMAT).strftime("%A %d %B %Y at %H:%M")


@app.get("/doctors")
def doctors(user: dict = Depends(current_user)):
    return {"doctors": db.list_doctors()}


@app.get("/doctors/{doctor_id}/slots")
def doctor_slots(doctor_id: int, days: int = 14, user: dict = Depends(current_user)):
    if not db.get_doctor(doctor_id):
        raise HTTPException(404, "Doctor not found")
    return {"days": db.available_slots(doctor_id, max(1, min(days, 60)))}


@app.get("/me/hours")
def my_hours(user: dict = Depends(current_user)):
    if user["type"] != "doctor":
        raise HTTPException(403, "Only doctors have working hours")
    return db.get_hours(user["id"])


@app.put("/me/hours")
def set_my_hours(h: Hours, request: Request, user: dict = Depends(current_user)):
    if user["type"] != "doctor":
        raise HTTPException(403, "Only doctors have working hours")
    try:
        start, end = (datetime.strptime(t, "%H:%M") for t in (h.start_time, h.end_time))
    except ValueError:
        raise HTTPException(400, "Times must look like 09:00")
    if not h.days or any(d not in range(7) for d in h.days):
        raise HTTPException(400, "Pick at least one working day")
    if h.slot_minutes not in (15, 20, 30, 45, 60):
        raise HTTPException(400, "Slot length must be 15, 20, 30, 45 or 60 minutes")
    if (end - start).total_seconds() < h.slot_minutes * 60:
        raise HTTPException(400, "End time must be at least one slot after the start time")
    hours = db.set_hours(user["id"], h.days, h.start_time, h.end_time, h.slot_minutes)
    audit(request, "hours", f"Dr. {user['first_name']} set hours {h.start_time}-{h.end_time}", user)
    return hours


@app.get("/specialties")
def specialties():
    return {"specialties": symptoms.SPECIALTIES}


@app.put("/me/profile")
def set_my_profile(p: Profile, request: Request, user: dict = Depends(current_user)):
    if user["type"] != "doctor":
        raise HTTPException(403, "Only doctors have a specialty")
    if p.specialty not in symptoms.SPECIALTIES:
        raise HTTPException(400, "Pick a specialty from the list")
    db.set_specialty(user["id"], p.specialty)
    audit(request, "profile", f"Dr. {user['first_name']} set specialty to {p.specialty}", user)
    return {"user": db.get_user(user["id"])}


def propose_doctors(specialty: str, limit: int = 3) -> tuple[list[dict], bool]:
    """Doctors for this specialty (or general doctors, then anyone), each with their next free slot.
    Returns (doctors, exact) where exact says whether they really have the specialty asked for."""
    doctors = db.list_doctors()
    exact = [d for d in doctors if d.get("specialty") == specialty]
    pool = exact or [d for d in doctors if (d.get("specialty") or "General medicine") == "General medicine"] or doctors
    out = []
    for d in pool:
        days = db.available_slots(d["id"], 14)
        nxt = f"{days[0]['date']} {days[0]['slots'][0]}" if days else None
        out.append({"id": d["id"], "name": d["name"], "image": d["image"], "specialty": d.get("specialty") or "General medicine",
                    "hours": d["hours"], "next_slot": nxt})
    out.sort(key=lambda d: d["next_slot"] or "9999")  # soonest available first
    return out[:limit], bool(exact)


@app.post("/assess")
def assess(a: Assessment, request: Request, user: dict = Depends(current_user)):
    """Symptom assessment: red-flag check, likely conditions with confidence, and doctors to see."""
    text = " ".join(a.symptoms.split())
    if len(text) < 3:
        raise HTTPException(400, "Tell me a little about your symptoms")
    if len(text) > 1500:
        raise HTTPException(400, "Please keep it under 1500 characters")
    if a.score is not None:
        if not 1 <= a.score <= 10:
            raise HTTPException(400, "Severity must be from 1 to 10")
        a.severity = symptoms.severity_word(a.score)
    if a.duration not in symptoms.DURATIONS or a.severity not in symptoms.SEVERITIES:
        raise HTTPException(400, "Pick a duration and severity from the list")
    if a.age is not None and not 0 <= a.age <= 120:
        raise HTTPException(400, "Age must be between 0 and 120")
    history = {k: " ".join(str(v).split())[:300] for k, v in
               (("other", a.other), ("allergies", a.allergies), ("medications", a.medications), ("conditions", a.conditions))}
    history["age"] = a.age
    if a.conversation_id is not None and not db.owns_conversation(user["id"], a.conversation_id):
        raise HTTPException(404, "Conversation not found")
    gave_history = a.age is not None or any(history[k] for k in ("allergies", "medications", "conditions"))
    if user["type"] == "patient" and gave_history:  # remembered for next time and shown to their doctors
        db.set_health(user["id"], a.age, history["allergies"], history["medications"], history["conditions"])

    result = symptoms.assess(text, a.duration, a.severity, a.score, history)
    result["doctors"], result["specialty_matched"] = propose_doctors(result["specialty"])

    top = result["conditions"][0]["name"] if result["conditions"] else "no clear match"
    summary = (
        "⚠️ Your symptoms may need emergency care. Call your local emergency number now (1122, 911 or 112)."
        if result["emergency"]
        else f"Possible reason: {top}. Suggested specialty: {result['specialty']}."
    )
    conv_id = a.conversation_id or db.create_conversation(user["id"], f"Symptom check: {text}")
    sev = f"{a.score}/10" if a.score else a.severity
    db.add_message(conv_id, "user", f"Symptoms: {text}" + (f"; also {history['other']}" if history["other"] else "")
                   + f" (for {a.duration}, {sev})")
    db.add_message(conv_id, "bot", summary, {"assessment": result})
    audit(request, "assessment", f"{user['first_name']} ran a symptom check: {top}"
          + (f" · EMERGENCY ({', '.join(result['red_flags']) or 'urgency'})" if result["emergency"] else ""),
          user, level="alert" if result["emergency"] else "info")
    return {"assessment": result, "message": summary, "conversation_id": conv_id}


EMERGENCY_TEXT = (
    "⚠️ This may be an emergency. Please stop here and call your local emergency number now: "
    "1122 (Pakistan), 911 (US) or 112 (Europe). If you can't call, ask someone near you to help."
)


def record_emergency(request: Request, user: dict, text: str, flags: list[str], conv_id: int | None, where: str) -> dict:
    """Saves the patient's words and the emergency reply, and raises an alert for staff."""
    conv_id = conv_id or db.create_conversation(user["id"], f"Emergency: {text}")
    db.add_message(conv_id, "user", text)
    db.add_message(conv_id, "bot", EMERGENCY_TEXT, {"emergency": {"red_flags": flags}})
    audit(request, "emergency", f"{user['first_name']} reported red-flag symptoms in {where}: {', '.join(flags)}",
          user, level="alert")
    return {"emergency": True, "red_flags": flags, "message": EMERGENCY_TEXT, "conversation_id": conv_id}


@app.post("/intake/check")
def intake_check(body: IntakeCheck, request: Request, user: dict = Depends(current_user)):
    """Red-flag check run on each symptom answer during the guided intake, before anything else."""
    if body.conversation_id is not None and not db.owns_conversation(user["id"], body.conversation_id):
        raise HTTPException(404, "Conversation not found")
    text = " ".join(body.text.split())[:1500]
    flags = symptoms.red_flags(text)
    if not flags:
        return {"emergency": False, "red_flags": []}
    return record_emergency(request, user, text, flags, body.conversation_id, "the symptom check")


@app.get("/me/health")
def my_health(user: dict = Depends(current_user)):
    return {"health": db.get_health(user["id"])}


# ---------- handoff to a person: callback requests and chats with staff ----------

PREFERRED_TIMES = ("As soon as possible", "Morning", "Afternoon", "Evening")
MAX_OPEN_HANDOFFS = 3


def handoff_for(user: dict, handoff_id: int) -> dict:
    """The handoff, if this user may see it: staff see all, a patient only their own."""
    h = db.get_handoff(handoff_id)
    if not h or (user["type"] == "patient" and h["patient"]["id"] != user["id"]):
        raise HTTPException(404, "Request not found")
    return h


def staff_label(user: dict) -> str:
    name = f"{user['first_name']} {user.get('last_name') or ''}".strip()
    return f"Dr. {name}" if user["type"] == "doctor" else f"{name} (clinic team)"


@app.post("/handoffs")
def create_handoff(body: HandoffRequest, request: Request, user: dict = Depends(require("patient"))):
    if body.kind not in db.HANDOFF_KINDS:
        raise HTTPException(400, "Choose a callback or a chat")
    reason = " ".join(body.reason.split())
    if len(reason) < 3:
        raise HTTPException(400, "Tell us briefly what you need help with")
    phone = (body.phone or user["phone"] or "").strip()
    if body.kind == "callback" and not PHONE_RE.match(phone):
        raise HTTPException(400, "Enter a phone number we can call")
    if body.preferred_time and body.preferred_time not in PREFERRED_TIMES:
        raise HTTPException(400, "Pick a time from the list")
    if body.conversation_id is not None and not db.owns_conversation(user["id"], body.conversation_id):
        raise HTTPException(404, "Conversation not found")
    if db.count_open_handoffs(user["id"]) >= MAX_OPEN_HANDOFFS:
        raise HTTPException(429, "You already have open requests. Our team will reach you soon.")

    conv_id = body.conversation_id or db.create_conversation(user["id"], f"Help request: {reason}")
    h = db.create_handoff(user["id"], conv_id, body.kind, reason[:500], phone or None,
                          body.preferred_time or ("As soon as possible" if body.kind == "callback" else None))
    if body.kind == "callback":
        ask, text = (f"Please call me back ({h['preferred_time'].lower()}): {reason}",
                     f"Done. Request #{h['id']}: someone from our clinic will call you on {phone} "
                     f"({h['preferred_time'].lower()}). If it becomes urgent, call 1122, 911 or 112.")
    else:
        ask, text = (f"I'd like to talk to a person: {reason}",
                     f"Request #{h['id']} sent. A member of our team will join this chat shortly. "
                     "You can keep writing here; they will see your messages.")
    db.add_message(conv_id, "user", ask)
    db.add_message(conv_id, "bot", text, {"handoff": {"id": h["id"], "kind": h["kind"]}})
    audit(request, "handoff", f"{user['first_name']} asked for a {body.kind}: {reason[:80]}", user, level="warn")
    return {"handoff": db.get_handoff(h["id"]), "message": text, "conversation_id": conv_id}


@app.get("/handoffs")
def list_handoffs(user: dict = Depends(current_user)):
    return {"handoffs": db.list_handoffs(user), "open": db.count_open_handoffs(None if user["type"] != "patient" else user["id"])}


@app.get("/handoffs/{handoff_id}")
def get_handoff(handoff_id: int, request: Request, user: dict = Depends(current_user)):
    """The request and its conversation, so staff can read what the patient already told the assistant."""
    h = handoff_for(user, handoff_id)
    conv = db.get_conversation(h["patient"]["id"], h["conversation_id"]) if h["conversation_id"] else None
    health = db.get_health(h["patient"]["id"]) if user["type"] != "patient" else None
    return {"handoff": h, "messages": conv["messages"] if conv else [], "health": health}


@app.post("/handoffs/{handoff_id}/claim")
def claim_handoff(handoff_id: int, request: Request, user: dict = Depends(staff_only)):
    h = handoff_for(user, handoff_id)
    if h["status"] == "closed":
        raise HTTPException(409, "This request is already closed")
    db.update_handoff(handoff_id, "active", user["id"])
    if h["conversation_id"]:
        joined = (f"{staff_label(user)} has joined the chat." if h["kind"] == "chat"
                  else f"{staff_label(user)} is handling your callback request.")
        db.add_message(h["conversation_id"], "notice", joined)
    audit(request, "handoff_claim", f"{user['first_name']} took request #{handoff_id}", user, h["patient"]["id"])
    return {"handoff": db.get_handoff(handoff_id)}


@app.post("/handoffs/{handoff_id}/messages")
def handoff_message(handoff_id: int, body: HandoffMessage, request: Request, user: dict = Depends(current_user)):
    """A message between the patient and staff inside the patient's conversation."""
    h = handoff_for(user, handoff_id)
    text = body.text.strip()
    if not text or len(text) > 2000:
        raise HTTPException(400, "Write a message (up to 2000 characters)")
    if h["status"] == "closed":
        raise HTTPException(409, "This request is closed. Start a new one if you still need help.")
    if not h["conversation_id"]:
        raise HTTPException(409, "This request has no conversation")
    if user["type"] == "patient":
        db.add_message(h["conversation_id"], "user", text, {"handoff_id": handoff_id})
        db.update_handoff(handoff_id)
    else:
        if h["status"] == "open":  # first reply takes the request
            db.update_handoff(handoff_id, "active", user["id"])
            db.add_message(h["conversation_id"], "notice", f"{staff_label(user)} has joined the chat.")
        db.add_message(h["conversation_id"], "staff", text,
                       {"handoff_id": handoff_id, "staff": {"id": user["id"], "name": staff_label(user)}})
        db.update_handoff(handoff_id)
        audit(request, "handoff_reply", f"{user['first_name']} replied to request #{handoff_id}", user, h["patient"]["id"])
    return {"handoff": db.get_handoff(handoff_id)}


@app.post("/handoffs/{handoff_id}/close")
def close_handoff(handoff_id: int, request: Request, user: dict = Depends(current_user)):
    h = handoff_for(user, handoff_id)
    if h["status"] != "closed":
        db.update_handoff(handoff_id, "closed", user["id"] if user["type"] != "patient" and not h["staff"] else None)
        if h["conversation_id"]:
            who = "You" if user["type"] == "patient" else staff_label(user)
            db.add_message(h["conversation_id"], "notice",
                           f"{who} closed request #{handoff_id}. Dr. Liam is back to answer your questions.")
        audit(request, "handoff_close", f"{user['first_name']} closed request #{handoff_id}", user, h["patient"]["id"])
    return {"handoff": db.get_handoff(handoff_id)}


@app.get("/appointments")
def appointments(user: dict = Depends(current_user)):
    return {"appointments": db.list_appointments(user)}


@app.post("/appointments")
def book(b: Booking, request: Request, user: dict = Depends(current_user)):
    """Books a slot for the logged-in patient and records it in their chat."""
    if user["type"] != "patient":
        raise HTTPException(403, "Only patients can book appointments")
    doctor = db.get_doctor(b.doctor_id)
    if not doctor:
        raise HTTPException(404, "Doctor not found")
    try:
        datetime.strptime(b.start_at, db.SLOT_FORMAT)
    except ValueError:
        raise HTTPException(400, "start_at must look like 2026-12-14 09:30")
    if b.conversation_id is not None and not db.owns_conversation(user["id"], b.conversation_id):
        raise HTTPException(404, "Conversation not found")
    try:
        appt = db.book_appointment(doctor["id"], user["id"], b.start_at)
    except ValueError as e:
        raise HTTPException(409, str(e))

    when = pretty_time(b.start_at)
    text = f"Your appointment with Dr. {doctor['name']} is booked for {when}. Booking #{appt['id']}."
    conv_id = b.conversation_id or db.create_conversation(user["id"], f"Appointment with Dr. {doctor['name']}")
    db.add_message(conv_id, "user", f"Book an appointment with Dr. {doctor['name']} on {when}")
    db.add_message(conv_id, "bot", text, {"appointment": appt})
    audit(request, "booking", f"{user['first_name']} booked Dr. {doctor['name']} for {b.start_at}", user, doctor["id"])
    return {"appointment": appt, "message": text, "conversation_id": conv_id}


@app.post("/appointments/{appt_id}/cancel")
def cancel(appt_id: int, request: Request, user: dict = Depends(current_user)):
    appt = db.cancel_appointment(user, appt_id)
    if not appt:
        raise HTTPException(404, "Appointment not found")
    other = appt["doctor"]["id"] if user["id"] == appt["patient"]["id"] else appt["patient"]["id"]
    audit(request, "cancel", f"{user['first_name']} cancelled booking #{appt_id} ({appt['start_at']})", user, other,
          level="warn")
    return {"appointment": appt}


@app.post("/upload")
def upload(background: BackgroundTasks, request: Request, user: dict = Depends(admin_only), file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(400, "Uploaded file has no filename")
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"Supported types: {', '.join(ALLOWED)}")

    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name
    try:
        n = rag.add_document(tmp_path, file.filename)
    finally:
        os.remove(tmp_path)
    audit(request, "kb_upload", f"Training file {file.filename} added ({n} chunks)", user)
    if n:
        background.add_task(build_suggestions, file.filename)  # runs after the response is sent
    return {"file": file.filename, "chunks_added": n}


def build_suggestions(source: str):
    try:
        log.info("Suggestions for %s: %d questions", source, rag.generate_suggestions(source))
    except rag.LLMUnavailable as e:
        log.warning("Suggestions for %s skipped: %s", source, e)


@app.post("/ask")
def ask(q: Question, request: Request, user: dict = Depends(current_user)):
    """Answers the question and saves both sides to the user's conversation (new one if no id)."""
    if q.conversation_id is not None and not db.owns_conversation(user["id"], q.conversation_id):
        raise HTTPException(404, "Conversation not found")
    # Safety first: red-flag words from a patient skip the documents and the AI entirely.
    flags = symptoms.red_flags(q.question) if user["type"] == "patient" else []
    if flags:
        res = record_emergency(request, user, q.question, flags, q.conversation_id, "the chat")
        return {"answer": res["message"], "emergency": {"red_flags": flags}, "sources": [], "unknown": False,
                "suggestions": [], "conversation_id": res["conversation_id"]}
    try:
        res = rag.answer(q.question, q.k)
    except rag.LLMUnavailable as e:
        raise HTTPException(503, str(e))
    if res.get("unknown"):
        # Nothing in the approved documents covers it: say so and offer a person instead of guessing.
        res["answer"] = ("I'm not sure about that. It isn't covered in the medical documents our clinic has approved, "
                         "so I won't guess. I can connect you to a person from our team.")
        res["handoff_offer"] = user["type"] == "patient"
    conv_id = q.conversation_id or db.create_conversation(user["id"], q.question)
    db.add_message(conv_id, "user", q.question)
    meta = {key: res[key] for key in ("sources", "suggestions", "confidence", "handoff_offer") if res.get(key)}
    db.add_message(conv_id, "bot", res["answer"], meta)
    return {**res, "conversation_id": conv_id}


@app.get("/suggestions")
def suggestions(q: str | None = None, n: int = 4):
    """Clickable topic chips built from the documents. With q, the ones closest to q."""
    return {"suggestions": rag.suggest(q, max(1, min(n, 12)))}


@app.post("/suggestions/rebuild")
def rebuild_suggestions(user: dict = Depends(admin_only)):
    """Regenerate the topic chips for every indexed document (after changing the prompt or model)."""
    try:
        return {s["source"]: rag.generate_suggestions(s["source"]) for s in rag.list_sources()}
    except rag.LLMUnavailable as e:
        raise HTTPException(503, str(e))

@app.get("/name_print")
def name_print(name: str):
    return {"name": name}

@app.get("/stats")
def stats(user: dict = Depends(admin_only)):
    return {"chunks_indexed": rag.collection.count()}



DOCTOR_NAME = "Dr. Liam"

@app.get("/doctor")
def doctor():
    return {"name": DOCTOR_NAME}


@app.get("/sources")
def sources(user: dict = Depends(admin_only)):
    return {"sources": rag.list_sources()}

# delete pdf or file 
@app.delete("/sources/{source:path}")
def delete_source(source: str, request: Request, user: dict = Depends(admin_only)):
    n = rag.delete_source(source)
    if n == 0:
        raise HTTPException(404, f"No chunks found for '{source}'")
    audit(request, "kb_delete", f"Training file {source} removed ({n} chunks)", user, level="warn")
    return {"source": source, "chunks_deleted": n}

# shoowing all databse value 
@app.get("/db")
def view_db(user: dict = Depends(admin_only)):
    rows = rag.all_rows()
    return {"total_rows": len(rows), "rows": rows}

# shoowing all databse value 
@app.get("/db/view", response_class=HTMLResponse)
def view_db_table(user: dict = Depends(admin_only)):
    rows = rag.all_rows()
    body = "".join(
        f"<tr><td>{i}</td><td>{html.escape(r['source'])}</td><td>{r['chunk']}</td>"
        f"<td class='id'>{r['id']}</td><td><pre>{html.escape(r['text'])}</pre></td>"
        f"<td class='id'>{r['embedding_preview']} … ({r['embedding_dims']} dims)</td></tr>"
        for i, r in enumerate(rows, 1)
    )
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>RAG Database</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 24px; background: #f6f7f9; color: #222; }}
  table {{ border-collapse: collapse; width: 100%; background: #fff; }}
  th, td {{ border: 1px solid #ddd; padding: 8px; vertical-align: top; text-align: left; }}
  th {{ background: #2d3748; color: #fff; position: sticky; top: 0; }}
  tr:nth-child(even) td {{ background: #fafafa; }}
  pre {{ white-space: pre-wrap; margin: 0; font-family: inherit; max-width: 700px; }}
  .id {{ font-family: monospace; font-size: 12px; color: #666; }}
</style></head>
<body>
<h2>ChromaDB collection "docs": {len(rows)} rows</h2>
<table>
<tr><th>#</th><th>Source</th><th>Chunk</th><th>ID</th><th>Text</th><th>Embedding</th></tr>
{body or '<tr><td colspan="6">No rows yet. Upload a file first.</td></tr>'}
</table>
</body></html>"""