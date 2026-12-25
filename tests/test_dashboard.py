from test_smoke import appmod, client, db
from models import MovieCache, MovieRating, Watchlist
from services import providers


def test_personal_pages_keep_full_totals(client):
    with appmod.app.app_context():
        for i in range(25):
            fields = dict(user_id=1, movie_id=str(i), movie_title=f'Title {i}')
            db.session.add(MovieRating(**fields, rating=8, review='Yes' if i == 0 else ''))
            db.session.add(Watchlist(**fields))
        db.session.commit()
    page = client.get('/?rating_page=2&watch_page=2').get_data(as_text=True)
    assert page.count('Page 2 of 2') == 2
    assert '<b>25</b><span>Movies Rated' in page and '<b>1</b><span>Reviews' in page
    assert '<b>4.0</b><span>Avg. Rating' in page
    for view in ('ratings', 'watchlist'):
        section = page.split(f'data-refresh="{view}"')[1].split('</section>')[0]
        assert 'Title 0' in section and 'Title 1' not in section


def test_multiple_countries_share_one_provider_request(client, monkeypatch):
    calls = []
    def response(path):
        calls.append(path)
        return {'results': {'IN': {'link': 'india'}, 'US': {'link': 'us'}}}
    monkeypatch.setattr(providers, '_tmdb', response)
    with appmod.app.app_context():
        row = MovieCache(movie_id='cached', title='Cached', tmdb_id=1)
        db.session.add(row)
        db.session.commit()
        for country, expected in [('IN', 'india'), ('US', 'us'), ('NZ', None)]:
            cache = providers._cached_rows(['cached'], country)
            assert providers._fetch_country(row, country, cache).get('link') == expected
        assert len(calls) == 1


def test_demoted_session_cannot_manage_users(client):
    with appmod.app.app_context():
        target = appmod.User(username='target', email='target@example.org', password='fixture')
        db.session.add(target)
        db.session.commit()
        uid = target.id
    with client.session_transaction() as session:
        session['is_admin'] = True  # stale session after demotion
    assert client.get('/admin').status_code == 302
    assert client.post(f'/admin/toggle_admin/{uid}').status_code == 302
    assert client.post(f'/admin/delete_user/{uid}').status_code == 302
    with appmod.app.app_context():
        assert db.session.get(appmod.User, uid).is_admin is False
