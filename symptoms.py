"""Symptom assessment: an emergency red-flag check, then an AI estimate of likely conditions.

Order matters for safety:
1. Red flags are matched with fixed rules, before and regardless of the AI. Any match means emergency.
2. The local LLM proposes likely conditions, a confidence for each, and the specialty to see.
   Its output is validated; if it is missing or unusable, a built-in rules table answers instead.
3. Urgency can only be raised by the AI, the severity or the age, never lowered below what the red flags say.

This is triage support, not a diagnosis: the UI says so on every result.
"""
import json
import re

import rag

SPECIALTIES = [
    "General medicine", "Cardiology", "Pulmonology", "Neurology", "Gastroenterology", "Dermatology",
    "ENT", "Orthopedics", "Pediatrics", "Gynecology", "Psychiatry", "Endocrinology", "Urology", "Ophthalmology",
]
# Triage levels, lowest to highest: care at home, a routine visit, see a doctor soon, emergency now.
URGENCY = ["self-care", "routine", "soon", "emergency"]
DURATIONS = ["today", "1-3 days", "4-7 days", "1-4 weeks", "over a month"]
SEVERITIES = ["mild", "moderate", "severe"]

# ---------- 1. red flags: always an emergency ----------

RED_FLAGS = [
    (r"chest (pain|tightness|pressure)|pain in (my|the) chest|heart attack", "Chest pain or pressure"),
    (r"(can'?t|cannot|hard to|difficult(y)?|trouble|struggling to) breath|short(ness)? of breath|breathless|gasping|choking",
     "Difficulty breathing"),
    (r"face (droop|drooping)|slurred speech|can'?t speak|weakness (on|in) one side|one side.*(numb|weak)|stroke",
     "Possible stroke signs"),
    (r"unconscious|passed out|fainted|fainting|unresponsive|collapsed", "Fainting or loss of consciousness"),
    (r"seizure|convuls", "Seizure"),
    (r"(heavy|severe|uncontrolled|won'?t stop) bleed|bleeding (heavily|a lot)|vomit(ing)? blood|cough(ing)? (up )?blood|blood in vomit",
     "Heavy bleeding or coughing/vomiting blood"),
    (r"(throat|tongue|lips?|face) (is |are )?(swell|swollen)|swell(ing|ed|ing up)? (of )?(my |the )?(throat|tongue|lips?|face)"
     r"|swollen (throat|tongue|lips?|face)|anaphyla|severe allergic", "Severe allergic reaction"),
    (r"suicid|kill myself|end my life|self[- ]harm|hurt myself", "Thoughts of self-harm"),
    (r"stiff neck.*fever|fever.*stiff neck", "Fever with stiff neck"),
    (r"worst headache|sudden severe headache|thunderclap", "Sudden severe headache"),
    (r"poison|overdose|swallowed (bleach|chemical|pills)", "Poisoning or overdose"),
    (r"pregnan.*(bleed|severe pain)|(bleed|severe pain).*pregnan", "Bleeding or severe pain in pregnancy"),
    (r"severe (abdominal|stomach|belly) pain", "Severe abdominal pain"),
]


def red_flags(text: str) -> list[str]:
    t = " " + text.lower() + " "
    return [label for pattern, label in RED_FLAGS if re.search(pattern, t)]


# ---------- 3. fallback rules table ----------

RULES = [
    ({"fever", "cough", "sore throat", "runny nose", "sneez", "congest"},
     [("Common cold", 60), ("Influenza (flu)", 45), ("Viral throat infection", 35)], "General medicine"),
    ({"fever", "body ache", "chills", "fatigue", "tired"},
     [("Influenza (flu)", 55), ("Viral fever", 45), ("Dengue (if in an outbreak area)", 20)], "General medicine"),
    ({"cough", "phlegm", "mucus", "wheez", "chest congestion"},
     [("Acute bronchitis", 50), ("Asthma flare-up", 30), ("Chest infection", 30)], "Pulmonology"),
    ({"headache", "migraine", "light sensitiv", "nausea"},
     [("Tension headache", 50), ("Migraine", 45), ("Dehydration", 20)], "Neurology"),
    ({"dizz", "vertigo", "spinning", "balance"},
     [("Inner-ear (vestibular) problem", 45), ("Low blood pressure", 30), ("Dehydration", 25)], "ENT"),
    ({"stomach", "abdominal", "belly", "nausea", "vomit", "diarr", "loose motion"},
     [("Gastroenteritis (stomach bug)", 55), ("Food poisoning", 40), ("Gastritis", 25)], "Gastroenterology"),
    ({"heartburn", "acid", "reflux", "burning chest after eating", "indigestion"},
     [("Acid reflux (GERD)", 60), ("Gastritis", 35)], "Gastroenterology"),
    ({"rash", "itch", "hives", "red spots", "skin"},
     [("Allergic skin reaction", 45), ("Eczema", 35), ("Contact dermatitis", 30)], "Dermatology"),
    ({"ear pain", "earache", "ear", "hearing"},
     [("Ear infection", 55), ("Ear wax build-up", 30)], "ENT"),
    ({"back pain", "joint pain", "knee", "shoulder", "sprain", "swollen joint", "neck pain"},
     [("Muscle strain", 50), ("Arthritis flare", 30), ("Ligament sprain", 30)], "Orthopedics"),
    ({"urin", "burning when", "pee", "bladder"},
     [("Urinary tract infection", 60), ("Kidney irritation", 25)], "Urology"),
    ({"thirst", "frequent urination", "weight loss", "blurred vision", "sugar"},
     [("High blood sugar / diabetes", 50), ("Thyroid imbalance", 20)], "Endocrinology"),
    ({"anxi", "panic", "stress", "can't sleep", "insomnia", "low mood", "depress", "sad"},
     [("Anxiety", 45), ("Stress-related insomnia", 35), ("Low mood / depression", 35)], "Psychiatry"),
    ({"eye", "red eye", "itchy eyes", "vision", "watery eyes"},
     [("Conjunctivitis (pink eye)", 50), ("Eye strain", 35), ("Allergic eye irritation", 30)], "Ophthalmology"),
    ({"chest pain", "chest tight", "pressure in chest", "chest pressure", "left arm", "jaw pain"},
     [("Heart attack or angina (needs urgent checks)", 55), ("Muscle strain of the chest wall", 30), ("Acid reflux (GERD)", 25)], "Cardiology"),
    ({"shortness of breath", "breathless", "wheez", "can't breathe", "difficulty breathing"},
     [("Asthma flare", 45), ("Chest infection", 40), ("Heart or lung problem needing checks", 30)], "Pulmonology"),
    ({"palpitation", "racing heart", "heart racing", "irregular heartbeat"},
     [("Heart rhythm irregularity", 40), ("Anxiety", 35), ("Too much caffeine", 25)], "Cardiology"),
    ({"period", "menstrual", "pelvic", "vaginal"},
     [("Menstrual cramps", 50), ("Hormonal imbalance", 30)], "Gynecology"),
]


def rules_assessment(text: str) -> dict | None:
    t = text.lower()
    best = None
    for keys, conditions, specialty in RULES:
        hits = sum(1 for k in keys if k in t)
        if hits and (best is None or hits > best[0]):
            best = (hits, conditions, specialty)
    if not best:
        return None
    hits, conditions, specialty = best
    boost = min(1.0, 0.75 + 0.1 * hits)  # more matching symptoms = a bit more confident
    return {
        "conditions": [
            {"name": n, "confidence": round(c * boost), "reason": "Matches the symptoms you described."}
            for n, c in conditions
        ],
        "specialty": specialty,
        "urgency": "routine",
        "advice": "Rest, drink plenty of fluids and see a doctor if symptoms get worse or do not improve.",
    }


# ---------- 2. AI estimate ----------

SCHEMA = {
    "type": "object",
    "properties": {
        "conditions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "confidence": {"type": "integer"},
                    "reason": {"type": "string"},
                },
                "required": ["name", "confidence", "reason"],
            },
        },
        "specialty": {"type": "string", "enum": SPECIALTIES},
        "urgency": {"type": "string", "enum": URGENCY},
        "advice": {"type": "string"},
    },
    "required": ["conditions", "specialty", "urgency", "advice"],
}

PROMPT = """You are a careful medical triage assistant. A patient reports:

Main symptoms: {symptoms}
Other symptoms: {other}
Duration: {duration}
Severity: {severity}
Age: {age}
Allergies: {allergies}
Current medicines: {medications}
Known conditions: {conditions}
{context}
List the 3 most likely possible reasons for these symptoms, most likely first. For each give a confidence
from 1 to 100 (how likely it is, compared to the others) and a one-sentence reason linked to the symptoms,
age and history. Pick the medical specialty the patient should see from: {specialties}.
Pick urgency from: self-care (manage at home), routine (book a regular visit), soon (see a doctor within
a day or two), emergency. Give one or two sentences of practical next steps, speaking to the patient
directly as "you". Use plain, calm language.
Do not prescribe medicines; if allergies or current medicines matter, say to tell the doctor."""


def _clean(raw: dict) -> dict | None:
    conds = []
    for c in raw.get("conditions") or []:
        name = str(c.get("name", "")).strip()
        if not name or len(name) > 80:
            continue
        digits = re.sub(r"[^0-9]", "", str(c.get("confidence", "")))  # the model sometimes writes "80%"
        if not digits:
            continue
        conf = int(digits[:3])
        # A small local model overstates certainty, so cap it.
        conds.append({"name": name, "confidence": max(5, min(conf, 85)), "reason": str(c.get("reason", "")).strip()[:240]})
    if not conds:
        return None
    seen, uniq = set(), []
    for c in sorted(conds, key=lambda c: -c["confidence"]):
        if c["name"].lower() not in seen:
            seen.add(c["name"].lower())
            uniq.append(c)
    specialty = raw.get("specialty") if raw.get("specialty") in SPECIALTIES else "General medicine"
    urgency = raw.get("urgency") if raw.get("urgency") in URGENCY else "routine"
    return {"conditions": uniq[:3], "specialty": specialty, "urgency": urgency,
            "advice": str(raw.get("advice", "")).strip()[:400]}


def ai_assessment(symptoms: str, duration: str, severity: str, history: dict | None = None) -> dict | None:
    history = history or {}
    # Clinic documents about these symptoms, if any, help the model.
    context = ""
    try:
        hits = [h for h in rag.retrieve(symptoms, 3) if h["score"] >= rag.MIN_SCORE]
        if hits:
            context = "\nRelevant notes from the clinic's documents:\n" + "\n".join(h["text"][:500] for h in hits) + "\n"
    except Exception:
        pass
    raw = rag._ask_llm(
        PROMPT.format(symptoms=symptoms, duration=duration, severity=severity, context=context,
                      specialties=", ".join(SPECIALTIES),
                      other=history.get("other") or "none", age=history.get("age") or "not given",
                      allergies=history.get("allergies") or "none known",
                      medications=history.get("medications") or "none",
                      conditions=history.get("conditions") or "none known"),
        format=SCHEMA,
        options={"temperature": 0.2, "num_predict": 800},  # room for three reasons; cut-off JSON is unusable
    )
    try:
        return _clean(json.loads(raw))
    except (json.JSONDecodeError, AttributeError):
        return None


# ---------- putting it together ----------

def _raise(level: str, at_least: str) -> str:
    return max(level, at_least, key=URGENCY.index)


def severity_word(score: int) -> str:
    """1-10 pain/discomfort scale -> mild (1-3), moderate (4-6), severe (7-10)."""
    return "mild" if score <= 3 else "moderate" if score <= 6 else "severe"


def assess(symptoms: str, duration: str, severity: str, score: int | None = None, history: dict | None = None) -> dict:
    """symptoms: the main complaint. history: other, age, allergies, medications, conditions (all optional)."""
    history = history or {}
    all_symptoms = f"{symptoms}. {history.get('other') or ''}"
    flags = red_flags(all_symptoms)
    sev_text = f"{score}/10 ({severity})" if score else severity
    result, source = None, "ai"
    try:
        result = ai_assessment(symptoms, duration, sev_text, history)
    except rag.LLMUnavailable:
        pass
    rules = rules_assessment(all_symptoms)
    if result is None:
        result, source = rules, "rules"
    elif rules and result["specialty"] == "General medicine" and rules["specialty"] != "General medicine":
        # The small model defaults to general medicine; the rules table knows the specialist.
        result["specialty"] = rules["specialty"]
    if result is None:
        result = {
            "conditions": [],
            "specialty": "General medicine",
            "urgency": "routine",
            "advice": "I couldn't match these symptoms to common conditions. A general doctor can examine you and advise.",
        }

    age = history.get("age")
    if age is not None and age < 16:
        result["specialty"] = "Pediatrics"  # children see a pediatrician first

    urgency = result["urgency"]
    if severity == "severe" or (score or 0) >= 7:
        urgency = _raise(urgency, "soon")
    if duration == "over a month":
        urgency = _raise(urgency, "routine")
    if age is not None and age >= 75:
        urgency = _raise(urgency, "routine")  # older adults get checked rather than left to self-care
    if age is not None and (age < 1 or (age >= 75 and severity != "mild")):
        urgency = _raise(urgency, "soon")  # babies and older adults get checked sooner
    if flags:
        urgency = "emergency"
    return {
        **result,
        "score": score,
        "history": history,
        "urgency": urgency,
        "emergency": urgency == "emergency",
        "red_flags": flags,
        "source": source,
        "symptoms": symptoms,
        "duration": duration,
        "severity": severity,
    }
