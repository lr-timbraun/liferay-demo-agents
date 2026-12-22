"""Unit tests for the search container's clause limit check and repair (#356)."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import search_engine as se  # noqa: E402

HEAP = 512 * 2**20  # LDM's shared container


def test_limit_matches_what_elasticsearch_reported():
    # 2026.Q4.3 on LDM 2.27.6, 20 CPUs: Elasticsearch rejected queries with "maxClauseCount is set to 1057".
    assert se.clause_limit(HEAP, 31) == 1057


def test_limit_has_a_floor():
    assert se.clause_limit(64 * 2**20, 64) == 1024
    assert se.clause_limit(HEAP, 0) == 1024


def test_wanted_threads_reach_the_minimum():
    threads = se.wanted_search_threads(HEAP)
    assert threads == 4
    assert se.clause_limit(HEAP, threads) >= se.MIN_CLAUSES


def test_wanted_threads_never_below_one():
    assert se.wanted_search_threads(64 * 2**20) == 1


def test_setting_is_added_once_and_replaced():
    text = 'cluster.name: "docker-cluster"\nnetwork.host: 0.0.0.0\n'
    once = se.with_setting(text, 4)
    assert once == 'cluster.name: "docker-cluster"\nnetwork.host: 0.0.0.0\nthread_pool.search.size: 4\n'
    assert se.with_setting(once, 2).count("thread_pool.search.size") == 1
    assert se.with_setting(once, 4) == once


def test_check_reports_a_low_limit(monkeypatch):
    monkeypatch.setattr(se, "container", lambda: "liferay-search-global")
    monkeypatch.setattr(se, "state", lambda name: (HEAP, 31))
    status, message = se.check()
    assert status == "low"
    assert "1057" in message


def test_check_accepts_the_repaired_limit(monkeypatch):
    monkeypatch.setattr(se, "container", lambda: "liferay-search-global")
    monkeypatch.setattr(se, "state", lambda name: (HEAP, 4))
    assert se.check()[0] == "ok"


def test_check_without_container_is_unknown(monkeypatch):
    monkeypatch.setattr(se, "container", lambda: None)
    assert se.check()[0] == "unknown"


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def test_search_waits_until_the_index_answers():
    # #584: right after a restore the admin user is found only some seconds later
    answers = iter([(200, {"totalCount": 0}), (200, {"totalCount": 0}), (200, {"totalCount": 1})])
    clock = FakeClock()
    status, data, waited = se.wait_for_hits(lambda: next(answers), sleep=clock.sleep, clock=clock.time)
    assert (status, data["totalCount"], waited) == (200, 1, 10)


def test_search_gives_up_after_the_wait():
    clock = FakeClock()
    calls = []

    def search():
        calls.append(clock.now)
        return 200, {"totalCount": 0}

    status, data, waited = se.wait_for_hits(search, seconds=30, sleep=clock.sleep, clock=clock.time)
    assert (status, data["totalCount"], waited) == (200, 0, 30)
    assert calls == [0, 5, 10, 15, 20, 25, 30]


def test_search_that_answers_at_once_does_not_wait():
    clock = FakeClock()
    assert se.wait_for_hits(lambda: (200, {"totalCount": 3}), sleep=clock.sleep, clock=clock.time)[2] == 0
