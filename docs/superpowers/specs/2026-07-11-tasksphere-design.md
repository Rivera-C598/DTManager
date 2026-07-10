# TaskSphere — Design Spec

Date: 2026-07-11

## What this is

Renaming/completing the existing `dtmanager` Django project into **TaskSphere**: a
team task/project manager. Currently the project has models, migrations, and Django
admin registration for all entities, but zero user-facing frontend (no urls.py per
app, stub views, no templates, no auth flow). This spec covers building that
frontend on top of the existing schema.

## Reference pattern

Code structure and auth style mirror `C:\Users\user\PycharmProjects\EventManagement`
(a prior school project by the user's teacher):

- Custom `User` model (not `django.contrib.auth`), plaintext password field,
  session-based login (no hashing, no Django auth machinery).
- Class-based views (`django.views.View` subclasses with `get`/`post` methods).
- One `templates/` dir per app, one `urls.py` per app included from the root
  `urls.py`.
- Django `messages` framework for flash alerts.
- Bootstrap 5 via CDN for styling, no build step, no npm.
- MySQL, same connection shape (`127.0.0.1:3307`, `root`/`root`).

TaskSphere follows this same pattern for consistency and because it's explicitly
the style the user wants to be able to explain/defend in a project discussion.

## Roles

`users.User.role` choices renamed from `admin/teacher/student` to:

- **admin** — full access to all teams, projects, tasks, and users across the
  system. Can also do anything a manager or member can do.
- **manager** — creates Teams and Projects, adds/removes members of teams they
  manage (by email, sets the member's role), creates/edits/deletes Tasks and
  Subtasks within their own team's projects, assigns tasks to team members.
- **member** — sees only tasks assigned to them (via `TaskAssignment`, scoped to
  their teams' projects), can update their own task/subtask status, views
  reminders. No create/edit/delete rights on projects/teams/tasks.

Existing models (`User`, `Team`, `TeamMembership`, `Project`, `Task`,
`TaskAssignment`, `Reminder`, `Subtask`) are unchanged in shape — only the
`role`/`ROLE_CHOICES` values change from admin/teacher/student to
admin/manager/member, in both `users.User` and `users.TeamMembership`.

## Auth & access control

- Login/logout/register are plain views against `users.User`, storing
  `request.session['user_id']` and `request.session['role']` on success.
  Passwords compared as plaintext (matches reference project — no hashing).
- A small reusable helper (function or mixin) replaces the reference project's
  repeated `if not session...: redirect('login')` checks:
  - `login_required` — redirects to login if no session user.
  - `role_required(*roles)` — redirects (with a message) if the session role
    isn't in the allowed set. `admin` implicitly passes every `role_required`
    check.
- No Django auth app usage (`django.contrib.auth` stays installed only for
  admin site login, which already has its own superuser).

## Pages / views per app

### `users` app
- `HomeView` — landing page, links to login/register.
- `RegisterView` — create a `User` (role selectable at signup: manager or
  member; admin accounts are not self-registrable — created via Django admin
  or promoted by an existing admin).
- `LoginView`, `LogoutView`
- `DashboardView` — single dashboard view branching content by role:
  - admin: counts/links across all teams/projects/tasks, user list
  - manager: their teams, their projects, quick links to create Team/Project
  - member: tasks assigned to them (grouped by status), upcoming reminders
- `EditProfileView` — update name/email/password
- Team management (manager/admin only):
  - `TeamListView`, `TeamCreateView`, `TeamDetailView` (shows members +
    projects), `TeamAddMemberView` (add existing user by email + pick role),
    `TeamRemoveMemberView`

### `projects` app (manager/admin only for write ops)
- `ProjectListView` — projects scoped to teams the session user belongs to
  (admin sees all)
- `ProjectCreateView`, `ProjectEditView`, `ProjectDeleteView`
- `ProjectDetailView` — project info + its tasks list, link to add task

### `tasks` app
- `TaskDetailView` — task info, subtasks (inline add/toggle status), assigned
  users, reminders list (display-only, soonest-first)
- `TaskCreateView`, `TaskEditView`, `TaskDeleteView` (manager/admin only)
- `TaskStatusUpdateView` — any assigned member can update status of their own
  task
- `SubtaskToggleView` — assigned member can toggle subtask status
- `TaskAssignView` (manager/admin only) — assign/unassign users from the
  project's team to a task
- `ReminderCreateView` (manager/admin only) — add a reminder (date/time + type)
  to a task; display-only, no email/Celery

## Explicitly out of scope

- Password hashing / `django.contrib.auth` integration for the app's own login
- Real reminder delivery (email backend, Celery/beat, cron) — reminders are
  DB records displayed in the UI only
- Self-service team join requests / approval flow — managers/admins add
  members directly
- REST API
- Automated test suite beyond whatever is trivial to add
- Deployment configuration

## Data scoping rules (who sees what)

- A user's teams = `TeamMembership` rows where `user == session user`.
- Projects visible to a manager/member = `Project.team` in their teams.
- Tasks visible to a member = `Task` where they appear in `TaskAssignment`,
  further restricted to tasks whose project's team is one of theirs.
- Admin bypasses all of the above and sees everything.

## Styling

Bootstrap 5 via CDN, server-rendered templates, Django `messages` for flash
alerts — same as the reference project. No JS framework, no static build
pipeline.
