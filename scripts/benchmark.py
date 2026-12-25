"""Reproduce the live-ranker benchmark without connecting to an external service."""
import argparse
import csv
import json
import os
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.update(DATABASE_URL='sqlite:///:memory:', SECRET_KEY='offline-benchmark',
                  PYTHON_DOTENV_DISABLED='1', TMDB_API_KEY='', OMDB_API_KEY='')

from scripts.prepare_movielens import prepare
from scripts.build_similarity import app, db, MovieCache, publish, read_movielens
from services.recs import rank_profile


def benchmark():
    folder = ROOT / 'data/ml-latest-small'
    with (folder / 'links.csv').open(encoding='utf8') as f:
        tmdb = {r['movieId']: int(r['tmdbId']) for r in csv.DictReader(f) if r['tmdbId']}
    with (folder / 'movies.csv').open(encoding='utf8') as f:
        movies = sorted(csv.DictReader(f), key=lambda r: int(r['movieId']))
    catalog = [MovieCache(movie_id=r['movieId'], tmdb_id=tmdb[r['movieId']], title=r['title'],
                          genres=r['genres'].replace('|', ',')) for r in movies if r['movieId'] in tmdb][:600]
    db.session.add_all(catalog)
    db.session.commit()
    catalog.sort(key=lambda r: r.movie_id)
    by_id = {r.movie_id: r for r in catalog}
    triples = read_movielens(folder, {r.tmdb_id: r.movie_id for r in catalog})
    histories = defaultdict(list)
    for user, movie, rating in triples:
        histories[user].append(SimpleNamespace(movie_id=movie, rating=rating, movie_title=by_id[movie].title,
                                              genres=by_id[movie].genres))
    rng = random.Random(7)
    users = sorted(histories)
    rng.shuffle(users)
    hits = baseline_hits = tested = displayed = fresh = 0
    shown = set()
    for fold in range(5):
        held_users = set(users[fold::5])
        train = [t for t in triples if t[0] not in held_users]
        publish(catalog, train, [])
        counts = Counter(m for _, m, _ in train)
        popular = sorted(by_id, key=lambda m: (-counts[m], m))
        for user in sorted(held_users):
            liked = [r for r in histories[user] if r.rating >= 8]
            if not liked:
                continue
            hidden = rng.choice(liked)
            profile = [r for r in histories[user] if r.movie_id != hidden.movie_id]
            seen = {r.movie_id for r in profile}
            cards = rank_profile(profile, 10)
            ids = [c['id'] for c in cards]
            hits += hidden.movie_id in ids
            baseline_hits += hidden.movie_id in [m for m in popular if m not in seen][:10]
            tested += 1
            displayed += len(cards)
            fresh += sum(bool(c.get('content_only')) for c in cards)
            shown.update(ids)
    return dict(seed=7, folds=5, catalog=len(catalog), users_tested=tested, live_hits=hits,
                popularity_hits=baseline_hits, live_hitrate_at_10=hits/tested,
                popularity_hitrate_at_10=baseline_hits/tested, unique_recommended=len(shown),
                catalog_coverage=len(shown)/len(catalog), displayed=displayed,
                content_only_slots=fresh, content_only_share=fresh/displayed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    prepare()
    with app.app_context():
        result = json.dumps(benchmark(), indent=2) + '\n'
    print(result)
    if args.output:
        args.output.write_text(result, encoding='utf8')
