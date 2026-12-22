"""Unit tests for parallel deploys into one fragment set (#440): Liferay writes a set with an optimistic lock
(mvccVersion) and fails the second of two overlapping writes with HTTP 500. Deploys into one set hold the set's lock
file, update the set only when it changed and repeat a write once after HTTP 5xx."""

import importlib.util
import json
import pathlib
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "deploy_fragments", ROOT / "skills/create-fragment/scripts/deploy_fragments.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

UPDATE_SET = "fragment.fragmentcollection/update-fragment-collection"
WRITES = {
    UPDATE_SET,
    "fragment.fragmentcollection/add-fragment-collection",
    "fragment.fragmententry/add-fragment-entry",
    "fragment.fragmententry/update-fragment-entry",
}


class FakeLiferay:
    """Liferay's fragment services for one design library. Every write reads the set's mvccVersion, takes a moment
    and fails with HTTP 500 when another write changed it meanwhile, as Liferay does for the set and for the pages a
    fragment propagates to."""

    def __init__(self, set_name=None, fail_once=None):
        self.mutex = threading.Lock()
        self.mvcc = 0
        self.collections = {}
        self.entries = {}
        self.calls = []
        self.fail_once = set(fail_once or ())
        if set_name:
            self.collections["acme"] = {
                "fragmentCollectionId": 1,
                "fragmentCollectionKey": "acme",
                "externalReferenceCode": "acme",
                "name": set_name,
                "description": "",
            }

    def get(self, path):
        if path.endswith("/connected-sites?pageSize=500"):
            return 200, {"items": [{"id": 1}]}
        if "/fragment-sets" in path:
            return 200, {"items": [{"externalReferenceCode": k} for k in self.collections]}
        if "headless-asset-library" in path:
            return 200, {"type": "DesignLibrary"}
        return 200, {"id": 100}

    def jsonws(self, method, **params):
        with self.mutex:
            self.calls.append(method)
            if method in self.fail_once:
                self.fail_once.discard(method)
                return 500, ""
        if method == "fragment.fragmentcollection/get-fragment-collections":
            with self.mutex:
                return 200, [dict(c) for c in self.collections.values()]
        if method == "fragment.fragmententry/get-fragment-entries":
            with self.mutex:
                return 200, [dict(e) for e in self.entries.values()]
        assert method in WRITES, method
        seen = self.mvcc
        time.sleep(0.05)
        with self.mutex:
            if self.mvcc != seen:
                return 500, ""  # Batch update returned unexpected row count from update [0]
            self.mvcc += 1
            return 200, self.apply(method, params)

    def apply(self, method, params):
        if method == "fragment.fragmentcollection/add-fragment-collection":
            self.collections["acme"] = {
                "fragmentCollectionId": 1,
                "fragmentCollectionKey": "acme",
                "externalReferenceCode": "acme",
                "name": params["name"],
                "description": params["description"],
            }
            return dict(self.collections["acme"])
        if method == UPDATE_SET:
            self.collections["acme"].update(name=params["name"], description=params["description"])
            return dict(self.collections["acme"])
        fields = {k: params[k] for k in ("name", "html", "css", "js", "configuration")}
        if method == "fragment.fragmententry/add-fragment-entry":
            key = params["fragmentEntryKey"]
            self.entries[key] = {
                "fragmentEntryId": len(self.entries) + 10,
                "fragmentEntryKey": key,
                "fragmentCollectionId": params["fragmentCollectionId"],
                "type": params["type"],
                "status": 0,
            }
        else:
            key = next(k for k, e in self.entries.items() if e["fragmentEntryId"] == params["fragmentEntryId"])
        self.entries[key].update(fields)
        return dict(self.entries[key])


def write_set(tmp_path, keys, name="Acme"):
    set_dir = tmp_path / "acme"
    for key in keys:
        folder = set_dir / key
        folder.mkdir(parents=True)
        (folder / "fragment.json").write_text(json.dumps({"name": key.title()}), encoding="utf-8")
        (folder / "index.html").write_text(f'<div class="{key}">{key}</div>', encoding="utf-8")
    (set_dir / "collection.json").write_text(
        json.dumps({"name": name, "designLibrary": "ACME_DESIGN"}), encoding="utf-8"
    )
    return set_dir


def deploy_one(liferay, folder, errors):
    fragment_set, fragments, problems = api.load(folder)
    assert not problems
    try:
        deployer, problems = api.deploy(liferay, fragment_set, fragments, poll=0.02)
        errors.extend(problems)
    except SystemExit as error:
        errors.append(str(error))


@pytest.fixture(autouse=True)
def no_retry_delay(monkeypatch):
    monkeypatch.setattr(api, "RETRY_DELAY", 0)


def test_parallel_deploys_into_one_set_all_succeed(tmp_path):
    keys = ["acme-header", "acme-footer", "acme-hero"]
    set_dir = write_set(tmp_path, keys)
    liferay = FakeLiferay(set_name="Acme")
    errors = []
    threads = [threading.Thread(target=deploy_one, args=(liferay, set_dir / k, errors)) for k in keys]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert errors == []
    assert sorted(liferay.entries) == sorted(keys)
    assert not (set_dir / api.DEPLOY_LOCK).exists()


def test_unchanged_set_is_not_updated(tmp_path):
    set_dir = write_set(tmp_path, ["acme-card"])
    liferay = FakeLiferay(set_name="Acme")
    errors = []
    deploy_one(liferay, set_dir, errors)
    assert errors == []
    assert UPDATE_SET not in liferay.calls


def test_changed_set_is_updated_once_by_parallel_deploys(tmp_path):
    keys = ["acme-header", "acme-footer"]
    set_dir = write_set(tmp_path, keys, name="Acme Renamed")
    liferay = FakeLiferay(set_name="Acme")
    errors = []
    threads = [threading.Thread(target=deploy_one, args=(liferay, set_dir / k, errors)) for k in keys]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert errors == []
    assert liferay.collections["acme"]["name"] == "Acme Renamed"
    # The second deploy reads the set after the first released the lock, and finds it up to date
    assert liferay.calls.count(UPDATE_SET) == 1


@pytest.mark.parametrize(
    "failing", ["fragment.fragmententry/add-fragment-entry", "fragment.fragmententry/update-fragment-entry"]
)
def test_a_write_that_fails_with_http_500_is_repeated_once(tmp_path, failing):
    set_dir = write_set(tmp_path, ["acme-card"])
    liferay = FakeLiferay(set_name="Acme")
    if failing.endswith("update-fragment-entry"):
        deploy_one(liferay, set_dir, [])
        (set_dir / "acme-card" / "index.html").write_text('<div class="acme-card">new</div>', encoding="utf-8")
    liferay.fail_once.add(failing)
    errors = []
    deploy_one(liferay, set_dir, errors)
    assert errors == []
    assert liferay.entries["acme-card"]["html"].endswith(">new</div>") or not failing.endswith("update-fragment-entry")


def test_a_second_failure_stops_the_deploy(tmp_path, monkeypatch):
    set_dir = write_set(tmp_path, ["acme-card"])
    liferay = FakeLiferay(set_name="Acme")
    original = liferay.jsonws

    def always_failing(method, **params):
        if method == "fragment.fragmententry/add-fragment-entry":
            liferay.calls.append(method)
            return 500, ""
        return original(method, **params)

    liferay.jsonws = always_failing
    errors = []
    deploy_one(liferay, set_dir, errors)
    assert len(errors) == 1 and "add-fragment-entry (HTTP 500)" in errors[0]
    assert liferay.calls.count("fragment.fragmententry/add-fragment-entry") == 2
    assert not (set_dir / api.DEPLOY_LOCK).exists()
