# TaskSphere UX Polish — Design Spec

Date: 2026-07-12

## What this is

A frontend-only polish pass on top of the completed TaskSphere app (all 9
implementation-plan tasks done, merged to `master`). Addresses concrete
usability gaps the user hit while using the real app: no delete
confirmations, friction adding team members, unclear reminder/role feedback,
no in-app admin tooling, and generally basic visuals. Every item here is a
template/view change on existing pages — no new subsystems, no new external
dependencies beyond what's already loaded (Bootstrap 5 CDN), and reminders
stay display-only per the original design spec.

## 1. Confirm-before-delete

Applies to: project delete (`project_detail.html`), task delete
(`task_detail.html`), team-member remove (`team_detail.html`).

One reusable Bootstrap modal **per page** (not per row — a page listing many
team members shouldn't render one modal per member). Delete buttons become
buttons that open the shared modal via a small inline script that fills in
the modal's confirmation text and the form's `action` URL based on
`data-*` attributes on the clicked button, e.g.:

```html
<button type="button" class="btn btn-outline-danger btn-sm"
        data-bs-toggle="modal" data-bs-target="#confirmDeleteModal"
        data-delete-url="{% url 'task_delete' task.id %}"
        data-item-name="{{ task.title }}">
  Delete
</button>
```

The modal itself contains a single `<form method="post">` whose `action` and
confirmation text get set by a tiny script listening for Bootstrap's
`show.bs.modal` event on the modal, reading the triggering button's
`data-*` attributes. This pattern is copy-pasted (not abstracted into a
shared template — no shared base template exists in this project by design)
onto each of the three pages.

## 2. Member-add via dropdown

`TeamAddMemberView` (GET/POST) and `team_add_member.html` change: the email
text input becomes a `<select name="user_id">` populated with
`User.objects.exclude(id__in=<current team member ids>)`, each option
showing `"{{ user.name }} ({{ user.email }})"`. The view's `post` handler
changes from `User.objects.get(email=email)` to
`User.objects.get(id=user_id)` (with the same not-found/already-a-member
error handling as today, just keyed by id instead of email). No AJAX, no new
endpoint — plain server-rendered `<select>`.

## 3. Task completion treatment

Wherever a task list is rendered with status-based logic already (project
detail's task list, dashboard's assigned-tasks list for members), completed
tasks get:
- `<del>` around the title (strikethrough)
- a muted/green text style instead of the default
- sort-to-bottom via `Case`/`When` ordering:
  ```python
  from django.db.models import Case, When, Value, IntegerField
  tasks = tasks.annotate(
      _status_rank=Case(
          When(status='completed', then=Value(1)),
          default=Value(0),
          output_field=IntegerField(),
      )
  ).order_by('_status_rank', '-created_at')
  ```
Applied consistently in `ProjectDetailView.get` and `DashboardView.get`
(member branch). No new model field, no migration.

## 4. Reminder visibility

Every place a `Reminder` is rendered (task detail page, dashboard's
upcoming-reminders list) gets a computed badge based on `reminder_time`
vs `timezone.now()`:
- `reminder_time` in the past → red "Overdue" badge
- `reminder_time` in the future → blue "Upcoming" badge

Computed at render time in the view (annotate each reminder with an
`is_overdue` boolean, or compute inline in the template via a simple
comparison — implementation detail for the plan to decide) — no schema
change, no background job, still display-only as already agreed.

## 5. Role visibility

The navbar (already standardized across all authenticated pages in a prior
fix) gets one more small addition: a Bootstrap badge next to the
profile-name link showing the session role, capitalized — e.g.
`{{ request.session.role|title }}` wrapped in
`<span class="badge bg-secondary">`. One-line template change, repeated
across the already-standardized nav block in every authenticated template.

## 6. Admin in-app tooling: Manage Users page

New view `AdminUserListView` (`RoleRequiredMixin`, `allowed_roles = ['admin']`)
and template, listing all `User` rows (name, email, role) with an inline
role-change control per row — a `<select>` + "Save" button posting to a new
`AdminUserRoleUpdateView` (also admin-only), matching the existing
inline-form pattern already used for subtask-toggle. New url
`users/manage/` (list) and `users/manage/<int:user_id>/role/` (update),
linked from the navbar only when `request.session.role == 'admin'` and from
the admin's dashboard section.

**Explicitly not included:** deleting users from this page. `User` has
`on_delete=CASCADE` from `Project.created_by` and `Task.created_by`, so
deleting a user silently deletes everything they created. That destructive
action stays confined to Django's own admin delete-confirmation flow at
`/admin/`, rather than duplicating a cascade-deletion trigger in a second,
less-scrutinized place.

## 7. General visual polish

- Add Bootstrap Icons via CDN (`bootstrap-icons` stylesheet link) — icons
  next to nav links (dashboard/teams/projects/logout) and primary action
  buttons (+ New Team/Project/Task, Edit, Delete).
- Refine badge colors for consistency across all task/priority displays:
  - Priority: `low` = secondary/grey, `medium` = warning/yellow,
    `high` = danger/red
  - Status: `pending` = secondary/grey, `in_progress` = info/blue,
    `completed` = success/green
- Avatar-style circular initials (e.g. a small `<span>` styled as a colored
  circle with the user's first initial) next to member/assignee names in
  team-member and task-assignment lists.
- Empty states (currently plain text like "No teams yet.") get an icon +
  friendlier copy + a call-to-action button where one makes sense (e.g. "No
  teams yet — create one to get started" with a link, shown only where the
  viewing user has permission to act on it).

## Explicitly out of scope (per user's answers during brainstorming)

- Real reminder notifications (email/popup/push) — reminders stay
  display-only.
- Kanban-style drag-and-drop board — task lists stay list-based.
- Live search/autocomplete for member-adding — plain dropdown instead.
- User deletion from the in-app admin UI — stays in Django admin only.
- A shared base template — each template stays standalone, per the
  project's existing convention.

## Files touched (for planning purposes)

- `dtmanager/projects/templates/projects/project_detail.html` (confirm modal, task sort/strikethrough)
- `dtmanager/tasks/templates/tasks/task_detail.html` (confirm modal, reminder badges)
- `dtmanager/tasks/views.py` (`TaskDetailView` reminder `is_overdue` annotation)
- `dtmanager/projects/views.py` (`ProjectDetailView` task ordering)
- `dtmanager/users/templates/users/team_detail.html` (confirm modal, member-add link, avatar initials)
- `dtmanager/users/templates/users/team_add_member.html` (dropdown instead of email field)
- `dtmanager/users/views.py` (`TeamAddMemberView` dropdown logic, `DashboardView` task ordering/reminder badges, new `AdminUserListView`/`AdminUserRoleUpdateView`)
- `dtmanager/users/urls.py` (new admin routes)
- `dtmanager/users/templates/users/dashboard.html` (task sort/strikethrough, reminder badges, role badge, admin link)
- `dtmanager/users/templates/users/manage_users.html` (new)
- All authenticated templates (role badge in navbar, Bootstrap Icons link, badge color refinements): `dashboard.html`, `team_list.html`, `team_detail.html`, `team_create.html`, `team_add_member.html`, `edit_profile.html`, `project_list.html`, `project_detail.html`, `project_create.html`, `project_edit.html`, `task_detail.html`, `task_create.html`, `task_edit.html`, `manage_users.html`
