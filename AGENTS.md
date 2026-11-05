# Project instructions

- For every implementation request, first restate it as a concise, improved prompt
  that makes the goal, scope, constraints, and acceptance checks explicit. Preserve
  the user's intent; do not silently add requirements.
- Inspect only the relevant project context and code needed to form a reliable plan.
  Ask focused questions before planning only when a material ambiguity blocks a
  safe or useful implementation. Otherwise state reasonable assumptions.
- Present the improved prompt and a concise, ordered implementation and verification
  plan, then ask the user to confirm before editing code or performing implementation
  steps. Wait for explicit approval; do not treat the original task request as
  approval to skip this checkpoint.
- After approval, implement the agreed scope, run the focused checks, and report
  changes and results. If new findings require changing scope, pause and confirm.
- This checkpoint applies to implementation work, not simple questions, explanations,
  or requests explicitly asking only for a plan. Honor a clear instruction to proceed
  immediately when the user gives it.
- Before work, read `PROJECT_CONTEXT.md` and check `git status --short`.
- Treat the worktree as shared. Keep changes scoped; preserve unrelated user edits and
  never revert them to get a clean tree.
- Use the context file to avoid rereading unchanged code. Recheck only when relevant
  files have changed, recorded details may be stale, or the task needs new evidence.
- For multi-step work, update `PROJECT_CONTEXT.md` with durable findings, verified
  file responsibilities, workflow invariants, and test commands. Keep task-specific
  plans separate; do not duplicate `README.md` or active `task_plan.md` content.
- Run the narrowest relevant tests. Check `task_plan.md` for test database isolation
  and environment cautions before running database tests.
- Preserve existing project patterns and validate the specific requested behavior
  after changes.

See `README.md` for repository setup and architecture, and `PROJECT_CONTEXT.md` for
current project orientation and verified workflow notes.
