"""Exercise the dashboard in Chrome at phone widths using the offline Flask fixture."""
import os
from urllib.parse import urlsplit

import pytest
from test_smoke import client


def test_phone_views_fit_without_zoom(client):
    chrome = os.getenv('CHROME_PATH')
    if not chrome:
        pytest.skip('Set CHROME_PATH to run the mobile browser check')
    from playwright.sync_api import sync_playwright

    def serve(route):
        url = urlsplit(route.request.url)
        if url.hostname != 'movie.test':
            route.abort()
            return
        result = client.get(url.path + ('?' + url.query if url.query else ''))
        route.fulfill(status=result.status_code, content_type=result.content_type, body=result.data)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chrome)
        page = browser.new_page(is_mobile=True, has_touch=True, device_scale_factor=2)
        page.route('**/*', serve)
        for width in (320, 360, 390, 412):
            page.set_viewport_size({'width': width, 'height': 780})
            page.goto('http://movie.test/')
            for view in ('home', 'discover', 'watchlist', 'ratings', 'community'):
                page.evaluate('(view) => location.hash = view', view)
                page.locator(f'#view-{view}.is-active').wait_for()
                assert page.evaluate('document.documentElement.scrollWidth') <= width, (width, view)
            page.locator('#menuBtn').click()
            assert page.locator('body.nav-open').count() == 1
            page.locator('#scrim').click(position={'x':width - 10, 'y':100})
        browser.close()
