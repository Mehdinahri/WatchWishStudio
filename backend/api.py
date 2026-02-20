"""
api.py — WatchWish Studio Flask REST API
Serves KPIs, genre stats, top movies, and pitch simulation endpoints.
"""

import os
import logging
from flask import Flask, jsonify, request
from flask_cors import CORS

from data_loader import load_data, genre_stats, compute_kpis
from tfidf_model import WatchWishTFIDF

# ── Setup ─────────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)  # allow frontend on any port to call us

# ── Startup: load data + train model ─────────────────────────────────────────
log.info("=" * 60)
log.info("WatchWish Studio — Backend Startup")
log.info("=" * 60)

df = load_data()               # loads from cache or downloads + enriches
model = WatchWishTFIDF()
model.train(df)

_genre_stats = genre_stats(df)
_kpis        = compute_kpis(df)

log.info(f"Ready. {len(df)} movies loaded, {len(_genre_stats)} genres with financials.")

# ── Helper ─────────────────────────────────────────────────────────────────────
def _success(data):
    return jsonify({"status": "ok", "data": data})

def _error(msg, code=400):
    return jsonify({"status": "error", "message": msg}), code

# ── Routes ─────────────────────────────────────────────────────────────────────

@app.route("/api/kpis", methods=["GET"])
def api_kpis():
    """Return dashboard-level KPI numbers."""
    return _success(_kpis)


@app.route("/api/stats", methods=["GET"])
def api_stats():
    """Return per-genre stats for chart rendering."""
    return _success(_genre_stats)


@app.route("/api/movies/top", methods=["GET"])
def api_top_movies():
    """
    Return top movies by ROI.
    ?limit=20&genre=Sci-Fi
    """
    limit = min(int(request.args.get("limit", 20)), 100)
    genre = request.args.get("genre", "").strip()
    
    tmp = df[(df["budget"] > 0) & (df["revenue"] > 0)].copy()
    
    if genre:
        # Simple case-insensitive match in genres string
        tmp = tmp[tmp["tmdb_genres"].str.contains(genre, case=False, na=False) | 
                  tmp["ml_genres"].str.contains(genre, case=False, na=False)]
        limit = min(limit, 50) # allow more for genre deep dive if needed

    tmp["roi"] = tmp["revenue"] / tmp["budget"]
    top = tmp.nlargest(limit, "roi")

    result = []
    for _, row in top.iterrows():
        result.append({
            "title":       row["title"],
            "year":        int(row["year"]) if row["year"] == row["year"] else None,
            "genres":      str(row.get("tmdb_genres") or row.get("ml_genres", "")),
            "budget_m":    round(row["budget"] / 1e6, 1),
            "revenue_m":   round(row["revenue"] / 1e6, 1),
            "roi":         round(row["roi"], 1),
            "vote_average": round(float(row.get("vote_average", 0)), 1),
            "overview":    str(row.get("overview", "")),
            "poster":      str(row.get("poster_path", "")),
        })

    return _success(result)


@app.route("/api/simulate", methods=["POST"])
def api_simulate():
    """
    Analyze a movie pitch with TF-IDF.
    Body: { "pitch": "...", "genre": "Sci-Fi", "budget_tier": "mid" }
    """
    body = request.get_json(silent=True) or {}
    pitch = str(body.get("pitch", "")).strip()

    if not pitch or len(pitch) < 10:
        return _error("Le pitch doit contenir au moins 10 caractères.")

    try:
        result = model.analyze_pitch(pitch, top_k=8)
        # If user overrode genre, respect it
        if body.get("genre"):
            result["predicted_genre"] = body["genre"]
        return _success(result)
    except Exception as e:
        log.exception("Simulation error")
        return _error(str(e), 500)


@app.route("/api/movies/search", methods=["GET"])
def api_search():
    """Quick movie search. ?q=... returns up to 10 matches."""
    q = request.args.get("q", "").strip().lower()
    if len(q) < 2:
        return _success([])
    matches = df[df["title"].str.lower().str.contains(q, na=False)].head(10)
    return _success([{
        "title":  row["title"],
        "year":   int(row["year"]) if row["year"] == row["year"] else None,
        "genres": str(row.get("tmdb_genres") or row.get("ml_genres", "")),
        "poster": str(row.get("poster_path", "")),
        "rating": round(float(row.get("vote_average", 0)), 1),
    } for _, row in matches.iterrows()])


@app.route("/api/health", methods=["GET"])
def api_health():
    return _success({
        "movies": len(df),
        "tfidf_trained": model._trained,
        "genres_with_financials": len(_genre_stats)
    })


# ── Run ────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    log.info("Starting Flask on http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)
