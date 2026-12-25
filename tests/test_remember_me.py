"""'Remember me' behaviour: session cookie without it, 30-day cookie with it."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from test_smoke import appmod, client, db  # noqa: F401  (shared fixture: creates user 'a' / 'pw')


def login_cookie(remember):
    c = appmod.app.test_client()
    c.get('/login')
    with c.session_transaction() as s:
        tok = s['_csrf']
    data = {'identifier': 'a', 'password': 'pw', 'csrf_token': tok}
    if remember:
        data['remember'] = 'on'
    r = c.post('/login', data=data)
    assert r.status_code == 302
    raw = [h for h in r.headers.getlist('Set-Cookie') if h.startswith('session=')][-1]
    attrs = {p.strip().split('=')[0].lower(): (p.strip().split('=', 1) + [''])[1] for p in raw.split(';')}
    return attrs['session'], attrs


def test_without_remember_me_the_cookie_dies_with_the_browser(client):
    _, attrs = login_cookie(remember=False)
    assert 'expires' not in attrs and 'max-age' not in attrs           # browser-session cookie
    assert 'httponly' in attrs and attrs['samesite'] == 'Lax'


def test_with_remember_me_the_cookie_lasts_30_days_and_alone_is_enough(client):
    value, attrs = login_cookie(remember=True)
    expires = parsedate_to_datetime(attrs['expires'])
    assert timedelta(days=29, hours=23) < expires - datetime.now(timezone.utc) < timedelta(days=30, hours=1)
    assert 'httponly' in attrs and attrs['samesite'] == 'Lax'
    restarted = appmod.app.test_client()                                # "browser restart": only the persistent cookie survives
    restarted.set_cookie('session', value)
    assert restarted.get('/').status_code == 200
    assert appmod.app.test_client().get('/').status_code == 302         # without it you are sent to the login page


def test_a_remembered_login_stops_working_when_the_account_is_deleted(client):
    value, _ = login_cookie(remember=True)
    with appmod.app.app_context():
        db.session.delete(appmod.User.query.filter_by(username='a').first()); db.session.commit()
    c = appmod.app.test_client()
    c.set_cookie('session', value)
    assert c.get('/').status_code == 302                                # remembered, but the account no longer exists
