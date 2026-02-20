"""
data_loader.py — MovieLens 100k + TMDB data fetcher/enricher
Downloads ML-100k, enriches each movie with TMDB data, caches result.
"""

import os
import io
import time
import zipfile
import logging
import requests
import pandas as pd
import numpy as np

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger(__name__)

# ── Config ──────────────────────────────────────────────────────────────────
TMDB_API_KEY  = "5397e620fd3a7e92001e39c5bd3367ab"
TMDB_BASE_URL = "https://api.themoviedb.org/3"
TMDB_IMG_BASE = "https://image.tmdb.org/t/p/w500"

ML100K_URL    = "https://files.grouplens.org/datasets/movielens/ml-100k.zip"

DATA_DIR      = os.path.join(os.path.dirname(__file__), "data")
ENRICHED_PATH = os.path.join(DATA_DIR, "movies_enriched.csv")

# MovieLens genre column order
ML_GENRE_COLS = [
    "unknown","Action","Adventure","Animation","Children","Comedy",
    "Crime","Documentary","Drama","Fantasy","Film-Noir","Horror",
    "Musical","Mystery","Romance","Sci-Fi","Thriller","War","Western"
]

# ── Download & parse MovieLens 100k ─────────────────────────────────────────
def _load_movielens_raw() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (movies_df, ratings_df) from MovieLens 100k."""
    os.makedirs(DATA_DIR, exist_ok=True)
    zip_path = os.path.join(DATA_DIR, "ml-100k.zip")

    if not os.path.exists(zip_path):
        log.info("Downloading MovieLens 100k …")
        r = requests.get(ML100K_URL, timeout=60)
        r.raise_for_status()
        with open(zip_path, "wb") as f:
            f.write(r.content)
        log.info("Download complete.")

    with zipfile.ZipFile(zip_path) as z:
        # Movies: u.item
        with z.open("ml-100k/u.item") as f:
            movies = pd.read_csv(
                f, sep="|", encoding="latin-1", header=None,
                names=["movie_id","title","release_date","video_release_date",
                       "imdb_url"] + ML_GENRE_COLS
            )
        # Ratings: u.data
        with z.open("ml-100k/u.data") as f:
            ratings = pd.read_csv(
                f, sep="\t", header=None,
                names=["user_id","movie_id","rating","timestamp"]
            )

    # Build genre list string per movie
    movies["genres"] = movies[ML_GENRE_COLS].apply(
        lambda row: "|".join([g for g, v in zip(ML_GENRE_COLS, row) if v == 1]),
        axis=1
    )
    # Extract year from title e.g. "Toy Story (1995)"
    movies["year"] = movies["title"].str.extract(r"\((\d{4})\)").astype(float)

    return movies[["movie_id","title","year","genres"]], ratings


# ── TMDB helpers ─────────────────────────────────────────────────────────────
def _tmdb_search(title: str, year: float) -> dict | None:
    """Search TMDB for a movie by title (+year). Returns first result or None."""
    params = {"api_key": TMDB_API_KEY, "query": title, "language": "en-US"}
    if not np.isnan(year):
        params["year"] = int(year)
    try:
        r = requests.get(f"{TMDB_BASE_URL}/search/movie", params=params, timeout=10)
        r.raise_for_status()
        results = r.json().get("results", [])
        return results[0] if results else None
    except Exception as e:
        log.warning(f"TMDB search error for '{title}': {e}")
        return None


def _tmdb_details(tmdb_id: int) -> dict:
    """Fetch full movie details from TMDB by movie ID."""
    try:
        r = requests.get(
            f"{TMDB_BASE_URL}/movie/{tmdb_id}",
            params={"api_key": TMDB_API_KEY, "language": "en-US"},
            timeout=10
        )
        r.raise_for_status()
        return r.json()
    except Exception as e:
        log.warning(f"TMDB details error for id={tmdb_id}: {e}")
        return {}


# ── Enrichment pipeline ───────────────────────────────────────────────────────
def _enrich_with_tmdb(movies: pd.DataFrame) -> pd.DataFrame:
    """Add TMDB data (budget, revenue, overview, poster, vote_average) to movies."""
    records = []
    total = len(movies)
    log.info(f"Enriching {total} movies with TMDB …")

    for idx, row in movies.iterrows():
        # Clean title for search (remove year suffix)
        clean_title = str(row["title"]).strip()
        clean_title = clean_title[:clean_title.rfind("(")-1].strip() if "(" in clean_title else clean_title

        result = _tmdb_search(clean_title, row["year"])
        record = {
            "movie_id":   row["movie_id"],
            "title":      row["title"],
            "year":       row["year"],
            "ml_genres":  row["genres"],
            "tmdb_id":    None,
            "overview":   "",
            "budget":     0,
            "revenue":    0,
            "vote_average": 0.0,
            "popularity": 0.0,
            "poster_path": "",
            "tmdb_genres": ""
        }

        if result:
            tmdb_id = result.get("id")
            record["tmdb_id"] = tmdb_id
            record["overview"] = result.get("overview", "")
            record["vote_average"] = result.get("vote_average", 0)
            record["popularity"] = result.get("popularity", 0)
            record["poster_path"] = TMDB_IMG_BASE + result["poster_path"] if result.get("poster_path") else ""

            # Full details for budget/revenue
            details = _tmdb_details(tmdb_id)
            record["budget"]  = details.get("budget", 0) or 0
            record["revenue"] = details.get("revenue", 0) or 0
            record["tmdb_genres"] = "|".join(
                [g["name"] for g in details.get("genres", [])]
            )

        records.append(record)

        if (idx + 1) % 50 == 0:
            log.info(f"  Progress: {idx+1}/{total}")
            time.sleep(0.3)   # avoid TMDB rate limit (40 req/10s)
        else:
            time.sleep(0.07)  # gentle pacing

    df = pd.DataFrame(records)

    # ── CLEANING: De-duplication ──
    # If multiple ML movies map to the same TMDB ID, keep the first one
    initial_len = len(df)
    df = df.drop_duplicates(subset=["tmdb_id"], keep="first")
    df = df[df["tmdb_id"].notna()] # also drop ones we couldn't find
    log.info(f"Cleaned data: {initial_len} -> {len(df)} movies (removed duplicates and unfound)")

    return df


# ── Rating stats ─────────────────────────────────────────────────────────────
def _compute_rating_stats(movies_en: pd.DataFrame, ratings: pd.DataFrame) -> pd.DataFrame:
    """Merge average ML rating and rating count into enriched movies df."""
    stats = ratings.groupby("movie_id").agg(
        ml_rating=("rating", "mean"),
        rating_count=("rating", "count")
    ).reset_index()
    return movies_en.merge(stats, on="movie_id", how="left")


# ── Main public loader ────────────────────────────────────────────────────────
def load_data(force_refresh: bool = False) -> pd.DataFrame:
    """
    Load movie data from the new films20m.csv dataset.
    Maps columns to the expected internal schema.
    """
    FILMS_PATH = os.path.join(DATA_DIR, "films20m.csv")
    
    if not os.path.exists(FILMS_PATH):
        log.error(f"New dataset not found at {FILMS_PATH}. Falling back to old cache if exists.")
        if os.path.exists(ENRICHED_PATH):
            return pd.read_csv(ENRICHED_PATH)
        raise FileNotFoundError(f"Missing {FILMS_PATH}")

    log.info(f"Loading expanded dataset from {FILMS_PATH} …")
    df_raw = pd.read_csv(FILMS_PATH)
    
    # Map films20m.csv columns to internal schema
    # films20m: movieId,title,genres,imdbId,tmdbId,description,poster_url,note_tmdb,budget,revenue,popularity,roi,release_date
    df = pd.DataFrame()
    df["movie_id"]    = df_raw["movieId"]
    df["title"]       = df_raw["title"]
    df["tmdb_id"]     = df_raw["tmdbId"]
    df["overview"]    = df_raw["description"].fillna("")
    df["budget"]      = df_raw["budget"].fillna(0)
    df["revenue"]     = df_raw["revenue"].fillna(0)
    df["vote_average"] = df_raw["note_tmdb"].fillna(0)
    df["popularity"]  = df_raw["popularity"].fillna(0)
    df["poster_path"] = df_raw["poster_url"].fillna("")
    df["tmdb_genres"] = df_raw["genres"].fillna("")
    df["ml_genres"]   = df_raw["genres"].fillna("") # fallback
    
    # Extract year from release_date (YYYY-MM-DD) or fallback to title extraction
    def _get_year(row):
        try:
            if pd.notna(row["release_date"]):
                return float(str(row["release_date"])[:4])
        except: pass
        # Fallback to title: "Toy Story (1995)"
        import re
        match = re.search(r"\((\d{4})\)", str(row["title"]))
        return float(match.group(1)) if match else np.nan

    df["year"] = df_raw.apply(_get_year, axis=1)
    
    # Add dummy ml_rating/rating_count if needed for compatibility
    df["ml_rating"] = df["vote_average"]
    df["rating_count"] = 100 # placeholder
    
    log.info(f"Loaded {len(df)} movies from expanded dataset.")
    return df


# ── Genre-level aggregation ───────────────────────────────────────────────────
def genre_stats(df: pd.DataFrame) -> list[dict]:
    """
    Compute per-genre avg budget, revenue, ROI, rating.
    Only considers movies with known TMDB budget+revenue (>0).
    """
    rows = []
    # Explode genres (use tmdb_genres when available, else ml_genres)
    tmp = df.copy()
    tmp["genre_source"] = tmp["tmdb_genres"].fillna("").apply(
        lambda x: x if x else ""
    )
    tmp["genre_source"] = tmp.apply(
        lambda r: r["tmdb_genres"] if r["tmdb_genres"] else r["ml_genres"], axis=1
    )
    tmp = tmp.assign(genre=tmp["genre_source"].str.split("|")).explode("genre")
    tmp["genre"] = tmp["genre"].str.strip()
    tmp = tmp[tmp["genre"].notna() & (tmp["genre"] != "") & (tmp["genre"] != "unknown")]

    # ── CLEANING: Financial Refinement ──
    # Treat 0 as NaN so it doesn't skew averages
    tmp["budget"] = tmp["budget"].replace(0, np.nan)
    tmp["revenue"] = tmp["revenue"].replace(0, np.nan)
    
    # Financials for ROI: Must have BOTH budget and revenue
    has_financials = tmp[tmp["budget"].notna() & tmp["revenue"].notna()].copy()
    has_financials["roi"] = has_financials["revenue"] / has_financials["budget"]
    
    # Remove extreme outliers (e.g. ROI > 200x) that usually indicate bad data/placeholders
    has_financials = has_financials[has_financials["roi"] < 200]

    for genre, grp in has_financials.groupby("genre"):
        if len(grp) < 3:
            continue
        rows.append({
            "genre":      genre,
            "count":      int(len(grp)),
            "avg_budget": round(grp["budget"].mean() / 1e6, 1),      # $M
            "avg_revenue": round(grp["revenue"].mean() / 1e6, 1),    # $M
            "avg_roi":    round(grp["roi"].mean(), 2),
            "avg_rating": round(grp["vote_average"].mean(), 2),
            "avg_ml_rating": round(grp["ml_rating"].mean(), 2) if "ml_rating" in grp else None,
        })

    return sorted(rows, key=lambda x: x["avg_roi"], reverse=True)


# ── KPI computation ───────────────────────────────────────────────────────────
def compute_kpis(df: pd.DataFrame) -> dict:
    # Treat 0 as NaN for valid averaging
    clean_df = df.copy()
    clean_df["budget"] = clean_df["budget"].replace(0, np.nan)
    clean_df["revenue"] = clean_df["revenue"].replace(0, np.nan)

    with_fin = clean_df[clean_df["budget"].notna() & clean_df["revenue"].notna()].copy()
    with_fin["roi"] = with_fin["revenue"] / with_fin["budget"]
    with_fin = with_fin[with_fin["roi"] < 200] # remove outliers

    total_revenue_b = round(clean_df["revenue"].sum() / 1e9, 1)
    avg_roi = round(with_fin["roi"].mean(), 1) if len(with_fin) else 0
    avg_rating = round(clean_df["vote_average"].replace(0, np.nan).mean(), 1)
    total_movies = int(clean_df["movie_id"].nunique())

    return {
        "total_movies":    total_movies,
        "total_revenue_b": total_revenue_b,
        "avg_roi":         avg_roi,
        "avg_rating":      avg_rating,
    }
