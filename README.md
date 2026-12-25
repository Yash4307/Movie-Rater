# MovieRater

A full-stack movie discovery and rating app: search any movie, see where to stream it, rate and review it, and get recommendations from a hybrid recommender that is evaluated offline.

**Live demo:** https://movie-rater-3y6w.onrender.com/ ·  **Stack:** Flask, SQLAlchemy, MySQL-compatible database (TiDB Cloud), scikit-learn, vanilla JS

<!-- Add screenshots to docs/screenshots/ and link them here: login, dashboard, movie dialog, discover, admin. -->

## Features

- **Accounts:** register / log in with email or username, "remember me", per-account light/dark theme, delete-your-account, admin role with a dashboard (stats, activity, rating distribution, user management).
- **Search and movie details:** live search (TMDB), poster, cast, trailer link, IMDb / Rotten Tomatoes scores (OMDb), community rating.
- **Where to watch:** per-country streaming availability (TMDB / JustWatch data) with free options first, links to each platform, and a watchlist helper that finds the fewest subscriptions covering your list. Prices are deliberately not shown: plan tiers change often and the data doesn't say which plan includes a title.
- **Ratings and reviews:** 5-star ratings, written reviews with a sentiment label (VADER), likes, community feed, public profiles.
- **Discover:** filter by genre, year, platform and "free to watch".
- **Recommendations:** "For You" and "You might also like" from a hybrid recommender (below).

## How the recommender works

Trained offline (`scripts/train.py`), stored in the database, and only *read* by the web app, so the free web server never trains anything or imports scikit-learn.

- **Content model:** TF-IDF over genres, keywords, director/cast and plot, compared with cosine similarity. Works for every movie, including new releases.
- **Collaborative model:** "people who rated both movies 4+ stars" item-item similarity, learned from your users' ratings plus the MovieLens `ml-latest-small` dataset (so it works before the site has many users).
- **Blend:** collaborative-heavy for personal recommendations (30% content / 70% co-liked). Movies with no collaborative data (new releases, regional films) are ranked by content and slotted in every third place so they are not buried. "Movies like this one" leads with content (70/30) so it looks like the movie.
- **New accounts:** The starter list orders catalog movies by the number of four-star-or-higher MovieLens ratings. Cards label this source explicitly. If that list runs out, the app fills from catalog popularity. Community counts, reviews, and user statistics come exclusively from registered accounts.

## Architecture

The browser calls Flask on Render. Dashboard reads use TiDB aggregates and pages of 24 ratings or watchlist entries. Streaming availability comes from TMDB/JustWatch and is cached once per movie for 24 hours across regions. The watchlist planner bulk-loads cached entries. The web process uses a four-connection pool with a bounded wait, connection recycling and a liveness check on checkout.

The scheduled GitHub Actions job verifies the pinned MovieLens ZIP, seeds TMDB metadata, and computes similarities in blocks of 128 movies. It retains up to 20 neighbours per movie and source. Both link sets and the MovieLens starter counts are published in one TiDB transaction. An unusable dataset, empty model or failed write leaves the previous recommendations available.

## Reproduce the live ranking benchmark

From the repository root, use Python 3.11 and the pinned training dependencies.

```shell
python -m pip install -r requirements-ml.txt
python scripts/benchmark.py --output benchmark-results.json
```

The script verifies the vendored archive and builds an isolated in-memory SQLite catalog from the first 600 MovieLens movies with TMDB IDs, ordered by numeric MovieLens ID. It uses only public titles, genres and ratings. Five user-disjoint folds and seed 7 determine the split and the single hidden liked movie per eligible user. The live ranking function and the training-fold popularity baseline both choose from all unseen catalog movies. Popularity orders by training rating count. The live ranker uses the same interleaving and fallback rules as the dashboard.

| Metric | Result |
|---|---:|
| Live HitRate@10 | 44.47% (221/497 users) |
| Popularity HitRate@10 | 45.07% (224/497 users) |
| Catalog coverage | 49.50% (297/600 movies) |
| Content-only picks among displayed cards | 30.18% (1,500/4,970 slots) |

Popularity recovered three more held-out movies on this catalog. The fixed subset emphasizes earlier MovieLens titles and has much less metadata than the deployed TMDB catalog. These measurements describe offline MovieLens users. Production app accounts and ratings never enter the benchmark. [Machine-readable results](benchmark-results.json)

## Tech stack

Flask 3 · SQLAlchemy 2 · Alembic (Flask-Migrate) · PyMySQL · gunicorn · WhiteNoise · vanilla JavaScript · scikit-learn / SciPy (offline training only) · VADER sentiment · pytest · GitHub Actions · Render · TiDB Cloud (MySQL-compatible) · SQLite for local development.

## Project structure

```
app.py               routes, auth, API, startup (applies migrations)
models.py            database models
security.py          rate limiting, security headers, database TLS options
services/            movies.py (TMDB/OMDb + cache), providers.py (where to watch),
                     recs.py (recommendations), sentiment.py
scripts/             train.py, build_similarity.py, evaluate.py, seed_catalog.py
migrations/          Alembic migrations (see MIGRATIONS.md)
templates/, static/  UI (no build step)
tests/               pytest suite
```

## Run locally (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env        # then fill in SECRET_KEY and the API keys
python app.py                 # http://localhost:5001  (SQLite by default)
```

Tests: `python -m pip install -r requirements-ml.txt pytest` then `python -m pytest -q`.

### Configuration (environment variables)

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | required; signs sessions |
| `DATABASE_URL` | `sqlite:///local_test.db` or `mysql://USER:PASSWORD@HOST:4000/DBNAME` (URL-encode special characters in the password) |
| `TMDB_API_KEY` | movie data, trending, discover, streaming availability (free key at themoviedb.org) |
| `OMDB_API_KEY` | optional: IMDb / Rotten Tomatoes scores |
| `APP_NAME` | brand name (default `MovieRater`) |
| `DB_SSL_CA`, `DB_SSL_VERIFY`, `DB_SSL` | database TLS: verified against public CAs by default; custom CA file; `DB_SSL_VERIFY=0` encrypted but unverified; `DB_SSL=0` no TLS (local only) |
| `HEALTHCHECK_TOKEN` | optional: lets an uptime pinger use `/healthz?db=1&token=...` to keep the database awake |

## Train the recommender

```powershell
python -m pip install -r requirements-ml.txt
python scripts/prepare_movielens.py
python scripts/train.py --seed --seed-pages 25 --movielens data/ml-latest-small --evaluate
```

The vendored [MovieLens Small archive](https://files.grouplens.org/datasets/movielens/ml-latest-small.zip) is distributed under the [GroupLens usage license and citation](vendor/movielens/README.txt). Preparation verifies its SHA-256 checksum and CSV files. Training requires MovieLens overlap and commits both nonempty similarity sets together.

It writes to whatever `DATABASE_URL` points at, so run it against the database the deployed site uses. A scheduled GitHub Actions job (`.github/workflows/rebuild-recs.yml`) can do this weekly; it needs the repository secrets `DATABASE_URL`, `TMDB_API_KEY`, `OMDB_API_KEY` and `SECRET_KEY`.

## Deploy (Render + TiDB Cloud)

- **Build command:** `pip install -r requirements.txt`
- **Start command:** `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 60`
- **Environment:** `PYTHON_VERSION=3.11.9`, `SECRET_KEY` (generate with `python -c "import secrets; print(secrets.token_hex(32))"`), `DATABASE_URL`, `TMDB_API_KEY`, `OMDB_API_KEY`, `APP_NAME`.
- The app applies database migrations automatically on start, so no shell is needed. Free instances sleep when idle, so the first request after a quiet period is slow.

## Security

CSRF protection on every state-changing request, salted password hashes, login / sign-up / search rate limiting, strict Content-Security-Policy and other security headers, request-size limit, verified database TLS, role checks re-validated on every request, ORM-only queries, escaped output. Dependencies are audited in CI (`pip-audit`).

## Data sources and credits

- This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability data is provided by JustWatch. Ratings from OMDb.
- Recommendation training uses the MovieLens dataset (not included in this repository; downloaded separately under its licence): F. Maxwell Harper and Joseph A. Konstan. 2015. *The MovieLens Datasets: History and Context.* ACM Transactions on Interactive Intelligent Systems 5(4), Article 19. https://doi.org/10.1145/2827872

## License

See [LICENSE](LICENSE).
