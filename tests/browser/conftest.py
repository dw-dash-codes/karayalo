"""Tests in a real browser, at the size of a small phone. CONTRIBUTING.md says how to run them."""

import os

import pytest
from django.conf import settings as django_settings
from django.contrib.staticfiles import finders
from django.test import Client

# Playwright keeps an event loop running, and Django would refuse to use the database next to it.
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"

PHONE = {"width": 360, "height": 740}


def pytest_collection_modifyitems(items):
    for item in items:
        if "browser" in item.path.parts:
            item.add_marker(pytest.mark.browser)


@pytest.fixture(scope="session", autouse=True)
def styles():
    if not finders.find("css/app.css"):
        pytest.exit("Build the styles first: uv run python manage.py tailwind build", 1)


@pytest.fixture
def open_browser(live_server, browser, community):
    """A phone for one person, or for a visitor. Fails the test on any error in the console."""
    contexts, errors = [], []

    def open_browser(person=None):
        context = browser.new_context(base_url=live_server.url, viewport=PHONE)
        context.set_default_timeout(10_000)
        contexts.append(context)
        if person:
            client = Client()
            client.force_login(person)
            session = client.cookies[django_settings.SESSION_COOKIE_NAME].value
            context.add_cookies(
                [
                    {
                        "name": django_settings.SESSION_COOKIE_NAME,
                        "value": session,
                        "url": live_server.url,
                    }
                ]
            )
        page = context.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda error: errors.append(str(error)))
        return page

    yield open_browser
    for context in contexts:
        context.close()
    assert not errors
