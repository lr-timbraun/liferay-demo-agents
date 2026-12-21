"""Browser tests on local fixture pages (#34, #35): waits on a page that keeps polling, the action vocabulary, and the
visual and UX checks on a page with every #35 defect and on a clean one. Skipped when Chromium for Playwright is not
installed (python -m playwright install chromium)."""

import functools
import http.server
import pathlib
import sys
import threading

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from lda import ux_checks  # noqa: E402
from lda.browser import Browser, BrowserError  # noqa: E402

PAGES = ROOT / "tests" / "unit" / "fixtures" / "pages"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site():
    handler = functools.partial(_Quiet, directory=str(PAGES))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture(scope="module")
def browser(tmp_path_factory):
    try:
        with Browser(root=tmp_path_factory.mktemp("ws"), timeout=5) as running:
            yield running
    except BrowserError as error:
        pytest.skip(str(error))


@pytest.fixture
def session(browser):
    opened = browser.open("guest")
    yield opened
    opened.close()


def test_ready_returns_on_a_page_that_keeps_polling(session, site):
    session.goto(f"{site}/polling.html")  # would hang with network idle
    session.run([{"click": "Load claims"}])
    assert session.expect([{"text": "Claims loaded"}]) == []


def test_expectations_report_what_is_missing(session, site):
    session.goto(f"{site}/polling.html")
    problems = session.expect([{"text": "Nothing like this"}, {"url": "polling"}], timeout=1)
    assert len(problems) == 1 and "Nothing like this" in problems[0]


def test_a_missing_target_names_the_target(session, site):
    session.goto(f"{site}/ux_clean.html")
    with pytest.raises(LookupError, match='"Does not exist"'):
        session.run([{"click": "Does not exist"}], timeout=1)


def test_count_expectation(session, site):
    session.goto(f"{site}/ux_clean.html")
    assert session.expect([{"count": {"selector": ".card"}, "equals": 6}]) == []
    assert session.expect([{"count": {"selector": ".card"}, "max": 2}], timeout=0.5)


def test_checks_find_every_defect(session, site):
    session.goto(f"{site}/ux_defects.html")
    found = {}
    for finding in ux_checks.run(session):
        found.setdefault(finding["check"], []).append(finding)
    assert set(found) == set(ux_checks.CHECKS), found
    assert any("Blue on blue" in f["message"] for f in found["contrast"])
    assert any("ul" in f["selector"] for f in found["alignment"])
    assert any("rows" in f["message"] for f in found["gaps"])


def test_checks_pass_on_a_clean_page(session, site):
    session.goto(f"{site}/ux_clean.html")
    assert ux_checks.run(session) == []


def test_allow_skips_a_check(session, site):
    session.goto(f"{site}/ux_defects.html")
    checks = {f["check"] for f in ux_checks.run(session, allow=["contrast", "h1"])}
    assert "contrast" not in checks and "h1" not in checks
    with pytest.raises(ValueError, match="unknown check"):
        ux_checks.run(session, allow=["colour"])


@pytest.mark.parametrize(
    ("target", "status"),
    [
        ("Submit for Workflow", "Main action clicked"),
        ({"role": "button", "name": "Submit for Workflow"}, "Main action clicked"),
        ({"role": "button", "name": "Submit for Workflow", "exact": True}, "Main action clicked"),
        ("Submit for Workflow Options", "Options opened"),
        ({"role": "button", "name": "Submit for Workflow Options"}, "Options opened"),
    ],
)
def test_a_split_button_name_means_its_main_action(session, site, target, status):
    # #281: the toggle's name contains the main action's text; the main action's own name is longer than its text
    session.goto(f"{site}/split_button.html")
    session.run([{"click": target}], timeout=2)
    assert session.expect([{"text": status, "exact": True}], timeout=1) == []


def test_a_click_waits_for_liferays_page_navigation(session, site):
    # The old page stays still while the next one loads; without the wait the expectation below would run on it
    session.goto(f"{site}/spa_navigation.html")
    session.run([{"click": "Go to the next page"}])
    assert session.page.url.endswith("#next")
    assert session.expect([{"text": "Next page"}], timeout=0.2) == []
