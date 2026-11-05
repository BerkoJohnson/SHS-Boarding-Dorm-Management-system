# Task plan — Guardian SMS: form scopes, tabs, disabled selects, paused-state guard

> **State file, not a doc.** Trust entries here over re-exploring the codebase.
> Update in place — never append a second copy of a section. One line beats a paragraph.
> Re-verify a fact only if: its line anchor no longer matches, or `git status` shows edits you didn't make.

**Updated:** 2026-11-05 · **Session:** 1 · **Branch:** staging/render-preview · **HEAD:** 28493b1

## 1. Outcome
- A senior account can message the guardians of a whole **form** (day students included) or of one form inside one house from
  `/reports/sms-group/`; the House/Form selects grey out when the chosen group cannot use them; New campaign and Emergency
  broadcast are tabs instead of a long scroll; and while SMS is paused the page is read-only, the sidebar entry is greyed,
  and every send/decide POST is refused.

**Non-goals:** per-class-group or per-dormitory recipient groups; messaging guardians who are not linked to a student; SMS
broker changes; new roles or permission systems; anything about the *usage* report page.

## 2. Verified orientation
<!-- The anti-re-exploration table. Log a row the first time you read a file; later sessions read this instead of the file.
     Keep the note behavioural (what breaks/changes if touched), not a summary of the code.
     NOTE: the repo map in the steering doc says `src/api`, `src/services`, `src/models` — those do not exist here.
     Real top-level dirs are `core/`, `tenancy/`, `schoolsystem/` (settings), plus `templates/` and `static/`. -->

| Path | Anchor | Role | Status |
|---|---|---|---|
| `core/services/group_sms.py` | `L34-120` | resolver; `residency=BOARDING` is now applied only to the boarder scopes; `FORM_SCOPES`, `describe_recipient_group`, `count_unreachable_for_form` | modified |
| `core/forms.py` | `L1311-1395` | `_available_form_choices()` + `GroupSMSForm` field matrix; `EmergencySMSForm` inherits it under prefix `emergency` | modified |
| `core/models.py` | `L2461-2540` | `GroupSMSCampaign`: Scope gains `FORM`/`FORM_IN_HOUSE`, new `form` CharField(max_length=1) | modified |
| `core/views.py` | `L4527+` `group_sms_view` | per-lane form binding; actions `preview/submit/approve/reject/review/emergency_send` | modified |
| `core/test_group_sms_form_scopes.py` | whole file | 20 tests: resolver, campaign storage, field matrix | modified |
| `core/test_emergency_sms_broadcast.py` | whole file | 22 tests: break-glass service, review, page | modified |
| `templates/core/reports/group_sms.html` | whole file | compose + emergency + pending-review + reviewed tables | modified |
| `templates/base.html` | `~L307` | sidebar "Message Guardians", gated by `can_send_guardian_sms` | modified |
| `core/context_processors.py` | `~L360` | `can_send_guardian_sms`; still needs `sms_enabled` for the paused nav state | modified |

**Status:** `read` (unchanged) · `modified` (do not re-read; diff is ours) · `verified` (live-checked) · `stale` (re-read needed)

## 3. Decisions — do not relitigate
| # | Decision | Why | Revisit if |
|---|---|---|---|
| D1 | A form is the **first character** of `ClassGroup.name` (`3A1` → Form 3); choices are derived from the rows that exist, no validator and no new table | `core/services/student_progression.py` already promotes students on `name__regex=r"^[123]"`, so this is the repo's existing convention, and Form 2 appears as soon as its classes are created | The school adopts class names that do not start with the form number |
| D2 | Form scopes reach **every** active student in the form (day + boarding); `ALL_BOARDERS` and `HOUSE` keep meaning boarders only | user's words: "we can send messages to all students, day or boarders"; "Add form scopes only" | A tutor asks for day-only or boarders-only inside a form |
| D3 | Paused SMS → read-only page + greyed-but-present nav entry + refused POSTs (not a 404, not a hidden link) | user chose "Read-only page, controls blocked"; the approval and review queues must stay readable during an outage | — |
| D4 | Field matrix: ALL_BOARDERS → neither, HOUSE → house, FORM → form, FORM_IN_HOUSE → both. Irrelevant selects are disabled in the DOM **and** cleared in `clean()` | a stale value from the previous group would otherwise silently narrow who is messaged | — |
| D5 | The preview names the population (`Form 3 (all houses)`) and reports how many active students have no class group at all, so a form send cannot quietly drop them | the progression service already counts `unmatched_enrolled` for the same reason | — |

## 4. Tasks
<!-- Order = execution order. A task is only `[x]` after its Verify line has passed in this session. -->

- [x] **T1 — Form scopes: model, migration, resolver**
  - **Do:** `Scope.FORM`/`FORM_IN_HOUSE`, `form` field, conditional residency filter, `form=` kwarg on both send paths
  - **Files:** `core/models.py`, `core/migrations/0048_group_sms_form_scopes.py`, `core/services/group_sms.py`
  - **Verify:** §6 command pattern with `core.test_group_sms_form_scopes`
  - **Evidence:** `Ran 11 tests in 10.9s — OK` (RED first: `AttributeError: type object 'Scope' has no attribute 'FORM'`) — 2026-11-05

- [x] **T2 — Field matrix in the forms + view wiring + unreachable count**
  - **Do:** `form` ChoiceField fed by `_available_form_choices()`, per-scope required/cleared, `describe_recipient_group`,
    `count_unreachable_for_form`, view passes `form` through preview/submit/emergency
  - **Files:** `core/forms.py`, `core/views.py`, `core/services/group_sms.py`
  - **Verify:** `manage.py test core.test_group_sms_form_scopes core.test_emergency_sms_broadcast core.test_sms core.test_sms_opt_out --settings=shs_scratch5_settings --keepdb`
  - **Evidence:** `Ran 93 tests in 232.9s — OK` (RED first: 5 errors + 4 failures, missing `form` field) — 2026-11-05

- [x] **T3 — Disabled selects per recipient group (item 1)**
  - **Do:** in both lanes, `disabled` on House when the group is a form/all-boarders group and on Form when it is a boarder group
  - **Files:** `templates/core/reports/group_sms.html`
  - **Verify:** page test asserting the rendered selects carry `disabled` for the irrelevant field
  - **Evidence:** `core/forms.py` renders the state (`GroupSMSForm.SCOPE_FIELDS` + `data-use-scopes` + `:disabled`), so no-JS and JS agree.
    Covered by `GuardianSmsPageTests` in `core/test_group_sms_form_scopes.py`; part of `Ran 110 tests in 179.9s — OK` — 2026-11-05

- [x] **T4 — Tabs for New campaign / Emergency broadcast (item 2)**
  - **Do:** Alpine `role="tablist"` pair; the lane owning a field error opens itself; tables stay outside the tabs
  - **Files:** `templates/core/reports/group_sms.html`
  - **Verify:** page test asserting both tab labels render and an invalid emergency POST reopens the emergency tab with its error
  - **Evidence:** `active_lane` context + `smsLane: 'emergency'` asserted in `GuardianSmsPageTests`; part of `Ran 110 tests in 179.9s — OK` — 2026-11-05

- [x] **T5 — Paused SMS: route guard + greyed nav (item 3)**
  - **Do:** `sms_enabled` in `header_context`; nav entry greyed with "Paused"; `group_sms_view` read-only (banner, no compose
    controls, POSTs refused) while `SMSConfiguration.is_enabled()` is False; approve/review queues stay usable
  - **Files:** `core/context_processors.py`, `core/views.py`, `templates/base.html`, `templates/core/reports/group_sms.html`
  - **Verify:** page tests for GET-while-paused and POST-while-paused + the nav test in `core/tests.py`
  - **Evidence:** `Ran 7 tests in 24.6s — OK` for `core.test_guardian_sms_paused` (RED first: `KeyError: 'sms_enabled'` and
    `AssertionError: 1 != 0` — a campaign *could* be created while paused). The same run also caught a real bug in
    `decide_group_sms_campaign`, which re-resolved recipients without `campaign.form` and so could never approve a form
    campaign (`ValidationError: Choose a form for this recipient group.`) — fixed. Nav/header regression:
    `Ran 6 tests in 19.3s — OK` (`HouseScopedAccessTests.test_guardian_sms_nav_entry_matches_the_page_role_gate`,
    `HeaderComponentsTests`) — 2026-11-05

- [x] **T6 — Preview wording (D5) in the template**
  - **Files:** `templates/core/reports/group_sms.html`
  - **Verify:** page test asserting `Form 3 (all houses)` and the unreachable-students note appear in a form-scope preview
  - **Evidence:** asserted in `GuardianSmsPageTests` + `test_the_preview_reports_students_no_form_send_can_reach`;
    part of `Ran 110 tests in 179.9s — OK` — 2026-11-05

## 5. Baseline — pre-existing failures
<!-- Anything red before this task started. Prevents "fixing" unrelated failures and re-running doomed tests. -->

**Measured 2026-11-05, full-suite census** on the **shared working tree** (HEAD `28493b1` + ~39 uncommitted entries from
concurrent sessions, incl. `core/models.py`, `core/views.py`, `core/api/views/exeats.py`, `core/urls.py`,
`core/test_mobile_hardening.py` +68, and three **untracked** migrations `0045`–`0047`).
Logs: `%TEMP%\shs-full\{core,tenancy_website,website}.log`.

| Suite | Tests | Result | Wall time |
|---|---|---|---|
| `core` (tenancy-off settings) | 684 | **FAILED — 37 failures + 54 errors** | 54.6 min |
| `tenancy` (`tenancy_test`) | 137 | **11 problem tests** | ~12 min |
| `website` (tenancy-off settings) | 143 | **OK** | 10.4 s |
| Total | 964 | 102 problem tests | ~67 min |

### `core` — one dominant mechanism, not 91 defects
The earlier baseline entry sampled only 4 core tests; the census shows the same cause across the suite.

| Count | Terminal error | Cause |
|---|---|---|
| 37 | `ValidationError: Operational Lock: No Academic Year is currently active` | fixture creates `AcademicYear` without `is_current=True`; `save()` only deactivates *others* when the flag is set, never auto-activates |
| 17 | `ValidationError: Cannot log records against an inactive or closed academic term` | same guard, next layer (`AcademicTerm` not opened) |
| 32 | `AssertionError: 400 != 201` with body `{"code": "validation_error"}` | the guard surfacing through the API as HTTP 400 |

Source: `core/services/calendar_guard.py:15` and `:20`, enforced from `core/models.py save() → full_clean()` (e.g.
`core/models.py:1722`) and by `core/services/roll_call.py`, `core/services/sms.py`.
Worst classes: `test_advanced_reports.AdvancedReportsTests` 16, `api.tests.test_roll_call_corrections` 15,
`api.tests.test_exeats.ExeatLifecycleTests` 12, `api.tests.test_roll_call.RollCallApiTests` 11,
`api.tests.test_gate.GateVerifyTests` 11, `api.tests.test_exeats.GateMovementApiTests` 5,
`api.tests.test_dashboard.DashboardApiTests` 5. `SMSSenderBatch1Tests` (`core/test_audit_batch1.py:543`) — the two
previously-recorded core errors — are just instances of this. **Not ours; don't fix unless asked.**

Non-guard core noise: `RuntimeError: Scheduled reports require a non-console email backend` (config), a few template
content assertions (roll-call corrections nav link, `Student GRAD-001`, "Movement logging is unavailable"), and
`RuntimeError: bell broke` — a deliberate test double, **not** a defect.

### `tenancy` — matches the recorded clusters exactly (verified)
- `CreateSchoolUserCommandTests` (`tenancy/test_create_school_user.py:13`) ×8 — `setUp` dies on
  `psycopg.errors.UndefinedTable: relation "core_house" does not exist` (tenant schema not migrated for that class).
- `TenantProvisioningMigrationTests` (`tenancy/test_tenant_provisioning_integration.py:19`) — **not a provisioning
  defect**: `StopIteration` from an exhausted mocked `input()` in `tenancy/management/commands/_guided.py:71`, reached
  via `tenant_wizard.py:1064 _support_access` → `:182 _school_schema` (the wizard prompts for a tenant; the test's
  `side_effect` list is one prompt short). Second error is teardown flush noise: `cannot truncate a table referenced in
  a foreign key constraint` (`auth_permission` → `django_content_type`).
- `TenantRestoreRoundTripTests` (`tenancy/test_postgres_integration.py:284`) — `AssertionError: 0 != 1` on
  `summary["successful"]`.
- `CsrfCacheInvalidationSignalTests` (`tenancy/test_tenants.py:490`) — `AssertionError: 0 != 1` on
  `mock_invalidate.call_count`.

### `website` — GREEN. Never run it under `tenancy_test`
`manage.py test website --settings=<tenancy-off>` → `Ran 143 tests in 10.4s, OK`. Running `website` in the same command
as `tenancy` under `tenancy_test` produced **75 bogus problem tests**: `404 != 200` on `/` and `/privacy-policy/`,
`'noindex, nofollow' != 'index, follow'`, `2 queries executed, 0 expected`, and 105 cascading
`InternalError: current transaction is aborted, commands ignored until end of transaction block`. Any claim about
website health must state which settings module ran it. (`schoolsystem.settings.tenancy_test` is for `tenancy` only —
see `README.md` §13.12.)

### Still unproven: pre-existing vs foreign-edit breakage
The guard is at HEAD (`git grep "Operational Lock"` hits `HEAD:core/services/calendar_guard.py`, and that file is
unmodified in the tree), so the **mechanism** is committed. But these 91 core problems were measured with other
sessions' uncommitted edits and 3 untracked migrations applied, so the **count** is not a HEAD number. Before calling a
specific core test "pre-existing", re-run it in a throwaway worktree at HEAD.

**Treat the above as expected-red.** Never report one of these as caused by the current change without re-running it at
HEAD: `git worktree add ../shs-baseline HEAD --detach`, copy `.env` in, run with the venv python, then
`git worktree remove --force`.

## 6. Commands
- **Used for this slice (2026-11-05, guardian SMS):** scratch module `C:\RebuildEden\django\shs-scratch\shs_scratch7_settings.py`
  (private DB `test_schoolsystem_smspause`), run as
  `cd "C:/RebuildEden/django/project 1" && cmd //c "set PYTHONPATH=C:\RebuildEden\django\shs-scratch&& .venv\Scripts\python.exe manage.py test <labels> --settings=shs_scratch7_settings --noinput > C:\RebuildEden\django\shs-scratch\<name>.log 2>&1"`.
  `--noinput` is safe here only because the DB name is private.
- **Interp wrapper:** `.venv/Scripts/python.exe` cannot be exec'd directly from the Bash tool (`spawn EPERM`).
  From the repo root use `cmd //c '.venv\Scripts\python.exe manage.py test …'`. From any other cwd the space in
  `project 1` breaks cmd quoting — use the 8.3 path `C:\RebuildEden\django\PROJEC~1\.venv\Scripts\python.exe`.
  Bare `python` on PATH is a stub with no project deps — never use it.
- **Core suite:** `cmd //c ".venv\Scripts\python.exe manage.py test core --settings=schoolsystem.settings.test --noinput > C:\RebuildEden\django\project 1\suite.log 2>&1"`
- **Tenancy suite:** same, with `--settings=schoolsystem.settings.tenancy_test` (DB `test_schoolsystem_tenancy`).
- **Website suite:** `manage.py test website --settings=schoolsystem.settings.test` — **not** `tenancy_test`. That
  settings module is for the `tenancy` label alone; passing `… test tenancy website` under it fabricates ~75 failures
  (404s on `/`, `'noindex, nofollow'`, and `current transaction is aborted` cascades). See `README.md` §13.12.
- **Isolated long runs (recipe that worked 2026-11-05):** put `shs_scratch_core.py` / `shs_scratch_tenancy.py` outside
  the repo (e.g. `%TEMP%\shs-full\iso\`), each `from schoolsystem.settings.test import *` then
  `DATABASES["default"].setdefault("TEST", {})["NAME"] = "test_shs_scratch_core"`. Run with
  `export PYTHONPATH="C:/Users/COBBY/AppData/Local/Temp/shs-full/iso"` then `--settings=shs_scratch_core`. This avoids
  the shared-DB destruction below and honours `README` §13.12's `DATABASE_PROFILE=local` warning by pinning the name.
- **Single test:** `… manage.py test core.test_audit_batch1.SMSSenderBatch1Tests --settings=schoolsystem.settings.test --noinput`
- **Never** pipe test output through `tail`/`head` — the pipeline exit code replaces the suite's and a 18-error run
  reports "exit code 0". Redirect to a log, then grep it for `^(Ran|OK|FAILED|ERROR:|FAIL:)`.
- **`--parallel` is unusable for `core`** (process-local `LocMemCache` + single-row config tables race → bogus failures).
  Run serially; don't install `tblib` to work around it. Full serial `core` pass takes tens of minutes — background it.
- **Shared-DB hazard (hit 2026-11-05):** a run without `--keepdb` finds `test_schoolsystem_core` /
  `test_schoolsystem_tenancy` already present and `--noinput` destroys + rebuilds them — those are the databases the
  concurrent sessions use. Before a run, check no other session is mid-suite; to be safe, isolate via the scratch
  settings module in §7 rather than relying on `--noinput`.
- Dev server: this project's server is **not** on 8000 — `C:\RebuildEden\django\myshop` (the POS app) owns
  127.0.0.1:8000. From the repo root: `cmd //c "C:\RebuildEden\django\PROJEC~1\.venv\Scripts\python.exe
  manage.py runserver 127.0.0.1:8001"`, then use a tenant host, not the loopback one:
  `http://atebubu-shs.localhost:8001/` / `http://amanten-shs.localhost:8001/` (both tenants carry
  `advanced_reports: true`; browsing the loopback host lands on `public`, where `core` tables do not exist and
  every feature check fails). Only the Celery worker runs by default, so a blank-looking UI usually means
  "the server isn't this project".
- Migration: `cmd //c "C:\RebuildEden\django\PROJEC~1\.venv\Scripts\python.exe manage.py migrateschema
  --settings=schoolsystem.settings.development"` (verified command name — `migrate_schemas` does **not** exist
  here; Django suggests `migrateschema`). Use `-s <schema_name>` to target one tenant schema. Local dev has
  `TENANCY_ENABLED=True` on `django_pgschemas`, so `core` tables live per tenant schema (`amanten_shs`,
  `atebubu_shs`); plain `migrate` would not cover them. Verified 2026-11-05: both tenant schemas already carry
  0046/0047.
- Read-only live render (no login, no writes): activate a tenant with
  `django_pgschemas.schema.activate(Tenant.objects.get(schema_name=…))`, then call the view with a
  `RequestFactory` request whose `user`/`session`/`_messages` are attached. `connection.set_schema()` does not
  exist in this stack.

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
- None open. (The former "Q1 blocking T3" was the leading-digit class-name assumption; confirmed against
  `core/services/student_progression.py`, recorded as D1, and shipped.)

## 9. Handoff
- **Done:** all four requested items. Form scopes (T1/T2), per-scope disabled selects (T3), the two compose lanes as
  tabs (T4), paused-SMS read-only page + refused POSTs + greyed nav (T5), preview wording (T6).
  Last green measurements 2026-11-05: `Ran 110 tests in 179.9s — OK`
  (`core.test_guardian_sms_paused core.test_group_sms_form_scopes core.test_emergency_sms_broadcast core.test_sms
  core.test_sms_opt_out`), `Ran 6 tests in 19.3s — OK` for the nav/header regression, `Ran 7 tests in 24.6s — OK`
  for the paused slice alone.
- **Next:** nothing in this plan. Uncommitted work still needs a commit decision from the user (the tree is shared —
  see §7), and the tenant schemas need `0048_group_sms_form_scopes` applied via `migrateschema` before browsing the
  page live at `http://atebubu-shs.localhost:8001/`.
- **Deliberately skipped:** forms beyond the digits already present in class names (the form list is read off
  `ClassGroup.name`, so opening Form 2/4 needs no code); a 404 for the paused page (approved as read-only instead);
  day-scope sends for the two legacy boarders-only scopes (D2).
- **Watch out:** `GroupSMSForm` is now the single source of truth for which field belongs to which recipient group —
  `SCOPE_FIELDS` drives both `clean()` clearing *and* the rendered `data-use-scopes` / `:disabled` attributes, so
  adding a scope means one dict entry, not a template edit. `decide_group_sms_campaign` must be handed
  `campaign.form`; without it every form campaign fails to approve, and only a test that actually approves one
  catches that.
