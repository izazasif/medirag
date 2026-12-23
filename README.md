# 🩺 Dr. Liam (MediRAG): a private, local AI health assistant

**Dr. Liam** is a health assistant for clinics that runs **entirely on your own machine**: the language model, the document search, the database, everything. No cloud API, no API key, and no patient message ever leaves the computer.

It answers questions **only from documents the clinic has approved**, guides patients through a **symptom check**, stops immediately on **emergency red flags**, lets patients **book a doctor**, and hands over to a **real person** whenever it isn't sure.

![Dr. Liam home page](docs/screenshots/01-home.jpg)

> ⚠️ A learning project, not a medical device. It does not diagnose, and it is not a substitute for professional medical advice. The screenshots use a fictional clinic, doctors and patients.

---

## ✨ What makes it different

| | Typical chatbot | **Dr. Liam** |
|---|---|---|
| Where it runs | Someone else's cloud | **100% local** (Ollama + Llama 3.2) |
| Patient data | Sent to a third party | **Never leaves the machine** |
| Where answers come from | The model's general memory | **Only the clinic's approved documents**, with sources and a confidence score |
| When it doesn't know | Often makes something up | Says *"I'm not sure"* and **offers a real person** |
| Emergencies | Up to the model | **Fixed safety rules run first** and stop the conversation |
| Symptoms | Free chat | **Guided intake**, one question at a time, then a triage level |
| After the answer | Dead end | **Book a doctor**, **request a callback** or **chat with staff** |

---

## 🧭 Features

### 1. Answers only from approved documents (RAG)
Admins upload clinic handbooks, guidelines and policies (`.pdf`, `.txt`, `.md`). Every answer shows the document it came from, how well it matched, and a confidence level. If nothing in the documents covers the question, Dr. Liam **refuses to guess** and offers to connect the patient to a person.

![An answer with its source and confidence](docs/screenshots/02-answers-with-sources.jpg)

### 2. Guided symptom intake
Eight short questions, one at a time: main symptom, how long, severity from 1 to 10, other symptoms, age, allergies, current medicines and long-term conditions. Answers are remembered, so next time the patient can just confirm *"Still the same"*. Doctors see this health profile too.

![The 1 to 10 severity question](docs/screenshots/03-guided-intake.jpg)

### 3. Triage with possible reasons and the right doctor
Each case is sorted into one of four levels: **Emergency**, **See a doctor soon**, **Book a routine visit** or **Self-care at home**. The result lists **possible reasons** (never *"you have X"*) with a relative confidence, practical next steps, the specialty to see, and doctors with their next free slot, bookable in one click. Every result says clearly that it is **not a diagnosis**.

The AI estimate comes from the local LLM. If Ollama isn't running, a built-in rules table answers instead. Safety rules on top: severity 7/10 or more is never below *see a doctor soon*, children are sent to pediatrics, and older adults are never left to self-care.

![A triage result with possible reasons and a doctor to book](docs/screenshots/04-triage-result.jpg)

### 4. Emergency red flags, before any AI
Chest pain, trouble breathing, stroke signs, heavy bleeding, a severe allergic reaction, self-harm language and similar red flags are caught with **fixed rules, not the model's judgment**. They are checked on every patient message and every symptom answer **before** the AI runs. A match stops the flow, shows tap-to-call emergency numbers, and raises an alert for staff.

![The emergency stop](docs/screenshots/05-emergency.jpg)

### 5. A real person whenever you need one
From any screen, a patient can **chat with the clinic team** or **request a callback** at a preferred time. Staff take the request from their dashboard and reply live. The reply appears in the patient's chat without a reload.

| Patient | Doctor |
|---|---|
| ![The patient chatting with a doctor](docs/screenshots/06-talk-to-a-person.jpg) | ![The doctor's patient requests queue](docs/screenshots/07-doctor-requests.jpg) |

### 6. Role-based dashboards
- **Patients** get the chat, their history and their upcoming visits.
- **Doctors** set their working hours and specialty, answer patient requests, and look up patient records and test reports by patient ID.
- **Admins** manage the chatbot's training documents, doctors, patients, appointment reports, and a **security log** that records logins, failed logins, record views and emergencies.

![The admin command overview](docs/screenshots/08-admin-overview.jpg)

### Also included
- Login with roles (patient, doctor, admin), PBKDF2-hashed passwords, 7-day sessions, and a lockout after 5 failed logins.
- Admin **"Forgot password"**: a one-time code is printed in the server console, so only whoever runs the server can reset it. Admins can reset doctors' and patients' passwords.
- Conversation history per user, and an animated doctor avatar that thinks and talks.

---

## 🧠 How it works

```
 Patient message
      │
      ├─► Red-flag rules ──── match? ──► STOP: emergency numbers + alert to staff
      │
      ▼
 Embed the question (all-MiniLM-L6-v2) ─► ChromaDB: 25 nearest document chunks
      │
      ▼
 Cross-encoder re-ranker ─► keep the truly relevant chunks (off-topic? skip the LLM)
      │
      ▼
 Ollama + Llama 3.2 ─► answer ONLY from those chunks, or "not found"
      │
      ├─ found ─────► answer + sources + confidence
      └─ not found ─► "I'm not sure" + Talk to a person / Request a callback
```

The symptom check uses the same local model with a strict JSON schema, then applies the safety rules on top: red flags always win, and severity and age can only raise the urgency, never lower it.

---

## 🧰 Tech stack

**Backend:** Python · FastAPI · SQLite · ChromaDB · Sentence-Transformers (`all-MiniLM-L6-v2` + `ms-marco-MiniLM` cross-encoder) · Ollama · Llama 3.2 · pypdf
**Frontend:** Vue 3 (Composition API) · Vue Router · Vite · hand-made SVG avatar and charts

```
medirag/
├── main.py                 FastAPI: auth, roles, chat, triage, booking, handoff, admin APIs
├── rag.py                  RAG engine: chunking, embeddings, ChromaDB, re-ranking, LLM prompt
├── symptoms.py             Red-flag rules, AI triage with a rules fallback, urgency logic
├── db.py                   SQLite: users, sessions, chats, appointments, reports, requests, audit log
├── sample_clinic_handbook.md   Fictional clinic handbook to try it with
└── frontend/src/
    ├── pages/              Home, Login, patient Chat
    └── dashboard/          Doctor and admin dashboards (overview, requests, schedule, records, ...)
```

---

## 🚀 Run it on your machine

**You need:** Python 3.11+, Node.js 18+ and [Ollama](https://ollama.com).

```bash
# 1. Get the code
git clone https://github.com/izazasif/medirag.git
cd medirag

# 2. Backend
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 3. The local language model
ollama pull llama3.2:1b             # fast; "llama3.2:3b" gives more accurate answers

# 4. Start the API (http://127.0.0.1:8000/docs)
python -m uvicorn main:app --reload

# 5. In a second terminal, start the web app (http://localhost:5173)
cd frontend
npm install
npm run dev
```

Then:
1. Open **http://localhost:5173**, click **Join us** and register. The **first** account can choose the **Admin** type; after that, admin sign-up closes.
2. In the admin dashboard, open **Chatbot training** and upload `sample_clinic_handbook.md` (or your own documents).
3. Register a **doctor** and a **patient** (in another browser or a private window), and try the chat.

Notes:
- The first start takes about 30 s while the embedding models download.
- The database (`medirag.db`), the uploads and the vector store (`chroma_db/`) stay on your machine and are not in git.
- Answers take a few seconds on a laptop CPU. A bigger model is more accurate but slower.

---

## 🛣️ Roadmap

- [x] Local RAG with sources, confidence and re-ranking
- [x] Logins, roles and audit log
- [x] Doctor and admin dashboards
- [x] Appointment booking in the chat
- [x] Guided symptom intake and four-level triage
- [x] Rule-based emergency red flags
- [x] Callback requests and live chat with staff
- [ ] Streaming answers word by word in the chat
- [ ] Notifications (email or SMS) for bookings and callbacks
- [ ] Multilingual answers (Urdu and English)
- [ ] Voice input and spoken answers
- [ ] One-command deployment (Docker)

## ⚠️ Limitations

- The small 1B model can still misread a document or phrase an answer badly. Sources are always shown so that answers can be checked, and `llama3.2:3b` is noticeably more accurate.
- Red-flag rules only catch the phrasings they know. Extend `RED_FLAGS` in `symptoms.py` with the wording your patients use.
- The triage is decision support for a demo, not a validated clinical tool.

---

Built by [@izazasif](https://github.com/izazasif). Questions and suggestions are welcome: open an issue.
