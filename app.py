"""
app.py
------
Flask routes are kept thin: all heavy lifting is in groq_client + database.
Session stores the 15 news articles so the quiz tests the same context.
"""
import os
import uuid
from flask import (
    Flask, render_template, request, redirect, url_for, session, flash
)
from flask_session import Session
from dotenv import load_dotenv

import groq_client
import database
from news_fetcher import fetch_real_news

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET", "dev-secret-change-me")
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_TYPE"] = "filesystem"
app.config["SESSION_FILE_DIR"] = ".flask_session"
Session(app)

database.init_db()


# ------------------------------------------------------------------
# Dashboard
# ------------------------------------------------------------------
@app.route("/")
def index():
    # Refresh news only when missing or user asked for refresh
    if "articles" not in session or request.args.get("refresh") == "1":
        articles = fetch_real_news()
        if not articles:
            articles = groq_client._fallback_news()
        session["articles"] = articles
        session["news_id"] = str(uuid.uuid4())
        session.pop("quiz", None)  # invalidate stale quiz

    articles = session["articles"]
    india = [a for a in articles if a.get("region") == "India"]
    global_ = [a for a in articles if a.get("region") == "Global"]
    leaderboard = database.recent_scores(5)

    return render_template(
        "index.html",
        india=india,
        global_=global_,
        leaderboard=leaderboard,
    )


# ------------------------------------------------------------------
# Quiz
# ------------------------------------------------------------------
@app.route("/quiz")
def quiz():
    articles = session.get("articles")
    if not articles:
        flash("Please load the news dashboard first.")
        return redirect(url_for("index"))

    # Always regenerate so questions are fresh each visit
    session["quiz"] = groq_client.generate_quiz(articles)

    return render_template("quiz.html", questions=session["quiz"])


@app.route("/submit", methods=["POST"])
def submit():
    quiz_data = session.get("quiz")
    if not quiz_data:
        return redirect(url_for("index"))

    username = (request.form.get("username") or "Anonymous").strip()[:32]
    breakdown = []
    score = 0

    for q in quiz_data:
        field = f"q_{q['id']}"
        raw = request.form.get(field)
        try:
            chosen = int(raw) if raw is not None else -1
        except ValueError:
            chosen = -1

        correct = q["correct_index"]
        is_correct = (chosen == correct)
        if is_correct:
            score += 1

        breakdown.append({
            "id": q["id"],
            "question": q["question"],
            "options": q["options"],
            "chosen": chosen,
            "correct": correct,
            "is_correct": is_correct,
            "explanation": q.get("explanation", ""),
        })

    total = len(quiz_data)
    pct = round((score / total) * 100, 2) if total else 0.0
    database.save_score(username, score, total)

    session["last_result"] = {
        "username": username,
        "score": score,
        "total": total,
        "percentage": pct,
        "breakdown": breakdown,
    }
    return redirect(url_for("result"))


@app.route("/result")
def result():
    data = session.get("last_result")
    if not data:
        return redirect(url_for("index"))
    return render_template("result.html", r=data)


@app.route("/new")
def new_session():
    """Hard reset — fresh news + fresh quiz."""
    session.clear()
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True, port=5000)