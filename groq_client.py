"""
groq_client.py
--------------
All Groq API interactions live here. Decoupled from Flask.
Uses few-shot prompting to force valid JSON responses.
"""
import os
import json
import re
import logging
from datetime import date
from groq import Groq
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

MODEL = "llama-3.3-70b-versatile"
_client = None


def get_client():
    """Lazy singleton for Groq client."""
    global _client
    if _client is None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError("GROQ_API_KEY missing from environment.")
        _client = Groq(api_key=api_key)
    return _client


from news_fetcher import fetch_real_news



QUIZ_SYSTEM = """You are FactIN Quiz Engine. Output ONLY valid JSON. No markdown, no prose."""

QUIZ_FEWSHOT_USER = """Make 1 MCQ from this article:
{"id":1,"title":"ISRO tests RLV","summary":"ISRO completed an autonomous landing of its RLV-TD."}
JSON schema only."""

QUIZ_FEWSHOT_ASSISTANT = """{
  "questions": [
    {
      "id": 1,
      "article_id": 1,
      "question": "Which Indian agency conducted the autonomous landing test of the RLV-TD?",
      "options": ["DRDO", "ISRO", "HAL", "BARC"],
      "correct_index": 1,
      "explanation": "The article states ISRO completed the autonomous landing of its RLV-TD."
    }
  ]
}"""


def _build_quiz_messages(articles):
    compact = [
        {"id": a["id"], "title": a["title"], "summary": a["summary"]}
        for a in articles
    ]
    user_req = f"""Below are 15 news articles. Create EXACTLY 10 multiple-choice questions based STRICTLY on them.

Rules:
- Each question references a specific article via "article_id".
- 4 options each. correct_index is 0-3.
- Question must be answerable from the article summary alone.
- Vary difficulty. Cover at least 8 different articles.
- Include a one-sentence explanation citing the article.

Articles:
{json.dumps(compact, ensure_ascii=False)}

Return ONLY JSON with key "questions" (array of 10)."""
    return [
        {"role": "system", "content": QUIZ_SYSTEM},
        {"role": "user", "content": QUIZ_FEWSHOT_USER},
        {"role": "assistant", "content": QUIZ_FEWSHOT_ASSISTANT},
        {"role": "user", "content": user_req},
    ]


# ------------------------------------------------------------------
# JSON extraction & repair
# ------------------------------------------------------------------
def _extract_json(text: str):
    """Robust JSON extraction even if the model wraps output in fences."""
    if not text:
        raise ValueError("Empty response")
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("No JSON object found in response")
    return json.loads(match.group(0))


# ------------------------------------------------------------------
# Public API
# ------------------------------------------------------------------
from news_fetcher import fetch_real_news


def fetch_news():

    articles = fetch_real_news()

    print("ARTICLES FETCHED:", len(articles))

    return articles


def generate_quiz(articles):
    """Generate 10 MCQs from given articles. Falls back to deterministic quiz."""
    try:
        client = get_client()
        resp = client.chat.completions.create(
            model=MODEL,
            messages=_build_quiz_messages(articles),
            temperature=0.5,
            max_tokens=3000,
            response_format={"type": "json_object"},
        )
        raw = resp.choices[0].message.content
        data = _extract_json(raw)
        questions = data.get("questions", [])
        clean = []
        for i, q in enumerate(questions[:10], start=1):
            if (
                isinstance(q.get("options"), list)
                and len(q["options"]) == 4
                and isinstance(q.get("correct_index"), int)
                and 0 <= q["correct_index"] <= 3
            ):
                q["id"] = i
                clean.append(q)
        if len(clean) < 10:
            logger.warning("Only %d valid questions, padding fallback", len(clean))
            clean = (clean + _fallback_quiz(articles))[:10]
        return clean
    except Exception as e:
        logger.exception("Quiz generation failed: %s", e)
        return _fallback_quiz(articles)


# ------------------------------------------------------------------
# Fallbacks (graceful degradation)
# ------------------------------------------------------------------
def _fallback_news():
    base = [
        ("India", "Technology", "India Rolls Out Nationwide 6G Research Mission",
         "The Department of Telecom unveiled a roadmap targeting indigenous 6G patents by 2030, with IIT-led research hubs in five cities.", "PIB India"),
        ("India", "Economy", "RBI Holds Repo Rate at 6.5% for Eighth Consecutive Meeting",
         "The Monetary Policy Committee maintained a neutral stance citing balanced inflation risks and steady GDP growth above 7%.", "RBI Bulletin"),
        ("India", "Politics", "Parliament Passes Digital India Bill After Heated Debate",
         "The bill establishes a new regulator for online platforms and updates data-protection rules, replacing the IT Act of 2000.", "The Hindu"),
        ("India", "Sports", "Indian Hockey Team Wins Bronze at Asian Champions Trophy",
         "The men's team edged Malaysia 3-2 in the bronze-medal match, consolidating India's position as a top Asian hockey side.", "Hockey India"),
        ("India", "Science", "Chandrayaan-4 Sample Return Mission Receives Cabinet Approval",
         "ISRO's follow-up lunar mission aims to bring back regolith samples from the south pole by 2028.", "ISRO"),
        ("India", "Culture", "UNESCO Adds Garba of Gujarat to Intangible Heritage List",
         "The traditional dance form joins yoga and Kumbh Mela on the list, recognised for its community and ritual significance.", "UNESCO"),
        ("India", "Defence", "Indian Army Conducts High-Altitude Exercise Near LAC",
         "A multi-day combined-arms exercise in Ladakh tested cold-weather logistics and drone-integrated surveillance near the Line of Actual Control.", "PIB Defence"),
        ("India", "Economy", "UPI Crosses 15 Billion Monthly Transactions for First Time",
         "NPCI data shows real-time payments grew 42% year-on-year, driven by tier-2 and tier-3 city adoption.", "NPCI"),
        ("India", "Politics", "Election Commission Announces Schedule for State Assembly Polls",
         "Five states will vote in a three-phase exercise beginning next month, with results declared on a single counting day.", "ECI"),
        ("India", "Science", "AIIMS Delhi Reports Breakthrough in Sickle-Cell Gene Therapy Trial",
         "Phase-II results showed sustained haemoglobin recovery in 80% of patients, paving the way for affordable treatment.", "AIIMS"),
        ("Global", "Geopolitics", "UN Security Council Adopts Resolution on Sudan Ceasefire",
         "The 15-member council unanimously called for a 90-day humanitarian truce and unimpeded aid access across Darfur.", "UN News"),
        ("Global", "Technology", "OpenAI and Anthropic Announce Joint Safety Evaluation Framework",
         "The labs published a shared methodology for red-teaming frontier models, inviting third-party auditors to participate.", "TechCrunch"),
        ("Global", "Economy", "US Federal Reserve Signals Possible Rate Cut by Q3",
         "Chair Powell cited cooling labor markets and stable core PCE inflation in testimony before the Senate Banking Committee.", "Bloomberg"),
        ("Global", "Climate", "COP Summit Reaches Agreement on Loss and Damage Fund Operationalisation",
         "Developed nations pledged $300 billion annually by 2030, with disbursements managed by a new World Bank-hosted facility.", "UNFCCC"),
        ("Global", "Science", "James Webb Telescope Detects Water Vapor on Exoplanet K2-18b",
         "Spectroscopy reveals atmospheric water and methane on the sub-Neptune world, strengthening its candidacy as a Hycean planet.", "NASA"),
    ]
    return [
        {"id": i + 1, "region": r, "category": c, "title": t, "summary": s, "source": src}
        for i, (r, c, t, s, src) in enumerate(base)
    ]


def _fallback_quiz(articles):
    """Deterministic quiz built from first 10 articles."""
    out = []
    for i, art in enumerate(articles[:10], start=1):
        words = art["title"].split()
        keyword = next((w for w in words if len(w) > 4), art["title"])
        opts = [keyword, "Random Option A", "Random Option B", "Random Option C"]
        out.append({
            "id": i,
            "article_id": art["id"],
            "question": f"Which keyword appears in the headline: \"{art['title']}\"?",
            "options": opts,
            "correct_index": 0,
            "explanation": f"The keyword '{keyword}' is in the title of article #{art['id']}.",
        })
    return out
# import os
# import json
# import re
# from datetime import date
# from groq import Groq
# from dotenv import load_dotenv

# load_dotenv()

# MODEL = "llama-3.3-70b-versatile"
# client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# NEWS_SYSTEM = """You are FactIN, a precise news synthesizer. You output ONLY valid JSON.
# No prose, no markdown fences, no commentary. JSON must be parseable by Python's json.loads."""

# NEWS_FEWSHOT_USER = """Generate 2 plausible recent news headlines (1 Indian, 1 Global).
# Return ONLY JSON in this exact schema."""

# NEWS_FEWSHOT_ASSISTANT = """{
#   "articles": [
#     {
#       "id": 1,
#       "region": "India",
#       "category": "Technology",
#       "title": "ISRO Successfully Tests Reusable Launch Vehicle Prototype",
#       "summary": "Indian Space Research Organisation completed an autonomous landing experiment of its RLV-TD at Chitradurga, advancing India's reusable rocket ambitions.",
#       "source": "ISRO Press Release"
#     },
#     {
#       "id": 2,
#       "region": "Global",
#       "category": "Economy",
#       "title": "European Central Bank Holds Rates Steady Amid Inflation Cooling",
#       "summary": "The ECB kept its key deposit rate unchanged at 3.25%, signalling a cautious approach as eurozone inflation drifts toward its 2% target.",
#       "source": "Reuters"
#     }
#   ]
# }"""

# today = date.today().strftime("%d %B %Y")
# user_request = f"""Today's date is {today}. Generate 15 realistic news stories appropriate for this date.

# STRICT CATEGORY RULES for the 10 India articles:
# - EXACTLY 1 must have category "Defence" (Indian Army / Navy / Air Force / DRDO / defence procurement / border security)
# - The remaining 9 must cover a mix of: Politics, Technology, Economy, Sports, Science, Culture
# - For Sports: only include cricket if an actual ongoing series or recent match (within the last week as of {today}) is relevant; otherwise pick another sport (hockey, athletics, chess, kabaddi, etc.)

# STRICT RULES for the 5 Global articles:
# - Cover a mix of: Geopolitics, Technology, Economy, Climate, Science

# GENERAL RULES:
# - Do NOT invent specific match scores, election results, or event outcomes that may not have happened yet as of {today}
# - Keep stories plausible and consistent with the world as of {today}
# - Each article: id (1-15), region ("India" or "Global"), category, title (concise, <100 chars),
#   summary (2-3 sentences, factual tone, <300 chars), source (plausible publisher name)

# Return ONLY the JSON object. No text before or after."""

# messages = [
#     {"role": "system", "content": NEWS_SYSTEM},
#     {"role": "user", "content": NEWS_FEWSHOT_USER},
#     {"role": "assistant", "content": NEWS_FEWSHOT_ASSISTANT},
#     {"role": "user", "content": user_request},
# ]

# print("=== Sending request to Groq... ===\n")
# try:
#     resp = client.chat.completions.create(
#         model=MODEL,
#         messages=messages,
#         temperature=0.7,
#         max_tokens=3000,
#         response_format={"type": "json_object"},
#     )
#     raw = resp.choices[0].message.content
#     print("=== RAW RESPONSE ===")
#     print(repr(raw[:500]))  # first 500 chars
#     print("\n=== ATTEMPTING json.loads directly ===")
#     try:
#         data = json.loads(raw)
#         articles = data.get("articles", [])
#         print(f"SUCCESS — got {len(articles)} articles")
#         print("First article:", json.dumps(articles[0], indent=2) if articles else "NONE")
#     except Exception as e:
#         print(f"json.loads FAILED: {e}")
#         print("\n=== ATTEMPTING regex extraction ===")
#         text = raw.strip()
#         text = re.sub(r"^```(?:json)?\s*", "", text)
#         text = re.sub(r"\s*```$", "", text)
#         match = re.search(r"\{.*\}", text, re.DOTALL)
#         if match:
#             try:
#                 data = json.loads(match.group(0))
#                 print(f"Regex extraction SUCCESS — got {len(data.get('articles', []))} articles")
#             except Exception as e2:
#                 print(f"Regex extraction also FAILED: {e2}")
#                 print("Matched text snippet:", match.group(0)[:300])
#         else:
#             print("No JSON object found at all in response")

# except Exception as e:
#     print(f"API CALL FAILED: {type(e).__name__}: {e}")