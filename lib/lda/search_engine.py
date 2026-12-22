#!/usr/bin/env python3
"""
Checks and repairs the clause limit of LDM's Elasticsearch container.

  python "<extension_root>/lib/lda/search_engine.py"            Report the clause limit (read-only).
  python "<extension_root>/lib/lda/search_engine.py" --repair   Raise it and restart the search container.

Elasticsearch 8 ignores the clause limit a container sets (indices.query.bool.max_clause_count) and computes
its own from the heap and the size of the search thread pool: heap / 16 KB / search threads, at least 1024.
LDM starts the shared container with a 512 MB heap and sets "processors=1", which Elasticsearch 8 ignores
too (it reads node.processors), so the search pool gets a thread per 2/3 of every CPU of the machine and the
limit falls to about 1000 clauses on a machine with 20 CPUs. Liferay's search query for a user who is not an
administrator adds a permission filter for every searchable type, and every CMS structure and object is one:
the query passes the limit, Elasticsearch rejects it ("too many nested clauses") and the user, the guest
included, gets no results while the administrator does. The repair writes a smaller search pool into the
container's elasticsearch.yml, so the limit is at least MIN_CLAUSES, and restarts the container. It lasts
until LDM creates the container again; the preflight reports when that happened. Remove it when LDM fixes its
settings (#361).
"""

import json
import subprocess
import sys
import time

MIN_CLAUSES = 8192
CONFIG = "/usr/share/elasticsearch/config/elasticsearch.yml"
SETTING = "thread_pool.search.size"
LABEL = "com.liferay.ldm.infra=search"


def clause_limit(heap_bytes, search_threads):
    """The clause limit Elasticsearch 8 computes for this heap and search pool."""
    if search_threads <= 0:
        return 1024
    return max(1024, heap_bytes // (16 * 1024) // search_threads)


def wanted_search_threads(heap_bytes, min_clauses=MIN_CLAUSES):
    """The largest search pool that keeps the clause limit at min_clauses or above (at least one thread)."""
    return max(1, heap_bytes // (16 * 1024) // min_clauses)


def with_setting(config_text, threads):
    """The elasticsearch.yml text with the search pool size set to threads, other lines unchanged."""
    lines = [line for line in config_text.splitlines() if not line.strip().startswith(SETTING)]
    lines.append(f"{SETTING}: {threads}")
    return "\n".join(lines) + "\n"


def docker(*args, timeout=60):
    try:
        result = subprocess.run(
            ["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
        )
    except (OSError, subprocess.SubprocessError) as error:
        return 1, str(error)
    return result.returncode, (result.stdout or result.stderr).strip()


def container():
    """The name of LDM's search container, or None when none runs."""
    code, out = docker("ps", "--filter", f"label={LABEL}", "--format", "{{.Names}}")
    names = out.split() if code == 0 else []
    return names[0] if names else None


def es_get(name, path):
    code, out = docker("exec", name, "curl", "-s", f"localhost:9200{path}")
    if code != 0:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def state(name):
    """(heap bytes, search threads) of the container's node, or None when it does not answer."""
    data = es_get(
        name, "/_nodes/jvm,thread_pool?filter_path=nodes.*.jvm.mem.heap_max_in_bytes,nodes.*.thread_pool.search"
    )
    try:
        node = next(iter(data["nodes"].values()))
        return node["jvm"]["mem"]["heap_max_in_bytes"], node["thread_pool"]["search"]["size"]
    except (TypeError, KeyError, StopIteration):
        return None


def check():
    """('ok' | 'low' | 'unknown', message) for the preflight."""
    name = container()
    if not name:
        return "unknown", "no LDM search container runs (shared search not in use?), clause limit not checked"
    found = state(name)
    if not found:
        return "unknown", f"search container {name} does not answer, clause limit not checked"
    heap, threads = found
    limit = clause_limit(heap, threads)
    if limit >= MIN_CLAUSES:
        return "ok", f"search clause limit {limit} ({name})"
    return "low", (
        f"search clause limit is {limit} ({name}: {heap // 2**20} MB heap, {threads} search threads): searches of "
        "users who are not administrators, guests included, fail without results"
    )


def wait_until_up(name, seconds=180):
    end = time.time() + seconds
    while time.time() < end:
        health = es_get(name, "/_cluster/health")
        if isinstance(health, dict) and health.get("status") in ("green", "yellow"):
            return True
        time.sleep(3)
    return False


SEARCH_WAIT_SECONDS = 120  # the index can still be filling after Liferay starts or a snapshot is restored (#584)


def wait_for_hits(search, seconds=SEARCH_WAIT_SECONDS, interval=5, sleep=time.sleep, clock=time.monotonic):
    """Runs search() (returning (status, data)) until it finds something or the time is up. Right after a start or a
    restore, Liferay answers searches before its index holds the items, so one empty answer is no failure (#584).
    Returns (status, data, seconds waited)."""
    start = clock()
    while True:
        status, data = search()
        waited = clock() - start
        if (status == 200 and (data or {}).get("totalCount", 0) > 0) or waited >= seconds:
            return status, data, waited
        sleep(min(interval, max(seconds - waited, 0)))


def repair():
    name = container()
    if not name:
        sys.exit("Error: no LDM search container runs.")
    found = state(name)
    if not found:
        sys.exit(f"Error: search container {name} does not answer; start the stack first.")
    heap, threads = found
    if clause_limit(heap, threads) >= MIN_CLAUSES:
        print(f"Nothing to do: the clause limit is {clause_limit(heap, threads)}.")
        return
    wanted = wanted_search_threads(heap)
    code, text = docker("exec", name, "cat", CONFIG)
    if code != 0:
        sys.exit(f"Error: cannot read {CONFIG} in {name}: {text}")
    content = with_setting(text, wanted)
    try:
        result = subprocess.run(
            ["docker", "exec", "-i", name, "sh", "-c", f"cat > {CONFIG}"],
            input=content,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as error:
        sys.exit(f"Error: cannot write {CONFIG} in {name}: {error}")
    if result.returncode != 0:
        sys.exit(f"Error: cannot write {CONFIG} in {name}: {result.stderr.strip()}")
    print(f"Set {SETTING}: {wanted} in {name}; restarting it (every LDM project shares it).")
    code, text = docker("restart", name, timeout=300)
    if code != 0:
        sys.exit(f"Error: restarting {name} failed: {text}")
    if not wait_until_up(name):
        sys.exit(f"Error: {name} did not come back within 3 minutes; check 'docker logs {name}'.")
    found = state(name)
    limit = clause_limit(*found) if found else 0
    if limit < MIN_CLAUSES:
        sys.exit(f"Error: the clause limit is still {limit} after the restart.")
    print(f"Search clause limit is now {limit}. Liferay reconnects by itself; searches work again within a minute.")


def main():
    if "--repair" in sys.argv[1:]:
        repair()
        return
    status, message = check()
    print(message)
    sys.exit(1 if status == "low" else 0)


if __name__ == "__main__":
    main()
