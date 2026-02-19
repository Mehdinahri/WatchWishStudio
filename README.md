# CineMatch Studio — Movie Intelligence Dashboard

CineMatch Studio is a high-fidelity business intelligence dashboard for the movie industry. It combines real-world data from **MovieLens 100k** and **TMDB** with an AI-powered **Studio Simulator** to predict market viability and financial ROI.

## Features
- **Real-Time KPIs**: Track total box office, average ROI, and community ratings.
- **Interactive Analytics**: Visualize ROI vs. Production Budget by genre with Chart.js.
- **Studio Simulator**: Pitch a movie idea (free-text) and get an AI analysis using TF-IDF similarity.
- **Movie Intelligence**: Explore detailed statistics (budgets, posters, synopses) in high-fidelity modals.
- **Glassmorphism UI**: Sleek dark mode design with neon accents and micro-animations.

## Tech Stack
- **Frontend**: Vanilla HTML5, CSS3, JavaScript (ES6+), Chart.js, Lucide Icons.
- **Backend**: Python 3.12, Flask, Scikit-learn, Pandas, Requests.
- **Data**: MovieLens 100k (LensRes), TMDB API.

## Setup & Installation

### 1. Prerequisite: TMDB API Key
The project uses the TMDB API to fetch movie posters, budgets, and revenue. Ensure you have an API key.
Currently used key: `5397e620fd3a7e92001e39c5bd3367ab` (baked into `data_loader.py`).

### 2. Backend Setup
```bash
cd backend
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

pip install -r requirements.txt
python api.py
```
*Note: The first run takes ~10-15 minutes to download MovieLens and enrich ~1,600 movies from TMDB. Results are cached in `backend/data/movies_enriched.csv` after the first run.*

### 3. Frontend Setup
Simply host the root directory using any local server (e.g., Live Server in VSCode or `npx http-server`).
```bash
npx http-server ./
```
Then navigate to `http://localhost:8080` (or the port specified).

## Project Structure
- `index.html`: Main dashboard UI.
- `app.js`: Frontend logic, chart rendering, and API polling.
- `style.css`: Design system and glassmorphism styling.
- `backend/api.py`: Flask API entry point.
- `backend/data_loader.py`: Handles data ingestion, cleaning, and TMDB enrichment.
- `backend/tfidf_model.py`: TF-IDF similarity engine for movie pitches.
