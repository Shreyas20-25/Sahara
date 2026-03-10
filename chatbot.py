"""
Sahara - Digital Psychological Intervention System (AI-enabled, Groq-powered)

Features:
- Groq API model (default: llama-3.1-8b-instruct)
- PHQ-9 / GAD-7 / GHQ-12 screening endpoints + scoring + /screening/submit
- Chat endpoint (/chat) with debug prints, cleaning and repetition mitigation
- Crisis detection + instant helpline response
- Consent, Booking, Peer-post moderation endpoints
- Admin analytics, data retention cleanup
- Configurable via environment variables
"""
import os
import re
import uuid
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from groq import Groq

# -------------------------
# Logging
# -------------------------
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("sahara")

# -------------------------
# Config
# -------------------------
ALLOW_ORIGINS = os.getenv("ALLOW_ORIGINS", "*")
NATIONAL_CRISIS_HELPLINE = os.getenv("NATIONAL_CRISIS_HELPLINE", "1-800-273-8255")
CRISIS_TEXTLINE = os.getenv("CRISIS_TEXTLINE", "Text HOME to 741741")
DATA_RETENTION_DAYS = int(os.getenv("DATA_RETENTION_DAYS", "90"))
ANONYMIZE = os.getenv("ANONYMIZE", "true").lower() in ("1", "true", "yes")
DEFAULT_GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instruct")

# -------------------------
# App init
# -------------------------
app = FastAPI(title="Sahara - Student Mental Health (Groq-enabled)")

if ALLOW_ORIGINS == "*":
    origins = ["*"]
else:
    origins = [o.strip() for o in ALLOW_ORIGINS.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------------
# In-memory stores
# -------------------------
sessions: Dict[str, Dict[str, Any]] = {}
analytics = {"total_sessions": 0, "screenings_submitted": 0, "crisis_flags": 0, "peer_posts_moderated": 0}

# -------------------------
# Screening questions
# -------------------------
PHQ9_QUESTIONS = [
    "Little interest or pleasure in doing things?",
    "Feeling down, depressed, or hopeless?",
    "Trouble falling or staying asleep, or sleeping too much?",
    "Feeling tired or having little energy?",
    "Poor appetite or overeating?",
    "Feeling bad about yourself — or that you are a failure or have let yourself or your family down?",
    "Trouble concentrating on things, such as reading or watching television?",
    "Moving or speaking so slowly that other people could have noticed? Or the opposite — being so fidgety or restless?",
    "Thoughts that you would be better off dead or thoughts of hurting yourself in some way?",
]

GAD7_QUESTIONS = [
    "Feeling nervous, anxious, or on edge?",
    "Not being able to stop or control worrying?",
    "Worrying too much about different things?",
    "Trouble relaxing?",
    "Being so restless that it is hard to sit still?",
    "Becoming easily annoyed or irritable?",
    "Feeling afraid as if something awful might happen?",
]

GHQ12_QUESTIONS = [
    "Able to concentrate on whatever you're doing?",
    "Lost much sleep over worry?",
    "Felt you are playing a useful part in things?",
    "Felt capable of making decisions about things?",
    "Felt constantly under strain?",
    "Felt you couldn't overcome your difficulties?",
    "Able to enjoy your normal day-to-day activities?",
    "Able to face up to problems?",
    "Felt unhappy and depressed?",
    "Losing confidence in yourself?",
    "Thinking of yourself as worthless?",
    "Felt reasonably happy all things considered?",
]

OPTIONS = {
    "phq9": ["Not at all", "Several days", "More than half the days", "Nearly every day"],
    "gad7": ["Not at all", "Several days", "More than half the days", "Nearly every day"],
    "ghq12": ["Better than usual", "Same as usual", "Less than usual", "Much less than usual"],
}

# -------------------------
# Crisis detection
# -------------------------
CRISIS_PATTERNS = [
    r"\bsuicide\b",
    r"\bkill myself\b",
    r"\bhurt myself\b",
    r"\bend my life\b",
    r"\bwant to die\b",
    r"\bdie by suicide\b",
    r"\bself-?harm\b",
]
CRISIS_RE = re.compile("|".join(CRISIS_PATTERNS), flags=re.IGNORECASE)


def contains_crisis_keywords(text: str) -> bool:
    return bool(text and CRISIS_RE.search(text))

# -------------------------
# Moderation
# -------------------------
MODERATION_BLOCKLIST = {"suicide", "kill myself", "bomb", "terror", "rape", "abuse"}


def keyword_moderation(text: str) -> Dict[str, Any]:
    lower = (text or "").lower()
    hits = [k for k in MODERATION_BLOCKLIST if k in lower]
    return {"blocked": bool(hits), "hits": hits}

# -------------------------
# Anonymization
# -------------------------
def anonymize_text(text: str) -> str:
    if not text:
        return text
    t = re.sub(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[REDACTED_EMAIL]", text)
    t = re.sub(r"\b\d{5,}\b", "[REDACTED_NUMBER]", t)
    t = re.sub(r"\+?\d[\d\s\-\(\)]{7,}\d", "[REDACTED_PHONE]", t)
    return t

# -------------------------
# Scoring helpers
# -------------------------
def score_tool(responses: List[Dict[str, int]], tool: str) -> Dict[str, Any]:
    if not responses:
        return {"score": 0, "level": None}
    score = sum(int(r.get("option_index", 0)) for r in responses)

    if tool == "phq9":
        if score <= 4:
            level = "Minimal"
        elif score <= 9:
            level = "Mild"
        elif score <= 14:
            level = "Moderate"
        elif score <= 19:
            level = "Moderately severe"
        else:
            level = "Severe"
    elif tool == "gad7":
        if score <= 4:
            level = "Minimal"
        elif score <= 9:
            level = "Mild"
        elif score <= 14:
            level = "Moderate"
        else:
            level = "Severe"
    elif tool == "ghq12":
        if score <= 15:
            level = "Low"
        elif score <= 20:
            level = "Moderate"
        else:
            level = "High"
    else:
        level = "Unknown"

    return {"score": int(score), "level": level}


def map_overall_risk(phq9_level: Optional[str], gad7_level: Optional[str], ghq12_level: Optional[str]) -> Optional[str]:
    priority = ["Severe", "Moderately severe", "High", "Moderate", "Mild", "Minimal", "Low"]
    levels = [phq9_level, gad7_level, ghq12_level]
    for p in priority:
        if p in (levels or []):
            return p
    return None

# -------------------------
# Groq client setup
# -------------------------
try:
    api_key = os.getenv("GROQ_API_KEY") or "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"
    groq_client = Groq(api_key=api_key)
    logger.info("Groq client initialized successfully")
except Exception as e:
    logger.exception("Failed to initialize Groq client: %s", e)
    groq_client = None


# -------------------------
# Pydantic models (request bodies)
# -------------------------
class ChatMessage(BaseModel):
    message: str
    session_id: Optional[str] = None


class ScreeningResponse(BaseModel):
    question_id: int
    option_index: int


class ScreeningSubmission(BaseModel):
    session_id: Optional[str] = None
    phq9: List[ScreeningResponse]
    gad7: Optional[List[ScreeningResponse]] = None
    ghq12: Optional[List[ScreeningResponse]] = None


class ConsentPayload(BaseModel):
    session_id: Optional[str] = None
    consent_given: bool


class BookingPayload(BaseModel):
    session_id: Optional[str] = None
    counselor_id: str
    preferred_date: str
    notes: Optional[str] = None


class PeerPost(BaseModel):
    session_id: Optional[str] = None
    content: str
    language: Optional[str] = "en"

# -------------------------
# Session helpers
# -------------------------
def make_session(session_id: Optional[str] = None) -> str:
    sid = session_id or f"session_{uuid.uuid4().hex[:12]}"
    if sid not in sessions:
        sessions[sid] = {
            "created_at": datetime.utcnow(),
            "consent": False,
            "chat_history": [],
            "screening_results": {},
            "bookings": [],
            "flagged": False,
        }
        analytics["total_sessions"] += 1
    return sid


def truncate_old_data():
    cutoff = datetime.utcnow() - timedelta(days=DATA_RETENTION_DAYS)
    for sid, s in list(sessions.items()):
        if s.get("created_at") and s["created_at"] < cutoff:
            del sessions[sid]

# -------------------------
# API endpoints
# -------------------------
@app.get("/health")
def health():
    return {"status": "healthy", "time": datetime.utcnow().isoformat()}


@app.post("/consent")
def consent(payload: ConsentPayload):
    sid = make_session(payload.session_id)
    sessions[sid]["consent"] = bool(payload.consent_given)
    return {"session_id": sid, "consent": sessions[sid]["consent"]}


@app.get("/screening/phq9")
def get_phq9():
    return {"questions": [{"id": i + 1, "q": q} for i, q in enumerate(PHQ9_QUESTIONS)], "options": OPTIONS["phq9"]}


@app.get("/screening/gad7")
def get_gad7():
    return {"questions": [{"id": i + 1, "q": q} for i, q in enumerate(GAD7_QUESTIONS)], "options": OPTIONS["gad7"]}


@app.get("/screening/ghq12")
def get_ghq12():
    return {"questions": [{"id": i + 1, "q": q} for i, q in enumerate(GHQ12_QUESTIONS)], "options": OPTIONS["ghq12"]}


@app.post("/screening/submit")
def submit_screening(sub: ScreeningSubmission):
    sid = make_session(sub.session_id)

    phq9 = [{"question_id": r.question_id, "option_index": r.option_index} for r in (sub.phq9 or [])]
    gad7 = [{"question_id": r.question_id, "option_index": r.option_index} for r in (sub.gad7 or [])]
    ghq12 = [{"question_id": r.question_id, "option_index": r.option_index} for r in (sub.ghq12 or [])]

    phq9_res = score_tool(phq9, "phq9") if phq9 else {"score": 0, "level": None}
    gad7_res = score_tool(gad7, "gad7") if gad7 else {"score": 0, "level": None}
    ghq12_res = score_tool(ghq12, "ghq12") if ghq12 else {"score": 0, "level": None}

    results = {
        "PHQ-9": {"score": phq9_res["score"], "level": phq9_res["level"]},
        "GAD-7": {"score": gad7_res["score"], "level": gad7_res["level"]},
        "GHQ-12": {"score": ghq12_res["score"], "level": ghq12_res["level"]},
    }

    overall_risk = map_overall_risk(phq9_res["level"], gad7_res["level"], ghq12_res["level"])
    sessions[sid]["screening_results"] = {"phq9": phq9_res, "gad7": gad7_res, "ghq12": ghq12_res, "overall_risk": overall_risk}
    analytics["screenings_submitted"] += 1

    recommendations = [
        "Maintain a routine sleep schedule 🛌",
        "Practice mindfulness or breathing exercises 🌱",
        "Stay socially connected 🤝",
    ]

    return {"overall_risk": overall_risk, "tool_results": results, "recommendations": recommendations}

# -------------------------
# Simple recommendations
# -------------------------
def get_recommendations(user_message: str):
    user_message = user_message.lower()
    recs = []

    if "stress" in user_message or "pressure" in user_message:
        recs += ["💡 Try short breathing exercises 🌬️", "💡 Take small breaks to reset your focus ⏸️"]
    if "motivation" in user_message:
        recs += ["💡 Break tasks into smaller steps 📘", "💡 Reward yourself after completing tasks 🎉"]
    if "anxiety" in user_message:
        recs += ["💡 Practice grounding techniques (5-4-3-2-1) ✋", "💡 Limit caffeine and try gentle stretching 🤸"]
    if "relationship" in user_message:
        recs += ["💡 Try active listening 👂", "💡 Share your feelings honestly but kindly 💬"]
    if not recs:
        recs += ["💡 Listen to calming music 🎶", "💡 Write your thoughts in a journal ✍️"]

    return recs

@app.post("/chat")
def chat_endpoint(msg: ChatMessage):
    sid = make_session(msg.session_id)
    text = (msg.message or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Empty message")

    # Moderation check
    mod = keyword_moderation(text)
    if mod["blocked"]:
        analytics["peer_posts_moderated"] += 1
        return {
            "response": "Your message contains content that cannot be processed. If you're in danger, call emergency services.",
            "session_id": sid,
            "blocked": True,
        }

    # Crisis check
    if contains_crisis_keywords(text):
        sessions[sid]["flagged"] = True
        analytics["crisis_flags"] += 1
        return {
            "response": f"🚨 I'm concerned about your safety. Call emergency services or the helpline {NATIONAL_CRISIS_HELPLINE}. Crisis Text Line: {CRISIS_TEXTLINE}",
            "session_id": sid,
            "crisis": True,
        }

    # Build recent history
    history_items = [h for h in sessions[sid]["chat_history"] if h.get("sender") in {"user", "bot"}][-6:]
    history_text = "\n".join([f"{h['sender'].capitalize()}: {h['message']}" for h in history_items])
    user_message = anonymize_text(text) if ANONYMIZE else text

    # Prompt template with few-shot examples
    prompt_template = """Instruction: You are Sahara 🌸, a warm and supportive mental health companion.
- Reply in 3–5 sentences.
- Always be empathetic and encouraging.
- Provide specific, practical advice tailored to the student’s concern.
- For academic questions, give concrete study strategies and examples.
- For stress or emotions, suggest healthy coping methods (e.g., breathing, breaks, journaling).
- Do not repeat the same sentence or phrase more than once.
- Do not give medical or legal advice.
- If the user mentions self-harm, immediately advise contacting emergency services or helplines.

Examples:
Student: "I feel overwhelmed with assignments and exams."
Sahara: "Start by listing the top three tasks, estimate 25-minute focused slots for each (Pomodoro), and take a 5-minute break after each slot. Tackle the smallest task first to build momentum."

Student: "How can I improve my exam scores?"
Sahara: "Use active recall: after reading, close the book and write what you remember; practice with past papers under timed conditions; make concise one-page summaries for each topic."

Student: "I'm feeling anxious and can't sleep."
Sahara: "Try a 4-4-8 breathing pattern before bed, limit screens 30 minutes before sleep, and write down any worries to clear your mind."

Conversation so far:
{history}

Input: "{user_message}"

Response:
"""

    prompt_text = prompt_template.format(history=history_text, user_message=user_message)

    # Generate via Groq
    try:
        if groq_client is None:
            logger.warning("No Groq client available; returning fallback.")
            reply = "I'm here for you. Tell me more about what's on your mind."
        else:
            chat_completion = groq_client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[
                    {"role": "system", "content": "You are a helpful academic + mental health support assistant."},
                    {"role": "user", "content": user_message}
                ],
                max_tokens=512,
                temperature=0.7,
            )


            # Extract reply
            try:
                reply_raw = chat_completion.choices[0].message.content
            except Exception:
                reply_raw = str(chat_completion)

            # Debug prints
            logger.debug("PROMPT SENT: %s", prompt_text)
            logger.debug("RAW MODEL OUTPUT: %s", reply_raw)

            candidate = (reply_raw or "").strip()

            # Strip role labels
            candidate = re.sub(r"^(Sahara|Assistant)\s*:\s*", "", candidate).strip()

            # Sentence split + dedupe
            sentences = re.split(r"(?<=[.!?])\s+", candidate)
            unique_sentences = []
            for s in sentences:
                s = s.strip()
                if s and s not in unique_sentences:
                    unique_sentences.append(s)
            candidate = " ".join(unique_sentences[:5]).strip()

            # Smart fallback
            if not candidate:
                if any(word in user_message.lower() for word in ["exam", "study", "assignment", "academic"]):
                    candidate = "Try the Pomodoro method: 25 minutes focused study, then a 5-minute break. Use past papers to practice under timed conditions."
                else:
                    candidate = "Take a deep breath 🌸. Short breaks, breathing exercises, or writing down your worries can help you reset."

            # Cap length
            if len(candidate) > 800:
                candidate = candidate[:800].rsplit(".", 1)[0] + "."

            reply = candidate

    except Exception as e:
        logger.exception("Groq generation failed: %s", e)
        reply = "I’m having trouble generating a response right now. Would you like a short grounding exercise?"

    # Avoid exact repetition
    last_bot = [h for h in history_items if h.get("sender") == "bot"]
    if last_bot and reply == last_bot[-1]["message"]:
        reply = "Is there something else on your mind you'd like to explore?"

    # Save history
    sessions[sid]["chat_history"].append({"sender": "user", "message": user_message, "ts": datetime.utcnow().isoformat()})
    sessions[sid]["chat_history"].append({"sender": "bot", "message": reply, "ts": datetime.utcnow().isoformat()})

    # Recommendations
    recommendations = get_recommendations(user_message)

    return {"response": reply, "session_id": sid, "crisis": False, "recommendations": recommendations}


@app.post("/peer/post")
def peer_post(payload: PeerPost):
    sid = make_session(payload.session_id)
    content = (payload.content or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="Empty content")

    mod = keyword_moderation(content)
    blocked = mod["blocked"]
    sessions[sid]["chat_history"].append({
        "sender": "peer",
        "message": anonymize_text(content) if (content and ANONYMIZE) else content,
        "ts": datetime.utcnow().isoformat(),
        "blocked": blocked,
    })
    analytics["peer_posts_moderated"] += 1

    return {"accepted": not blocked, "reason": None if not blocked else "Content flagged by moderation"}


@app.post("/booking")
def create_booking(b: BookingPayload):
    sid = make_session(b.session_id)
    note = anonymize_text(b.notes) if (b.notes and ANONYMIZE) else b.notes
    booking = {"booking_id": f"bk_{uuid.uuid4().hex[:8]}", "counselor_id": b.counselor_id, "preferred_date": b.preferred_date, "notes": note, "created_at": datetime.utcnow().isoformat()}
    sessions[sid]["bookings"].append(booking)
    return {"status": "booked", "booking": booking, "session_id": sid}


@app.get("/admin/analytics")
def admin_analytics(secret: Optional[str] = None):
    return {"aggregated": analytics, "note": "No raw messages or PII are returned."}


@app.post("/admin/cleanup")
def admin_cleanup(secret: Optional[str] = None):
    truncate_old_data()
    return {"status": "ok"}


# -------------------------
# Run with Uvicorn
# -------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("sahara_groq_backend:app", host="0.0.0.0", port=int(os.getenv("PORT", 8000)), reload=True)
