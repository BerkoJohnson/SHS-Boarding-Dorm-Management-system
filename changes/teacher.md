# Proposal: Teacher and House Tutor Workspaces

## Goal

Provide staff with a useful dashboard for their permitted student tasks without
exposing school-wide student, exeat, or conduct registers to roles that are not
authorized to see them.

## Recommended experience

- Give Teachers a role-specific dashboard instead of an empty or generic landing
  page. For now, show only exeats they submitted or that require their
  confirmation.
- Do not enable Teacher student-record access, exeat creation, or conduct entry
  until an explicit Teacher-to-student scope is approved. Any future exeat
  requests must use the existing housemaster approval workflow and must not
  grant Teachers approval or gate permissions.
- Give House Tutors an actionable dashboard for their assigned house, with
  access to the house's student information and permitted exeat tasks. Let them
  submit exeat requests, run roll call only for their assigned dormitories, and
  record conduct incidents for students in their house.
- Treat these as House Tutor actions, not Housemaster impersonation. Tutors may
  support the Housemaster's workflow but must not approve, reject, or otherwise
  decide exeats, use gate controls, or access school-wide student or restricted
  registers.
- Keep pending-exeat queues and conduct records scoped to the user's authorized
  role and records. Do not show a global pending-exeat or disciplinary register
  to users who lack access. A role may still see its permitted work queue or
  house-scoped records.

## Teacher scope decision

The current role policy allows Teachers to see exeats they created or that
require their confirmation, but does not allow them to create requests or browse
unrelated records. The implementation will preserve those permissions. Teacher
student access, exeat creation, and conduct entry remain deferred until an
eligible-student scope (for example, an assigned roster) is explicitly approved.

## Acceptance criteria

- Each role sees only its authorized dashboard actions and records.
- Teachers can access only their existing exeat records and confirmations; they
  do not gain student-record, exeat-creation, or conduct-entry access.
- A Teacher cannot access another Teacher's unrelated student or exeat records,
  or use housemaster approval and gate actions.
- Exeat requests remain subject to the existing housemaster approval workflow.
- House Tutors can reach their permitted student, exeat-request, roll-call, and
  conduct actions from their dashboard; roll call remains limited to assigned
  dormitories.
- House Tutor actions are attributed to the acting tutor and do not grant
  Housemaster decision or gate permissions.
- House Tutors cannot access school-wide student, pending-exeat, or conduct
  registers unless separately authorized.
- Unauthorized direct URL requests are denied server-side; hiding dashboard
  links alone is not sufficient.
