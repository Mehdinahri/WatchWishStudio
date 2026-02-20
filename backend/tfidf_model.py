"""
tfidf_model.py — TF-IDF pitch analyzer
Trains on movie title + genres + overview corpus.
Analyzes a free-text pitch by finding nearest neighbors.
"""

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import logging

log = logging.getLogger(__name__)

# Genre normalization: map varied genre names to canonical ones
GENRE_NORMALIZE = {
    "science fiction": "Science-fiction",
    "sci-fi":          "Science-fiction",
    "action":          "Action",
    "adventure":       "Aventure",
    "animation":       "Animation",
    "comedy":          "Comédie",
    "drama":           "Drame",
    "horror":          "Horreur",
    "thriller":        "Thriller",
    "romance":         "Romance",
    "mystery":         "Mystère",
    "crime":           "Crime",
    "documentary":     "Documentaire",
    "fantasy":         "Fantastique",
    "family":          "Animation",
    "children":        "Animation",
    "war":             "Guerre",
    "western":         "Western",
    "musical":         "Comédie musicale",
    "film-noir":       "Thriller",
}

class WatchWishTFIDF:
    """TF-IDF based movie pitch analyzer."""

    def __init__(self):
        self.vectorizer = TfidfVectorizer(
            analyzer="word",
            stop_words=["le", "la", "les", "un", "une", "des", "ce", "cette", "ces", "mon", "ton", "son", "mes", "tes", "ses", "notre", "votre", "leur", "nos", "vos", "leurs", "qui", "que", "quoi", "dont", "où", "quel", "quelle", "quels", "quelles", "et", "ou", "mais", "donc", "ni", "car", "si", "comme", "quand", "pour", "dans", "sur", "avant", "après", "avec", "sans", "sous", "par", "pour", "chez", "être", "avoir", "faire", "dire", "pouvoir", "vouloir", "devoir", "savoir", "venir", "aller", "falloir", "croire", "falloir", "homme", "femme", "enfant", "jour", "monde", "vie", "temps", "moment", "main", "oeil", "corps", "tête", "fille", "partie", "année", "petit", "grand", "beau", "nouveau", "vrai", "seul", "autre", "même", "tout", "quelque", "plus", "très", "bien", "ici", "maintenant", "toujours", "jamais", "souvent", "déjà", "encore", "peu", "trop", "beaucoup", "assez"],
            ngram_range=(1, 2),
            max_features=15000,
            sublinear_tf=True,
        )
        self.matrix = None
        self.df: pd.DataFrame = None
        self._trained = False

    # ── Build corpus ─────────────────────────────────────────────────────────
    def _build_corpus(self, df: pd.DataFrame) -> list[str]:
        """Combine title + genres + overview into one text string per movie."""
        import re
        def _row_text(row):
            title    = str(row.get("title", ""))
            genres   = str(row.get("tmdb_genres") or row.get("ml_genres", "")).replace("|", " ")
            overview = str(row.get("overview", ""))
            
            # Clean text: lowercase and remove non-alphanumeric (keep French accents)
            full_text = f"{title} {title} {genres} {overview}".lower() # repeat title for weighting
            full_text = re.sub(r"[^a-z0-9àâäéèêëïîôöùûüç\s]", "", full_text)
            return " ".join(full_text.split()) # normalize whitespace

        return df.apply(_row_text, axis=1).tolist()

    # ── Train ─────────────────────────────────────────────────────────────────
    def train(self, df: pd.DataFrame):
        """Fit TF-IDF on the full movie corpus."""
        self.df = df.reset_index(drop=True)
        corpus = self._build_corpus(df)
        log.info(f"Training TF-IDF on {len(corpus)} movies …")
        self.matrix = self.vectorizer.fit_transform(corpus)
        self._trained = True
        log.info("TF-IDF training complete.")

    # ── Analyze a pitch ───────────────────────────────────────────────────────
    def analyze_pitch(self, pitch: str, top_k: int = 8) -> dict:
        """
        Vectorize the pitch, find top-k similar movies,
        and return predictions + similar film cards.
        """
        if not self._trained:
            raise RuntimeError("Model not trained. Call train() first.")

        # Vectorize pitch
        pitch_vec = self.vectorizer.transform([pitch.lower()])
        sims = cosine_similarity(pitch_vec, self.matrix).flatten()
        top_idx = np.argsort(sims)[::-1][:top_k]
        top_sims = sims[top_idx]

        top_movies = self.df.iloc[top_idx].copy()
        top_movies["similarity"] = top_sims

        # ── Predict genre ────────────────────────────────────────────────────
        genre_votes: dict[str, float] = {}
        for _, row in top_movies.iterrows():
            genre_str = str(row.get("tmdb_genres") or row.get("ml_genres", ""))
            weight = row["similarity"]
            for g in genre_str.split("|"):
                g_norm = GENRE_NORMALIZE.get(g.strip().lower(), g.strip())
                genre_votes[g_norm] = genre_votes.get(g_norm, 0) + weight

        if genre_votes:
            predicted_genre = max(genre_votes, key=genre_votes.get)
        else:
            predicted_genre = "Drame"

        # ── Financial estimates (only from movies with real data) ─────────────
        fin = top_movies[(top_movies["budget"] > 0) & (top_movies["revenue"] > 0)].copy()

        if len(fin) > 0:
            weights = fin["similarity"].values
            budgets  = fin["budget"].values
            revenues = fin["revenue"].values
            rois     = revenues / budgets

            w_sum = weights.sum() if weights.sum() > 0 else 1
            est_budget  = float(np.average(budgets,  weights=weights) / 1e6)
            est_revenue = float(np.average(revenues, weights=weights) / 1e6)
            est_roi     = float(np.average(rois,     weights=weights))
        else:
            # Fallback from all top movies if none have financials
            est_budget  = 80.0
            est_revenue = 220.0
            est_roi     = 2.8

        # ── Audience match % ─────────────────────────────────────────────────
        if "vote_average" in top_movies.columns:
            avg_vote = top_movies["vote_average"].replace(0, np.nan).mean()
            if np.isnan(avg_vote):
                avg_vote = 6.0
        else:
            avg_vote = 6.0
        # Scale 0-10 vote_average → 50-99% audience match
        audience_match = int(np.clip(avg_vote * 9.5 + 4, 50, 99))

        # ── Viability score ──────────────────────────────────────────────────
        roi_score     = min(est_roi / 5.0, 1.0) * 40        # 40% weight
        rating_score  = (avg_vote / 10.0) * 35              # 35% weight
        sim_score     = float(top_sims.mean()) * 25         # 25% weight (confidence)
        viability     = int(np.clip(roi_score + rating_score + sim_score, 20, 97))

        # ── Risk level ───────────────────────────────────────────────────────
        if viability >= 75:
            risk = "Bas"
        elif viability >= 55:
            risk = "Moyen"
        else:
            risk = "Élevé"

        # ── Similar films cards ───────────────────────────────────────────────
        similar_films = []
        for _, row in top_movies.head(5).iterrows():
            sim_pct = int(round(row["similarity"] * 100, 0))
            budget_m  = round(row["budget"] / 1e6, 1) if row.get("budget", 0) > 0 else None
            revenue_m = round(row["revenue"] / 1e6, 1) if row.get("revenue", 0) > 0 else None
            similar_films.append({
                "title":       row["title"],
                "year":        int(row["year"]) if not pd.isna(row.get("year", float("nan"))) else None,
                "genres":      str(row.get("tmdb_genres") or row.get("ml_genres", "")),
                "similarity":  sim_pct,
                "rating":      round(float(row.get("vote_average", 0)), 1),
                "budget_m":    budget_m,
                "revenue_m":   revenue_m,
                "poster":      str(row.get("poster_path", "")),
                "overview":    str(row.get("overview", ""))[:180] + "…" if row.get("overview") else "",
            })

        return {
            "predicted_genre":  predicted_genre,
            "viability":        viability,
            "risk":             risk,
            "est_budget_m":     round(est_budget, 1),
            "est_revenue_m":    round(est_revenue, 1),
            "est_roi":          round(est_roi, 2),
            "audience_match":   audience_match,
            "similar_films":    similar_films,
        }
