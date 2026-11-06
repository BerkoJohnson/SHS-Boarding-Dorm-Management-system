# Audit report — settings → UI, 2026-11-06

Scope: full-stack read-only audit of the working tree on `staging/render-preview`
(HEAD `dc3d686`). Five layer reviewers (config/deploy, tenancy+authz, domain
models+services, request layer, templates+frontend) plus independent verification
by the coordinating session. **No files were modified by this audit.**

Evidence rule: every finding below cites `path:line` that was read, and the
findings marked **[verified]** were re-checked directly by the coordinating
session rather than taken from a reviewer's summary.

---

## 0. The headline: there has been no green signal for two weeks

CI was green through 2026-10-20. It has been **red on every push since
2026-10-23T23:22Z** — 21 consecutive failures, including every commit that
PROJECT_CONTEXT.md records as "verified".

Latest run (2026-11-06, `core-regression`): `Ran 805 tests — FAILED
(failures=41, errors=53)`. `tenant-provisioning`: `Ran 138 — errors=10, skipped=19`.

Two distinct causes, and they need different treatment:

1. **The original break (Oct 23, still unfixed):** 3 failures in
   `core.test_production_settings.ProductionSettingsTests` —
   `test_render_defaults_to_production_settings`,
   `test_tenant_mode_ignores_allowed_hosts`,
   `test_tenant_mode_uses_verified_domain_routing_for_dynamic_hosts`. All three
   shell out and load `schoolsystem.settings.production`, which raises
   `ImproperlyConfigured` at `production.py:90` because CI does not supply the
   vars production demands. 536 tests, 3 failures at that commit.
2. **The growth (Nov 1 → today):** `28493b1` added
   `core/services/calendar_guard.py` and the Operational Lock inside
   `Exeat.save()` → `full_clean()`. Test count went 536 → 805 and failures 3 → 94.

**[verified]** The 53 errors are one root cause: fixtures create no active
academic calendar. `core/api/tests/factories.py:25-32` (`create_school()`) creates
only a `SchoolConfiguration` — no `AcademicYear`, no `AcademicTerm`.
`calendar_guard.get_active_academic_year()` (`core/services/calendar_guard.py:28-34`)
then raises `ValidationError: Operational Lock: No Academic Year is currently
active`, from inside `Exeat.save()` at `core/models.py:1824`.

The distribution that matters:

| Module cluster | Count | What it means |
|---|---|---|
| `core.api.*` | 59 | mobile API suite |
| `core.test_advanced_reports` | 16 | reporting |
| `core.test_role_authorization` | 4 | **the privilege-escalation tests** |
| `core.test_workflow_race_guards` | 2 | **the exeat cancellation concurrency tests** |
| `core.tests` | 4 | roll-call/gate template assertions |
| `core.test_production_settings` | 4 | config layer |
| others (`audit_batch1`, `student_progression`, `student_id_cards`, `migrate_neon`) | 4 | |

So the security and concurrency suites are **not executing their assertions at
all** — they error in `setUp`/fixture creation. A passing run of those files
today would prove nothing, and a regression introduced in approval authority or
race guards would not be caught. Fixing `create_school()` to also create an
active `AcademicYear` + `AcademicTerm` (with the double-track `LevelChoice.ALL`)
clears roughly 80 of the 94 failures and restores the only real safety net.

---

## 1. Critical — findings that change what an attacker, or an ordinary bad day, can do

### C1. An offline attendance mark can be silently destroyed **[verified]**

This is the remaining half of a known backlog item, and it is live end-to-end:

- `static/js/roll_call_offline.js:119-121` — on replay, `if (!response.ok)
  remaining.push(item)`. A **200 response is treated as delivered** and the queued
  mark is deleted.
- `core/views.py:3884-3887` — when `update_entry_status()` raises `ValueError`
  (session finalized, unknown status, stale entry), the HTMX path returns
  `render_update(str(error), "error")`: **HTTP 200** with an error toast.
- `core/api/views/roll_call.py` — the API sibling does this correctly (404 /
  409 `roll_call_state_error` / 403 `house_scope_denied`).

Scenario: a gate officer musters in a block with no signal, the device queues the
mark, the session is finalized meanwhile, and the queue replays on reconnect. The
server rejects the mark, answers 200, the device drops it from the queue, and the
attendance record is lost with no trace. Same for follow-up resolution
(`core/views.py:3979-3996`).

Fix: give the rejected branches a real status code (`render(..., status=409)` /
`400`) — body unchanged, so the browser UX is identical, and the queue's
existing `!response.ok` logic starts working as designed.

### C2. Exeat approval is three independent writes **[verified]**

`core/views.py:2845-2866` (quick approve): `exeat.save()` →
`enqueue_exeat_event_sms(...)` → gate-movement creation, with **no
`transaction.atomic` anywhere in that view**. Same shape at
`core/views.py:2467-2489` (review form), `core/api/views/exeats.py:378-394`
(API approve) and `core/api/views/exeats.py:310-332` (create + SMS).

If the movement create hits an `IntegrityError`, or the SMS enqueue raises a
quota `ValidationError`, the status has already committed `APPROVED` with no gate
movement and/or no guardian notification. The student is then unaccounted-for in
the gate terminal and the overdue scanner. `cancel_exeat` and
`approve_with_override` already use `@transaction.atomic`
(`core/services/exeat_workflow.py:48,150`) — approval is the odd one out.

Fix: one `@transaction.atomic def approve_exeat(exeat, *, actor, hm=None)` in
`exeat_workflow`, called from all four sites.

### C3. Approval authority is still granted by substring-matching a username

**[verified]** `core/models.py:694-703`, inside `StaffProfile.can_approve_exeat()`:

```python
hm = HouseMaster.objects.filter(
    models.Q(staff_id__iexact=self.user.username)
    | models.Q(full_name__icontains=self.user.username)
).first()
```

There is no role check on this branch, and it is reached directly from two
authoritative places — `Exeat.clean()` (`core/models.py:1718`) and
`approve_with_override()` (`core/services/exeat_workflow.py:177`) — which bypass
the housemaster pre-check in `core/permissions.py:197-205`.

An account with **no** `HouseMaster` row whose username happens to be a substring
of any Housemaster's `full_name` (`kofi` ⊂ "Kofi Atta Mensah", `ama` ⊂ many names)
inherits that house's approval rights — or school-wide rights if the matched
person is senior. The same heuristic stamps `approved_by` with the matched
colleague (`core/views.py:736`, `:2470`, `:2845`; `core/forms.py:568-571`), so a
safeguarding record gets a signatory who never acted. Present at 7 call sites.

Fix: delete the `icontains` branch everywhere; keep `HouseMaster.objects.filter(user=request.user)`
/ the `housemaster` related name. Add a role allowlist inside `can_approve_exeat`.

### C4. CSRF trust is granted across *all* tenants, not the request's own tenant **[verified]**

`tenancy/middleware.py:279-317`: `DynamicCsrfMiddleware._origin_verified()` accepts
any `Origin` whose hostname is in `self._verified_domains()` — a single global
frozenset of every `Domain` with `is_verified=True, tenant__is_active=True`, with no
filter on `request.tenant`. So a page served on school B's verified domain can
POST to school A's endpoints and pass CSRF: bulk approve, gate logging, SMS
broadcast, configuration hub.

The scheme check at `:299-301` (no protocol downgrade) is correct, so this is not
trivially remote-exploitable — it needs one foothold on another tenant's host
(stored XSS in any school, or a self-provisioned tenant). Given C3, that foothold
does not need to be privileged.

Fix: compare `parsed.hostname` against the domain that
`VerifiedDomainRoutingMiddleware` actually resolved for *this* request; fall back
to `CSRF_TRUSTED_ORIGINS` for non-tenant hosts. Secondary: the 5-minute cache
(`:277`, `:309`) keeps a revoked domain trusted briefly — invalidate on
`Domain.delete()`.

### C5. Credentials: two of the leaked secrets are rotated, the third class is not

The committed `.env` blob at `9c1a3a6` is still reachable and **published** —
`git merge-base --is-ancestor` confirms it is an ancestor of `origin/master` and
six other remote branches. The repo is `PRIVATE` on GitHub, which bounds but does
not remove the exposure (any collaborator, CI log, token leak, or future
visibility flip inherits it).

Values compared by hash, never printed:

| Leaked variable | Since then |
|---|---|
| `DJANGO_SECRET_KEY` | **rotated** |
| `SMS_ONLINE_GH_API_KEY` | **rotated** |
| `SMS_SENDER_ID`, `DB_NAME` | rotated |
| `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | **unchanged — identical to the leaked blob** |

The unchanged set is the local development DB, not Neon — so this is Medium rather
than Critical, but it is the one item from the 2026-11-04 review that is provably
still open.

Second, newer item: `./.env.2.example.txt` (377 bytes, untracked) is a PowerShell
`$env:` snippet, not an example — it contains a live-format Neon role password
(`npg_…`, 16 chars) and `PGUSER` / `PGHOST` / `PGDATABASE` values that are
**byte-identical to the production Neon endpoint in the current `.env`**. Its name
ends in `.example.txt`, which is exactly the filename someone forwards in a support
thread or `git add -f`s. Fix: delete it, and stop using `*.example.*` names for
anything holding real values.

---

## 2. High — will break in production under normal operation

### H1. The day the school rolls to a new term, existing records stop being updatable **[verified]**

`Exeat.clean()` (`core/models.py:1575-1578`), `DisciplinaryRecord.clean()`
(`core/models.py:3331-3334`) and `ParentConversation.clean()`
(`core/models.py:1366-1372`) all call
`calendar_guard.resolve_operational_term()` **unconditionally**, and
`assert_active_term()` (`core/services/calendar_guard.py:74-81`) raises when the
bound term is no longer `is_current`. All three models then run `full_clean()` on
**every** save (`core/models.py:1824`, `:3340`, `:1383`).

Consequence: an exeat raised in Term 1 cannot be approved, rejected, cancelled,
overridden, or answered by a guardian after the registrar activates Term 2 — the
validation re-checks the *old* term's currency. For guardian consent it is worse
than an error: `record_guardian_decision()` is `@transaction.atomic`
(`core/services/guardian_decisions.py:152`) and saves via
`exeat.save(update_fields=[...])` (`:178-186`), so the raise rolls the whole
transaction back and **the guardian's answer is silently lost**.

The correct pattern already exists in this codebase: `RollCallSession.save()`
validates only `if self._state.adding` (`core/models.py:3456-3459`), and the SMS
path already tolerates a closed term (`core/services/sms.py:154-181`).

Fix: gate the `resolve_operational_term` call behind `if self._state.adding:` in
those three `clean()` methods.

### H2. The mobile API bypasses gate-duty enforcement **[verified]**

`core/api/views/gate.py:300` and `:331` — `depart` and `record_return` are guarded
only by `roles=GATE_ROLES` + `features=("exeat_gate",)`. `can_log_gate_check`
appears **nowhere** in `core/api/views/gate.py`, while the web equivalents enforce
it (`core/views.py:2662`, `core/views.py:4068`). With
`OperationalSettings.gate_duty_enforcement_enabled=True`, an off-shift or
rostered-out gate officer keeps stamping arrivals and departures from the app,
defeating the shift control and its audit trail.

Fix: add the same `can_log_gate_check(request.api_user)` gate to both endpoints.

### H3. Voided roll-call sessions still feed three reports **[verified]**

`core/services/reports.py:828` (repeat-absence), `:1833` (gate conflict) and
`:2715` (welfare/infirmary) query `RollCallEntry` directly and never exclude voided
sessions, while the same file correctly excludes them at `:768` and `:2514`, and
`core/api/views/roll_call.py:102` / `core/views.py:3236` also exclude. A voided
muster keeps inflating absence counts, "repeat offender" lists and gate-conflict
stats — the retention decision (D1) that motivated voiding is undermined at the
report layer.

Model layer too: `RollCallEntry.clean()` blocks edits to `COMPLETED`/expired
sessions but not `VOIDED`, so correctness depends entirely on the service layer's
`_reject_voided` (`core/services/roll_call.py:34-37`); a direct `.save()` or admin
edit corrupts voided history.

Fix: `.exclude(session__status=RollCallSession.Status.VOIDED)` in the three report
queries, plus the same rule in `RollCallEntry.clean()`.

### H4. Deployed dependencies are not the dependencies anything was tested against **[verified]**

| Package | `pyproject.toml` | `uv.lock` | `requirements.txt` (what Render installs) | Local venv (what is tested) |
|---|---|---|---|---|
| Django | `==6.0.9` | 6.0.9 | `==6.0.9` | **6.1.2** |
| redis | `>=8.1.0` | 8.1.0 | **`==6.4.0`** | 8.1.0 |
| bcrypt | `>=4.0.0` | 5.0.0 | `>=4.0.0` unpinned | 5.0.0 |
| reportlab | `>=4.0.0` | 5.0.1 | `>=4.0.0` unpinned | 5.0.1 |

`render.yaml:50` builds from `requirements.txt`, so production gets a redis client
**two major versions behind** the one the code is written against, plus
`bcrypt`/`reportlab` resolved fresh at build time (`requirements.txt:137-140` were
appended outside the autogenerated block). Meanwhile the developer machine tests
Django 6.1.2, which no deploy target and no CI job uses.

Fix: one source of truth — `uv lock && uv export --format requirements-txt >
requirements.txt`, or have Render run `uv sync --locked`.

### H5. `render.yaml` advises an email setting that makes `production.py` refuse to boot **[verified]**

`render.yaml:118-125` comments "Leave blank on a staging service (falls back to the
console backend…)", but `production.py:85-93` raises `ImproperlyConfigured` when
`EMAIL_BACKEND` is blank or the console backend, and `render.yaml:67-69` pins
`DJANGO_SETTINGS_MODULE=production`. Following the blueprint's own guidance produces
a service that never starts.

Fix: either accept console under an explicit `ALLOW_CONSOLE_EMAIL=1`, or correct the
comment to "must be set or the service refuses to start".

### H6. `manage.py migrate_neon` targets production from a dev shell — with no confirmation **[verified]**

`manage.py:14-15` forces `DJANGO_SETTINGS_MODULE=schoolsystem.settings.production`
whenever `migrate_neon` appears in `sys.argv` and `--settings` was not typed, and
`production.py:8` then hard-overrides `DATABASE_PROFILE=neon` regardless of local
env. The guard in `core/management/commands/migrate_neon.py:12-18` becomes
self-fulfilling: it checks the thing the wrapper just set.

Adjacent sharp edge, same function: `manage.py:17` switches to production settings
if `os.getenv('PORT')` is set — any tool that exports `PORT` (node dev servers,
framework CLIs) flips a developer's default settings module.

Fix: don't auto-switch settings in `manage.py`; require an explicit
`--yes`/`--i-know-this-is-production` flag on the command.

### H7. A single-active-year invariant enforced only in Python

`AcademicYear.save()` (`core/models.py:190-193`) deactivates other years with a
read-then-`update()` and **no** `transaction.atomic`, and `AcademicYear.Meta` has
no partial unique on `is_current` — while `AcademicTerm` has exactly that
(`core/models.py:242`) and locks properly (`:256-276`). Two concurrent year
activations can land zero current years, which trips the Operational Lock for the
entire school (every exeat/conduct/roll-call write starts raising). It also means
`AcademicYear(is_current=True)` created by a fixture never auto-activates — one of
the recorded CI failure causes.

Fix: mirror the term pattern — `transaction.atomic` + `select_for_update` + a
partial unique index on `is_current=True`.

### H8. Student deletion is still a hard cascade, against approved retention policy

`DECISIONS.md` D1: "Do not delete student, attendance, medical, disciplinary,
exeat, gate, audit, SMS… records". `StudentAdmin` (`core/admin.py:189-271`) defines
no `has_delete_permission` override, and the ORM cascades:
`roll_call_entries` (`core/models.py:3580`), `disciplinary_records` (`:3268`) and
exeat FKs (`:1427`) are `on_delete=models.CASCADE`. Deleting one student in admin
destroys exactly the record classes D1 says must survive, with no confirmation of
the blast radius. (`ExeatAdmin` is fully read-only at `core/admin.py:307-334`, and
`AuditEvent` is append-only, so the audit trail itself is safe.)

Fix: `StudentAdmin.has_delete_permission → False` (matching the D1 pattern used
for roll-call voiding), or `PROTECT` the history FKs.

### H9. Tailwind utilities used by the UI cannot exist in the built CSS **[verified]**

Toolchain is Tailwind **3.4.19** (`node_modules/tailwindcss/package.json`,
`package.json` `^3.4.19`), with `plugins: []` and no `boxShadow` extension
(`tailwind.config.js:35`). Templates nevertheless use v4-only utility names, which
3.4 can never emit no matter how often you rebuild:

| Class | Occurrences in templates | Present in `static/css/output.css`? |
|---|---|---|
| `shadow-xs` | 86 | no |
| `shadow-2xs` | 67 | no |
| `py-0.2` | 9 | no |
| `outline-inset` | 4 | no |
| `backdrop-blur-xs` | 2 | no |
| `min-w-52`, `active:scale-98` | 1 each | no |

So ~170 usages render with **no elevation at all** — every card, chip and button
loses its shadow, and no test catches it because it is purely a build-name mismatch.

Separately, the committed build is also simply **stale**: `output.css` was last
committed `2026-11-01` (`28493b1`) while exeat/config-hub/promotion templates changed
after that, and plain v3 classes like `opacity-70` and `bg-powder-100` are missing
from it too. A scripted diff of the 103 templates found 901 distinct utility tokens
referenced, with the ~48 mismatches above.

Fix: (a) rewrite the v4-only names to their v3 equivalents (`shadow-xs`→`shadow-sm`,
`shadow-2xs`→`shadow-xs` needs a config entry or `shadow-sm`, `py-0.2`→`py-0.5`),
(b) re-run `npm run build && npm run build:site` and commit, (c) add the build to CI
so a stale or non-reproducible `output.css` fails the pipeline.

### H10. Unauthenticated student QR lane is permanent and writes

`STUDENT_ID_PUBLIC_TOKEN_TTL_DAYS` defaults to **0 = never expires**
(`schoolsystem/settings/base.py:273`), `public_token_expires_at` is nullable with
"Leave empty for a link that never expires" (`core/models.py:939-946`), and
`_public_token_expiry()` returns `None` at `core/views.py:1650-1655`. A photo of a
printed ID card is therefore permanent unauthenticated read access to that
student's identity and active-pass state (`core/views.py:1659-1676`), plus an
unauthenticated **write** lane creating `MovementConcernReport` rows
(`core/views.py:1731-1735`, rate-limited at `:1713`). UUID4 makes guessing
impractical — the risk is a leaked/burnished artifact, not brute force.

Related: `core/api/serializers.py:201-203` puts `public_token`,
`public_token_expires_at` and `public_qr_url` into `student_detail`, so any API
token holder can harvest every card link.

Fix: default a finite TTL (e.g. 90 days) with rotation; drop the token fields from
`student_detail`.

---

## 3. Medium — real defects, contained blast radius

- **M1. Scheduled report emails can be permanently skipped.**
  `core/services/scheduled_reports.py:142-149` commits `next_run_at` inside the
  atomic block, then calls `_deliver_report` **outside** it (`:151-152`); on failure
  it stores `last_error` only (`:158-161`) and never sets `last_sent_at`. A worker
  crash between commit and send loses that period's report. Use
  `transaction.on_commit`, or advance `next_run_at` only after a successful send.
- **M2. SMS double-send window.** `core/tasks.py:143-151` claims the row
  `PROCESSING`, calls the provider, and writes `SENT` afterwards;
  `core/tasks.py:254-262` resets `PROCESSING` rows older than 5 minutes back to
  `QUEUED`. A worker dying inside that window sends the same message to the same
  guardian twice. Record a dispatch marker before the provider call.
- **M3. Client-controlled ids reach `get_object_or_404` unvalidated → HTTP 500.**
  `core/views.py:3609-3614` (`house`/`dormitory` from POST), `:4409+`,
  `:4771-4774`, `:4796-4799`, `:4918`. A malformed UUID raises `ValueError`, not
  `Http404`; only `ValidationError` is caught at `:3633`. The right pattern already
  exists at `core/views.py:1348-1350`. In the JSON API, `core/api/base.py:253-277`
  handles `APIError`/`Http404`/`ObjectDoesNotExist`/`PermissionDenied`/
  `ValidationError` but not `ValueError`/`TypeError`/`IntegrityError`, so
  e.g. `core/api/views/sms.py:81` returns an HTML 500 to a JSON client.
- **M4. Health check only exists in tenancy mode.** `/healthz` is answered inside
  `tenancy/middleware.py:83-85`, and that middleware is installed only when
  `TENANCY_ENABLED` (`base.py:143-148`), while `render.yaml:56` sets
  `healthCheckPath: /healthz` unconditionally — single-school production
  (`production.py:51-58`) 404s its own probe. Also `activate_public()` at
  `middleware.py:79` runs *before* the bypass, so the "no-DB" probe still needs a
  warm Neon connection. Add a real URL in `schoolsystem/urls.py`.
- **M5. No `LOGGING` in any settings module** — confirmed across
  `schoolsystem/settings/*.py` and `diffsettings`. Provider-failure
  `logger.exception` calls (`core/services/sms.py:508-511`, `beat.py:21`,
  `apps.py:24`) surface only via gunicorn stderr with root-logger semantics: no
  formatting, no request context, no `ADMINS` mail.
- **M6. Celery broker defaults to localhost while jobs default to enabled.**
  `base.py:485-489`: `BACKGROUND_JOBS_ENABLED` defaults true and
  `CELERY_BROKER_URL` falls back to `redis://127.0.0.1:6379/0`. A deploy that
  forgets `REDIS_URL` passes `manage.py check` (`core/checks.py` only covers the
  disabled side) while every `.delay()` targets a broker that isn't there. Add a
  system check for the enabled-but-unconfigured combination.
- **M7. A 30 s `statement_timeout` is applied to every connection**, including
  migrations and restores: `base.py:204-205` sets
  `"-c statement_timeout=30000ms"`. `render.yaml:57-62` and the checklist tell you
  to run the two production migrations from Render Shell under exactly these
  settings, so a large schema-per-tenant rebuild is cancelled mid-release.
- **M8. `PLATFORM_ADMIN_DOMAIN` default hijacks the marketing site.**
  `.env.example:34` ships `ecreativesys.com`, and `tenancy/middleware.py:106-109`
  checks the platform-admin host **before** the public-website branch
  (`:150-151`), so copying the example makes the marketing domain return the JSON
  status payload. Ship it empty.
- **M9. Guarded-in-UI-but-not-on-POST asymmetries.**
  `core/views.py:4667-4679` (student search) and `:4705-4717` (conduct search)
  branch on `can_manage_conduct()`, so an HTMX request with `scope=conduct` returns
  the whole student roster to a role that was denied the conduct page.
  `core/views.py:1578-1591`/`:1605-1624` return ID-card templates on a bare
  `student_id_cards` role check, not the owner/assign-superuser rule the pages
  enforce. `tenant_feature_required` is applied in only 6 web views versus the
  API's `features=` on 58 endpoints.
- **M10. Unindexed `icontains` search, everywhere.** 49 `icontains` uses in
  `core/views.py`; `full_name|admission_no|index_number` OR-scans at `:408-410`,
  `:533-534`, `:827-830`, `:1119-1121`. `pg_trgm` appears nowhere in the repo.
  `SMSDelivery` (from `core/models.py:2683`) indexes `phone_number` and
  `dedupe_key` but not `status` or `created_at`, which is exactly what
  `retry_stuck_sms` and the stale-delivery sweep filter on.
- **M11. Approvals hub materializes the whole pending queue.**
  `core/views.py:838-842` loops every pending pass in Python to compute two flags,
  `templates/core/exeats/approvals_hub.html:179` renders all of them, `:863` adds a
  second count. Not N+1 (`select_related` is correct at `:805-813`), just
  unbounded.
- **M12. API reports paginate after building every row**
  (`core/api/views/reports.py:65-78` slices Python lists) and exports are
  non-streamed (`core/services/report_export.py:233-312` builds CSV/XLSX inside a
  plain `HttpResponse`).
- **M13. Unbounded reference payloads.** `core/api/views/students.py:460` returns
  every `Guardian` with `full_name` + `phone_number` plus all dormitories/rooms/
  classes; `core/api/views/meta.py:114-175` similar.
- **M14. The context processor is a per-page query tax.**
  `core/context_processors.py:header_context` runs on every `TemplateResponse`
  (~90 views + error pages) and issues ~17-19 queries for an authenticated
  non-admin (config, profile, `user.housemaster`, 4 counts, 4 slices, 2
  notification slices, 2 unread counts, `SMSConfiguration.is_enabled`,
  `can_log_gate_check`). Nothing in the module is cached, so every HTMX partial
  fetch pays it too.
- **M15. `full_clean()` inside `save()` on 22 of the 26 model `save()` overrides**
  (`core/models.py:195,275,395,402,468,590,809,1196,1383,1824,1977,2140,2213,2308,2408,2506,2961,3340,3458,3456-3459,3807,3964`).
  Beyond the H1 correctness bug, every write re-runs full field validation, the
  unique-check queries and the calendar-guard queries — including for
  `save(update_fields=["status"])`. This is also what turns the missing-fixture
  problem into 53 hard errors instead of one skipped test.
- **M16. Guardian decision link hash is never cleared.**
  `core/services/guardian_decisions.py:178-186` nulls
  `guardian_decision_expires_at` but leaves `guardian_decision_token_hash`,
  contradicting the module docstring at `:5-6`. `decision_link_status`
  (`:133-150`) then answers `LINK_ANSWERED` (410) vs `LINK_UNKNOWN` (404) — a status
  oracle for anyone holding a forwarded link. `GUARDIAN_DECISION_RATE_LIMIT` is
  applied to POST only (`core/views.py:1780-1798`); GET is unthrottled.
- **M17. Approval scope is re-implemented in three divergent ways.** Bulk approve
  uses `get_approvable_pending_for_user` (`core/views.py:698`), the review form uses
  `filter_exeats_for_user` + `can_approve_exeat_check` (`:2373`, `:2389`), the quick
  action uses another pair plus its own attribution block (`:2759`, `:2831-2845`),
  and the model has a fourth (`core/models.py:674-704`, with `get_exeat_queue_stats`
  re-listing the rules again ~`:4316-4391`). A badge count and the actual permission
  check can disagree, and any new approval route can silently omit a guard.
- **M18. Promotion preview is built as a signed blob in a hidden input.**
  `core/views.py:1249-1287` + `templates/core/students/promotion.html:111,118` put
  `|join:";"` cohort ids and the `preview_token` in the page source — page-view
  source discloses the cohort, and the token is a bearer credential in the DOM.
  (This is in-flight uncommitted work; see §6.)
- **M19. Exeat review GET mutates the instance.**
  `core/forms.py:562-563` — `ExeatApprovalForm.__init__` sets
  `self.instance.approved_by/_user` for medical authorizers, so a GET renders the
  exeat with the signatory cleared.
- **M20. Dead/undocumented env contract.** `GUARDIAN_DECISION_TTL_HOURS`,
  `GUARDIAN_DECISION_RATE_LIMIT(_WINDOW)`, `SMS_STALE_DELIVERY_HOURS` are read at
  `base.py:468-476` but appear in neither `.env.example` nor README §6;
  `SERVER_EMAIL`, `MEDIA_ROOT`, `CSP_REPORT_URI`, `SECURE_HSTS_*` missing from
  `.env.example`. `production.py:164` sets `SECURE_BROWSER_XSS_FILTER`, which no
  longer exists on this Django — a silent no-op. `render-env-checklist.md:31-39`
  miscounts its own `sync:false` keys (17 actual, not 20).
- **M21. Upload limits left at Django defaults.** `DATA_UPLOAD_MAX_NUMBER_FIELDS`
  (1000) and `DATA_UPLOAD_MAX_MEMORY_SIZE` (2.5 MB) are never set; forms that emit
  one fieldset per row (bulk approve, `core/views.py:683`) and non-file roster
  import payloads can 400 on large cohorts. The 10 MB cap at `base.py:310` applies
  only to `/api/v1/`.

---

## 4. Low / hygiene

- Repo root holds tracked junk from broken shell redirects:
  `"e 1 — Audit trail"`, `"e 2 — Forms split"`, `scoped`,
  `"incl. 'AWAITING YOUR DECISION — Step 2"`, `".html: bell chip -> scoped ?status=approvals"`,
  `"k is clear' empty state"` — plus a 269 KB `schoolsystem-before-tenancy.dump`.
  Nine committed documents (`report_gen_1..3.md`,
  `documentation_plan_implement_soon.md`, `platform-cli-commands-plan.md`,
  `multi-tenancy-audit.md`, `ux-ui fixes.md`, `AI_REGENERATION_WORKFLOW.md`,
  `BATCH1/2_IMPLEMENTATION.md`, the Oct-19 audit report, `DECISIONS.md`,
  `PROJECT_CONTEXT.md`, `task_plan.md`, `README.md` at 133 KB) all encode
  overlapping "current state", so at least three are stale at any moment and no
  one knows which to trust.
- `package.json` declares **`ecc-universal` ^2.2.3** as a runtime dependency. It is
  referenced only by `.opencode/` plugin tooling — nothing in the app imports it.
  A stray crypto package installed by every `npm install` in the repo root.
- No CDN references found (matches the local-assets rule); only 2 `|safe` uses and
  both are JSON-LD structured data with a CSP nonce
  (`website/templates/website/faq.html:4`, `home.html:5`).
- API bearer tokens are well built (SHA-256 storage, 30-day TTL, revocation, device
  cap at `core/api/auth.py:145-165`) but have **no scope model** — one token
  authorizes gate, approvals and SMS from any device.
- `core/views.py:2892-2899`: an unrecognized exeat `action` silently redirects with
  no message. `:4232-4233`: bare `except Exception` turns a DB outage into "QR not
  recognised". `:5864-5865`: `redirect(notification.url)` with no allowlist — latent
  open redirect (safe today because all producers use `reverse()`).
- `core/management/commands/import_roster.py:74` writes up to 2000 students with no
  confirmation, though its tenant wrapper requires one
  (`tenancy/management/commands/_roster_import.py:99-119`); `import_roster.py:54`
  and `_school_setup.py:50` look up `Tenant` without `is_active=True`, unlike
  `retry_stuck_sms.py:52`, so an archived school can be targeted by accident.
- Reference generation (`core/models.py:35-44`) does check-then-`exists()` without
  catching `IntegrityError`; the DB unique constraint is the real safety net, so a
  true collision raises an uncaught error rather than retrying. Improbable at 48
  bits, but the retry is not actually race-safe.
- URL drift risk (not a bug): 94 referenced URL names, **0 unresolved** — no
  `NoReverseMatch` exposure anywhere. But `core:guardian_exeat_decision`
  (`core/urls.py:80-82`) is never reversed; guardian links are hand-built from
  `DECISION_PATH_PREFIX` in `core/services/guardian_decisions.py:100`, so the two
  sides can drift silently. `public_robots_txt`, `public_sitemap_xml`,
  `public_schools` in `urls_public.py` are named but never reversed.
- `staticfiles/` is not committed (0 tracked files) — correct.
- `subprocess` DB dump/restore passes the password via env
  (`tenant_backup.py:261`, `tenant_restore.py:579`), never argv; no `shell=True`
  anywhere; DDL identifiers go through `quote()`. Outbound HTTP sets
  `timeout=SMS_HTTP_TIMEOUT` at both call sites (`core/services/sms.py:557`,
  `website/emails.py:195`).
- `manage.py check` clean; `makemigrations --check --dry-run` → no changes; the JS
  offline-queue suite is green locally (5/5).

---

## 5. UI and template layer

The good news first, because it is load-bearing and worth not breaking:
**every** `{% url %}` and `reverse()` name resolves (0 unresolved across 94
names — no `NoReverseMatch` exposure), **no nested `<form>`** anywhere
(the approvals-hub precedent holds: bulk form is a sibling at
`templates/core/exeats/approvals_hub.html:170`, row checkboxes bind via
`form="bulk-approve-form"` at `:185`), **every POST form carries
`{% csrf_token %}`**, no `|safe`/`autoescape off` on user data, all HTMX event
listeners use the correct colon names for the custom bundle
(`roll_call_offline.js`→`htmx:error`, `toasts.html`→`htmx:response:error`,
`base.html:583`→`htmx:config:request`), and there is **no CDN reference**
anywhere — every local favicon/JS/CSS path resolves. `config/hub.html:275-329`
ARIA tabs with roving tabindex are exemplary.

Also, one assumption in the project's own working rules is now false:
**there is no SVG sprite.** `grep -rln "<symbol"` across `templates/`,
`core/templates/`, `website/templates/` and `static/` returns nothing, and there
is no generator script — all icons are inline `<svg>`. So the "rebuild the sprite
after icon-name changes" step is dead procedure, and the blank-glyph failure class
does not apply to this codebase.

### U1. The offline queue dies on any non-HTTPS device **[verified]**

`static/js/roll_call_offline.js:36` calls `crypto.randomUUID()` bare, with no
optional chaining and no fallback, inside `enqueueMark`. `crypto.randomUUID` is
only defined in secure contexts, so on `http://<lan-ip>` — a plausible on-prem
gate kiosk or handheld AP — it is `undefined`, throws a `TypeError`, and **the
mark is never persisted**. The `idempotencyKey` is exactly the field that lets
the server collapse replays, so its loss also removes the dedupe guarantee that
the 2026-11-04 review recorded as done. (`localhost` is a secure context, which is
why this survives local testing.)

Fix: `(crypto.randomUUID?.() ?? 'k' + Date.now() + '-' + Math.random())`, and add
a `try/catch` so a queue write failure is visible to the officer rather than silent.

### U2. The CSS build will regress the UI unless the config is fixed first **[verified]**

Three separate problems compound, and they must be fixed in this order:

1. `tailwind.config.js:12-19` defines `brand` as
   `{50,100,500,600,700,900}`, but templates use `brand-200` (3), `brand-300` (14),
   `brand-400` (8) and `brand-800` (11). The committed `output.css` **does** contain
   `.border-brand-200`/`.border-brand-300`/`.text-brand-800` rules — so the CSS was
   built from a palette the config no longer has. **The next `npm run build`
   silently deletes those**, and `brand-400` is already missing from the build.
   (Config last touched at `bb18aab`, CSS at `28493b1` — different commits,
   which is how the drift got in.)
2. ~170 usages of Tailwind **v4-only** names that 3.4.19 can never emit — see §2
   H9 for the counted table (`shadow-xs` 86, `shadow-2xs` 67, `py-0.2` 9,
   `outline-inset` 4, `backdrop-blur-xs` 2, `min-w-52`, `active:scale-98`).
3. `render.yaml`'s `buildCommand` runs pip + `manage.py check` + `collectstatic`
   but **never `npm run build`**, so deploys ship whatever CSS was last committed
   by hand and the drift is never reconciled.

Fix order: extend the config with the missing shades → rewrite the v4-only names
→ `npm run build && npm run build:site` → add the build to CI so a stale or
non-reproducible `output.css` fails the pipeline. Rebuilding before step 1 is a
net loss.

### U3. One QR scan can issue two verification requests

`static/js/gate_scanner.js:124-125` fires `htmx.trigger(input, "search")` **and**
`htmx.trigger(input, "input")` on the same scan, while
`templates/core/operations/partials/gate_terminal_body.html:37` declares
`hx-trigger="input changed delay:300ms, search"` — the element listens for both.
Whether the debounced `input` leg is suppressed by htmx's `changed` bookkeeping
depends on what the immediate `search` request already recorded, so this needs a
live check rather than a certainty claim; worst case every scan doubles
`core:gate_verify_pass` traffic and can log the movement twice. Fix: trigger once
via a single custom event.

### U4. Irreversible guardian broadcast with no confirmation **[verified]**

`templates/core/reports/group_sms.html:187` renders
`<button type="submit" …>Send to guardians now</button>` with **no `hx-confirm`**,
immediately beside its own warning copy at `:188`: "This cannot be undone — there
is no second approver in this path." One misclick texts every guardian and burns
the monthly SMS quota. Exeat cancel (`exeat_table.html:319`) and roll-call void do
guard themselves, so this is the outlier. Fix: add the confirm.

### U5. Two config-hub actions give no feedback at all

The "set active year/term" forms post with `hx-post … hx-swap="none"`, so a
successful switch changes nothing on screen — the admin cannot tell it applied
without a reload, on the very control that governs the Operational Lock (§1 C1,
§2 H1). Combined with U2's dead `shadow-xs`/`shadow-2xs`, the hub also renders
visually flatter than designed.

### U6. Accessibility and mobile, four concrete gaps

- **Unassociated labels** — `<label>` with no `for=` and not wrapping the control:
  `templates/core/conduct/create.html:194,201,210,219` and
  `templates/core/conduct/list.html:89,121,133`; exeat reject textareas in
  `exeats/detail.html` / `approvals_hub.html`. Screen readers do not announce the
  field. Contrast the correct `id_for_label` usage in
  `students/registration_form.html` and `reports/group_sms.html`.
- **Tap targets below 44 px** — roll-call entry-row actions use
  `min-h-[36px]`, overriding base's 44 px media rule, on the page most used on a
  handheld. `gate_terminal_body`'s QR button is correct at `min-h-11`.
- **`reports/group_sms.html:89-98`** tablist has ARIA roles but no keyboard roving
  tabindex/arrow handling, so those tabs are not keyboard-switchable.
- **Dates render `|date:"Y-m-d H:i"` with no timezone cue** across gate, roll-call
  and SMS surfaces — the same timestamps that
  `core/services/exeat_times.py` interprets in `EXEAT_TIME_ZONE` (§2 H1's night
  window), so an officer can misread a pass time by the UTC offset.

### U7. 11 templates override a block the base layout never declares

`{% block page_title %}` appears in 11 templates; `templates/base.html` defines
only `title` (`:7`), `extra_head` (`:108`), `content` and `extra_scripts`
(`:577`, `:606`). Django silently drops the overrides. Not user-visible today —
each of those files also sets `title` and renders its own `<h1>` — but it is
300+ lines of markup that looks like it configures the page header and does
nothing. Fix: add the slot or delete the blocks.

---

## 6. Caveats on this audit

- **The tree moved during the audit.** At session start 5 files were modified; the
  shared worktree now also shows `PROJECT_CONTEXT.md` (16 lines documenting the
  other session's promotion-preview work). I made no edits. Line numbers here are
  as-read; the concurrent promotion work in `core/views.py`, `core/forms.py`,
  `core/services/student_progression.py` and
  `templates/core/students/promotion.html` is judged as written and marked
  in-flight wherever a finding touches it.
- That in-flight feature is currently red in CI:
  `core.test_student_progression.test_shs3_students_are_completed_after_year_end_only_once`.
- **No database tests were run**, deliberately — the test databases are shared
  between concurrent sessions and a non-`--keepdb` run destroys them. All test
  evidence in §0 comes from the published GitHub Actions logs for run
  `42207229835` (2026-11-06) and `40039299293` (2026-10-23), i.e. clean checkouts.
- One reviewer claim was checked and **rejected**: "`csrf_exempt` on every API
  endpoint is Critical". `core/api/base.py:287` does wrap every endpoint in
  `csrf_exempt`, but `core/api/auth.py:45-58` resolves only the bearer header and
  the `api_endpoint` contract at `core/api/base.py:188-191` states session cookies
  are never consulted; `request.user` appears nowhere in `core/api/` views (grep:
  0 hits). CSRF is therefore correctly outside the API threat model, and exempting
  it is the right design, not a hole.
- Not verified without a database: real per-request query counts behind §3 M14,
  whether `gate_duty_enforcement_enabled` is on for any live tenant (§2 H2's
  current exposure), whether the mobile app ever replays queued marks against the
  web partial endpoints rather than `core_api:roll_call_entry` (this decides
  whether §1 C1 is actively losing data today or only can), and `django-pgschemas`
  1.3.2 internals under Django 6.

---

## 7. Suggested order of work

The ordering below is a recommendation based on what each item unblocks; the
call on priority is yours.

1. **Fix `create_school()` in `core/api/tests/factories.py`** to create an active
   `AcademicYear` + `AcademicTerm`. This unblocks ~80 of the 94 broken tests and
   restores the only guard on the authorization and concurrency suites. Nothing
   else can be trusted green until it is done — and the 3
   `test_production_settings` failures need CI to supply the vars
   `production.py` demands, or those tests will keep erroring for the wrong
   reason.
2. **C1 + U1 together — the offline attendance path**, since they are the same
   feature seen from two sides: give the rejected web branches a real status code
   (`409`/`400`, body unchanged) so `flushQueue`'s existing `!response.ok` check
   starts requeueing, and add the `crypto.randomUUID` fallback + `try/catch` so the
   queue survives a non-HTTPS kiosk at all. Either half alone still loses marks.
3. **H1** — gate `resolve_operational_term` behind `self._state.adding` in
   `Exeat.clean()`, `DisciplinaryRecord.clean()` and `ParentConversation.clean()`.
   This is the term-rollover outage that also silently discards guardian consent,
   and it is a three-line change that follows a pattern already used by
   `RollCallSession.save()`.
4. **C3 + C4 + C2** — drop the `icontains` authority branch, scope the CSRF origin
   check to the request's own tenant, and land one `@transaction.atomic
   approve_exeat()` service called from all four approval sites, which also
   collapses the three divergent approval paths (§3 M17).
5. **U2 + H9 Tailwind, in that internal order** — extend `tailwind.config.js` with
   the shades the built CSS already assumes, *then* rewrite the ~170 v4-only
   utility names, *then* rebuild and add `npm ci && npm run build` to CI. Rebuilding
   before extending the config deletes working styles.
6. **H4 dependency single-source**, then **H5 + H6 + H8** (render.yaml email
   guidance, `migrate_neon` confirmation, `Student` delete guard) — all cheap, all
   deploy/ops-safety. Add the missing `has_delete_permission` guard for `Student`,
   which is the one place the code contradicts approved policy D1.
7. **U4 + U5 + U3** — confirm before the irreversible guardian broadcast, give the
   year/term switch visible feedback, and de-duplicate the scan trigger. Small,
   user-facing, and all on safeguarding-critical screens.
8. Rotate the remaining leaked DB credential set and delete
   `.env.2.example.txt` (C5). Not a code change; it has been open since 2026-11-04.
9. Then the Medium queue: **H3** (voided sessions leaking into three reports) while
   the exeat/roll-call code is still fresh, then M1 → M3 → M7 → M2 → M4 → M5 → M6,
   with H10/M16 and the U6 accessibility set on their own pass.
