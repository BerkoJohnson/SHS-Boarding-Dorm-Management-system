# Task Plan — <short task name>

> **State file, not a doc.** Trust entries here over re-exploring the codebase.
> Update in place — never append a second copy of a section. One line beats a paragraph.
> Re-verify a fact only if: its line anchor no longer matches, or `git status` shows edits you didn't make.

**Updated:** 2026-11-05 · **Session:** 1 · **Branch:** staging/render-preview · **HEAD:** 28493b1

## 1. Outcome
<!-- What "done" means, phrased as the change in real behaviour — not task names. -->
-

**Non-goals:** <explicitly out of scope, stops scope creep>

## 2. Verified orientation
<!-- The anti-re-exploration table. Log a row the first time you read a file; later sessions read this instead of the file.
     Keep the note behavioural (what breaks/changes if touched), not a summary of the code.
     NOTE: the repo map in the steering doc says `src/api`, `src/services`, `src/models` — those do not exist here.
     Real top-level dirs are `core/`, `tenancy/`, `schoolsystem/` (settings), plus `templates/` and `static/`. -->

| Path | Anchor | Role | Status |
|---|---|---|---|
| `core/models/…` | `L40-78` | | read |
| `tenancy/…` | `L12` | | modified |

**Status:** `read` (unchanged) · `modified` (do not re-read; diff is ours) · `verified` (live-checked) · `stale` (re-read needed)

## 3. Decisions — do not relitigate
| # | Decision | Why | Revisit if |
|---|---|---|---|
| D1 | | | |

## 4. Tasks
<!-- Order = execution order. A task is only `[x]` after its Verify line has passed in this session. -->

- [ ] **T1 — <name>**
  - **Do:**
  - **Files:** from §2 (add new paths here as they're created)
  - **Verify:** `<exact command>`
  - **Evidence:** `<last run: 1 line, e.g. "OK (14 tests, 3.1s) — 2026-11-05">`

## 5. Baseline — pre-existing failures
<!-- Anything red before this task started. Prevents "fixing" unrelated failures and re-running doomed tests. -->

**Measured 2026-11-05, 08:31–08:33** on the **shared working tree** (HEAD `28493b1` + 38 uncommitted entries, incl.
another session's `core/test_mobile_hardening.py` +68). So this is current-tree status, **not** HEAD status — a flip
against the 2026-11-04 HEAD baseline may be someone else's uncommitted repair. Logs:
`%TEMP%\shs-baseline\{core,tenancy}.log`.

### `core` — `Ran 8 tests in 59.1s — FAILED (errors=2)`
- `core.test_mobile_hardening` — **GREEN now** (6/6). Was 2 red at the 2026-11-04 baseline; the fixture repair is in
  the **uncommitted** edit, so this flips back to red on a clean HEAD. Don't cite it as fixed.
- `SMSSenderBatch1Tests` (`core/test_audit_batch1.py:543` `setUp`) — **still red, ×2** — `Exeat.objects.create` →
  `core/models.py:1722 save() → full_clean()` → `ValidationError: Operational Lock: No Academic Year is currently
  active`. Unchanged root cause: fixture makes an `AcademicYear` without `is_current=True`, and `save()` only
  deactivates others when the flag is set — it never auto-activates. **not ours; don't fix unless asked.**

### `tenancy` — `Ran 11 tests in 40.6s — FAILED (failures=2, errors=10)`
- `CreateSchoolUserCommandTests` (`tenancy/test_create_school_user.py:13`) — **still red, 8 errors** — every `setUp`
  dies on `psycopg.errors.UndefinedTable: relation "core_house" does not exist` (tenant schema not migrated for that
  class). **not ours.**
- `TenantProvisioningMigrationTests` (`tenancy/test_tenant_provisioning_integration.py:19`) — **still red** — but the
  2 errors are **not** a provisioning defect: `StopIteration` from an exhausted mocked `input()` in
  `tenancy/management/commands/_guided.py:71`, reached via `tenant_wizard.py:1064 _support_access` → `:182
  _school_schema` (the wizard prompts for a tenant; the test's side_effect list is one prompt short). Second error is
  teardown flush noise: `cannot truncate a table referenced in a foreign key constraint` (`auth_permission` →
  `django_content_type`).
- `TenantRestoreRoundTripTests` (`tenancy/test_postgres_integration.py:284`) — **still red** — `AssertionError: 0 != 1`
  on `summary["successful"]`.
- `CsrfCacheInvalidationSignalTests` (`tenancy/test_tenants.py:490`) — **still red** — `AssertionError: 0 != 1` on
  `mock_invalidate.call_count`.

**Net vs the 2026-11-04 baseline:** everything reproduces; the only change is `test_mobile_hardening` going green via
someone else's uncommitted edit. Note the subset counts differ from the recorded `tenancy` full-suite numbers (137
tests → 9 errors + 2 failures) because this run targeted the 4 clusters, not the whole app.

**Treat the above as expected-red.** Never report one of these as caused by the current change without re-running it at
HEAD: `git worktree add ../shs-baseline HEAD --detach`, copy `.env` in, run with the venv python, then
`git worktree remove --force`.

## 6. Commands
- **Interp wrapper:** `.venv/Scripts/python.exe` cannot be exec'd directly from the Bash tool (`spawn EPERM`).
  From the repo root use `cmd //c '.venv\Scripts\python.exe manage.py test …'`. From any other cwd the space in
  `project 1` breaks cmd quoting — use the 8.3 path `C:\RebuildEden\django\PROJEC~1\.venv\Scripts\python.exe`.
  Bare `python` on PATH is a stub with no project deps — never use it.
- **Core suite:** `cmd //c ".venv\Scripts\python.exe manage.py test core --settings=schoolsystem.settings.test --noinput > C:\RebuildEden\django\project 1\suite.log 2>&1"`
- **Tenancy suite:** same, with `--settings=schoolsystem.settings.tenancy_test` (DB `test_schoolsystem_tenancy`).
- **Single test:** `… manage.py test core.test_audit_batch1.SMSSenderBatch1Tests --settings=schoolsystem.settings.test --noinput`
- **Never** pipe test output through `tail`/`head` — the pipeline exit code replaces the suite's and a 18-error run
  reports "exit code 0". Redirect to a log, then grep it for `^(Ran|OK|FAILED|ERROR:|FAIL:)`.
- **`--parallel` is unusable for `core`** (process-local `LocMemCache` + single-row config tables race → bogus failures).
  Run serially; don't install `tblib` to work around it. Full serial `core` pass takes tens of minutes — background it.
- **Shared-DB hazard (hit 2026-11-05):** a run without `--keepdb` finds `test_schoolsystem_core` /
  `test_schoolsystem_tenancy` already present and `--noinput` destroys + rebuilds them — those are the databases the
  concurrent sessions use. Before a run, check no other session is mid-suite; to be safe, isolate via the scratch
  settings module in §7 rather than relying on `--noinput`.
- Dev server: `<command>`
- Migration: `<command>`

## 7. Invariants & constraints
<!-- Rules that must survive the whole task; the things a fresh context would otherwise violate. -->
- **This working tree is shared with other agent sessions** (and a foreign worktree is registered against the repo).
  Uncommitted edits in `core/views.py`, `core/tests.py`, `pyproject.toml`, `uv.lock` may not be yours.
- **Never `git stash` / `clean` / `reset` / `checkout` to get a tidy tree** — use a throwaway worktree for baselines (§5).
- **Don't commit unprompted**; when asked, stage specific paths — never `git add -A`.
- Re-check `git status` before and after editing a hot file; a whole-file `Write` can clobber another session's edits.
- Test DBs are shared (`test_schoolsystem_core` via `--keepdb`) — a concurrent run can flush tables mid-suite and hand
  you phantom failures. Isolate with a scratch settings module **outside the repo** on `PYTHONPATH`, don't drop the DB.
- No CDN icon fonts — local SVG sprite only; reuse an existing glyph before adding one, rebuild after icon-name changes.

## 8. Open questions / blockers
- **Q1 (needs user):** — *blocking T3*

## 9. Handoff
- **Next:**
- **Deliberately skipped:**
- **Watch out:** <non-obvious trap for the next session>
