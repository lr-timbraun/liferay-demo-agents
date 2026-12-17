---
name: workspace-snapshots
description: Takes and restores consistent LDM snapshots of the demo workspace (database, documents and search index from one moment) with a script that works around LDM's snapshot and restore bugs. Use it in Phase 3 before testing and to restore after a test run, instead of bare ldm snapshot and ldm restore commands.
---

# Workspace Snapshots

A snapshot keeps the demo's state so that test interactions (submitted forms, moved workflows, uploaded files) can be undone. Phase 3 takes one before testing and restores it after a test run.

**Never run `ldm snapshot` or `ldm restore` yourself.** A snapshot is consistent only when Liferay is stopped and the database runs: while Liferay runs, the database, the documents and the search index are copied at different moments; with the whole project stopped, LDM saves a snapshot without the database and still reports success. After a restore, LDM can report search indexes as broken when they are healthy and leave Liferay stopped. `scripts/snapshot.py` handles all three.

Run every command from the workspace root (the folder with LDM's `meta`), in the foreground, and wait for it to exit: do not background it. Give it a timeout of at least 30 minutes (if your shell tool accepts a timeout, set it explicitly).

## Take a snapshot

```bash
python <skill_dir>/scripts/snapshot.py take
```

It runs the preflight first and takes no snapshot when it fails: every restore would bring the problem back. Then it stops Liferay (the database keeps running), takes the snapshot, checks that it includes the database, starts Liferay again, waits until it answers and runs the preflight again, because a restart is where Liferay can come up before search. Liferay is unavailable for 5 to 10 minutes. The snapshot is named `pre_testing_state_<date>_<time>`; the last lines print the name. Use `--name <name>` for another name (letters, digits, `_`, `.`, `-`).

Success ends with `Snapshot <name>: N passed, 0 failed`. A failing preflight names its fix. When it fails before the snapshot, nothing was taken: apply the fix (ask the User when it is a restart) and run `take` again. When only the preflight after the restart fails, the snapshot is complete and the script says so: keep it, apply the fix and run the preflight again before testing. Anything else is a failure: report the failing lines, and do not start testing without a snapshot.

## Restore a snapshot

```bash
python <skill_dir>/scripts/snapshot.py restore <name>
```

It stops the project, restores the database, the documents and the search index, boots Liferay, waits until it answers and runs the preflight. It refuses a snapshot without the database. When LDM reports search indexes as broken although the database came back, the script checks each named index itself and continues only when all of them answer a search; the output says so in an `info` line.

Success ends with `Restore <name>: N passed, 0 failed`. A failing preflight names its fix (usually a restart); anything else is a failure: report the failing lines.

Everything changed since the snapshot is gone after a restore, including fixes made directly in Liferay. Changes that must survive belong in their source (spec, layout file, users, role or catalog file, client extension) and are deployed again by their sub-agent's script after the restore.

A restore also brings back the microservice builds of the snapshot: code changed since then is gone from Liferay and from the containers, while the project's source keeps it. The preflight at the end of the restore names every microservice whose deployed build is older than its source; deploy each one again with `deploy_microservice.py <project>` (the plain deploy, not `--verify`, which builds nothing), then run the preflight again.

## List snapshots

```bash
python <skill_dir>/scripts/snapshot.py list
```

Lists the workspace's snapshots with the time they were taken, their Liferay version and whether they include the database. Snapshots take disk space (about 1 GB each for a small demo); `ldm snapshot --delete <name>` removes one the user no longer needs, after asking the user.
