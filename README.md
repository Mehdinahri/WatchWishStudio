# WatchWish Studio — Tableau de Bord d'Intelligence Cinématographique

WatchWish Studio est un tableau de bord d'intelligence d'affaires haute fidélité pour l'industrie cinématographique. Il combine des données réelles de **MovieLens 100k** et **TMDB** avec un **Simulateur de Studio** alimenté par l'IA pour prédire la viabilité du marché et le ROI financier.

## Fonctionnalités
- **KPI en temps réel** : Suivez le box-office total, le ROI moyen et les notes de la communauté.
- **Analyses interactives** : Visualisez le ROI par rapport au budget de production par genre avec Chart.js.
- **Simulateur de Studio** : Pitchez une idée de film (texte libre) et obtenez une analyse IA utilisant la similarité TF-IDF.
- **Intelligence Cinématographique** : Explorez des statistiques détaillées (budgets, affiches, synopsis) dans des fenêtres modales haute fidélité.
- **Interface Glassmorphism** : Design mode sombre élégant avec des accents néon et des micro-animations.

## Stack Technique
- **Frontend** : HTML5, CSS3, JavaScript (ES6+), Chart.js, Lucide Icons.
- **Backend** : Python 3.12, Flask, Scikit-learn, Pandas, Requests.
- **Données** : MovieLens 100k (LensRes), TMDB API.

## Configuration & Installation

### 1. Prérequis : Clé API TMDB
Le projet utilise l'API TMDB pour récupérer les affiches, les budgets et les revenus. Assurez-vous d'avoir une clé API.
Clé actuellement utilisée : `5397e620fd3a7e92001e39c5bd3367ab` (intégrée dans `data_loader.py`).

### 2. Configuration du Backend
```bash
cd backend
python -m venv venv
# Windows :
venv\Scripts\activate
# Linux/Mac :
source venv/bin/activate

pip install -r requirements.txt
python api.py
```
*Note : La première exécution prend environ 10-15 minutes pour télécharger MovieLens et enrichir ~1 600 films via TMDB. Les résultats sont mis en cache dans `backend/data/movies_enriched.csv` après la première exécution.*

### 3. Configuration du Frontend
Hébergez simplement le répertoire racine via un serveur local (ex: extension Live Server dans VSCode ou `npx http-server`).
```bash
npx http-server ./
```
Ensuite, accédez à `http://localhost:8080`.

## Structure du Projet
- `index.html` : Interface principale.
- `app.js` : Logique frontend, rendu des graphiques et polling API.
- `style.css` : Système de design et styles glassmorphism.
- `backend/api.py` : Point d'entrée de l'API Flask.
- `backend/data_loader.py` : Gestion de l'ingestion, du nettoyage et de l'enrichissement TMDB.
- `backend/tfidf_model.py` : Moteur de similarité TF-IDF pour les pitchs de films.
