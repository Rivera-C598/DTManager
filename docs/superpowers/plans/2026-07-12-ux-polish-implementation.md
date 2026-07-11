# TaskSphere UX Polish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Polish TaskSphere's usability on top of the completed app: confirm-before-delete, easier team-member adding, visible task-completion/reminder feedback, in-app admin tooling, and a general visual refresh — all as frontend/view touches on existing pages, no new subsystems.

**Architecture:** Every change here modifies existing views/templates in the already-built `users`, `projects`, `tasks` apps. No new apps, no new models/migrations, no shared base template (matches the project's existing standalone-template convention), no JS framework — just Bootstrap 5's own JS bundle (added for the first time, for modals) and small inline `<script>` blocks.

**Tech Stack:** Django 5.2.7, MySQL, Bootstrap 5 (CSS + JS bundle, both via CDN), Bootstrap Icons (CDN).

**Environment notes for every task below:**
- Repo root: `c:\Users\user\PycharmProjects\DTManager`
- Django project root (where `manage.py` lives): `dtmanager/`
- Python interpreter: `C:\Users\user\PycharmProjects\DTManager\.venv\Scripts\python.exe`
- MySQL runs locally on port `3307` as the `MySQL80` Windows service. It has stopped unexpectedly during past work in this repo — if a test run fails with `OperationalError: (2002, "Can't connect to server...")`, check `Get-Service -Name "MySQL80"` and ask the user to start it if stopped (starting the service requires admin rights this environment doesn't have).
- Current test count before this plan: **67 passing**. Each task below states the expected count after that task.

---

### Task 1: Confirm-before-delete modals

**Files:**
- Modify: `dtmanager/projects/templates/projects/project_detail.html`
- Modify: `dtmanager/tasks/templates/tasks/task_detail.html`
- Modify: `dtmanager/users/templates/users/team_detail.html`
- Test: `dtmanager/projects/tests.py`, `dtmanager/tasks/tests.py`, `dtmanager/users/tests.py`

No view/URL changes in this task — the delete/remove endpoints already exist and already work (already tested by `test_manager_can_delete_own_teams_project`, `test_manager_can_delete_task`, `test_manager_can_remove_member`). This task only changes how those same POSTs get triggered from the UI: through a confirmation modal instead of a bare submit button.

- [ ] **Step 1: Write the failing tests**

Append to `dtmanager/projects/tests.py` (inside `ProjectViewTests`, e.g. right after `test_manager_can_delete_own_teams_project`):

```python
    def test_project_detail_renders_delete_confirmation_modal(self):
        project = Project.objects.create(name='Doomed', created_by=self.manager, team=self.team)
        self._login_as(self.manager)
        response = self.client.get(reverse('project_detail', args=[project.id]))
        self.assertContains(response, 'id="confirmDeleteModal"')
        self.assertContains(response, f'data-delete-url="{reverse("project_delete", args=[project.id])}"')
```

Append to `dtmanager/tasks/tests.py` (inside `TaskViewTests`, e.g. right after `test_manager_can_delete_task`):

```python
    def test_task_detail_renders_delete_confirmation_modal(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.manager)
        response = self.client.get(reverse('task_detail', args=[task.id]))
        self.assertContains(response, 'id="confirmDeleteModal"')
        self.assertContains(response, f'data-delete-url="{reverse("task_delete", args=[task.id])}"')
```

Append to `dtmanager/users/tests.py` (inside `TeamViewTests`, e.g. right after `test_manager_can_remove_member`):

```python
    def test_team_detail_renders_remove_confirmation_modal(self):
        team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.manager, team=team, role='manager')
        membership = TeamMembership.objects.create(user=self.member, team=team, role='member')

        self._login_as(self.manager)
        response = self.client.get(reverse('team_detail', args=[team.id]))
        self.assertContains(response, 'id="confirmDeleteModal"')
        self.assertContains(response, f'data-delete-url="{reverse("team_remove_member", args=[team.id, membership.id])}"')
```

- [ ] **Step 2: Run tests to verify they fail**

Run (from `dtmanager/`):
```
python manage.py test projects.tests.ProjectViewTests.test_project_detail_renders_delete_confirmation_modal tasks.tests.TaskViewTests.test_task_detail_renders_delete_confirmation_modal users.tests.TeamViewTests.test_team_detail_renders_remove_confirmation_modal -v 2
```
Expected: all 3 FAIL — `confirmDeleteModal` not found in response content (the templates don't have it yet).

- [ ] **Step 3: Add the shared modal + Bootstrap JS bundle to `project_detail.html`**

In `dtmanager/projects/templates/projects/project_detail.html`, replace the `Delete` button:

```html
          <form method="post" action="{% url 'project_delete' project.id %}" class="d-inline">
            {% csrf_token %}
            <button type="submit" class="btn btn-outline-danger btn-sm">Delete</button>
          </form>
```

with:

```html
          <button type="button" class="btn btn-outline-danger btn-sm" data-bs-toggle="modal" data-bs-target="#confirmDeleteModal" data-delete-url="{% url 'project_delete' project.id %}" data-item-name="{{ project.name }}">Delete</button>
```

Then, immediately before `</body>` (i.e. right after the closing `</main>` tag), add:

```html
  <div class="modal fade" id="confirmDeleteModal" tabindex="-1" aria-hidden="true">
    <div class="modal-dialog">
      <div class="modal-content">
        <div class="modal-header">
          <h5 class="modal-title">Confirm Delete</h5>
          <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
        </div>
        <div class="modal-body">
          Are you sure you want to delete <strong id="confirmDeleteItemName"></strong>? This can't be undone.
        </div>
        <div class="modal-footer">
          <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cancel</button>
          <form id="confirmDeleteForm" method="post">
            {% csrf_token %}
            <button type="submit" class="btn btn-danger">Delete</button>
          </form>
        </div>
      </div>
    </div>
  </div>
  <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
  <script>
    document.getElementById('confirmDeleteModal').addEventListener('show.bs.modal', function (event) {
      var button = event.relatedTarget;
      document.getElementById('confirmDeleteItemName').textContent = button.getAttribute('data-item-name');
      document.getElementById('confirmDeleteForm').setAttribute('action', button.getAttribute('data-delete-url'));
    });
  </script>
```

- [ ] **Step 4: Add the same modal + delete-button change to `task_detail.html`**

In `dtmanager/tasks/templates/tasks/task_detail.html`, replace:

```html
          <form method="post" action="{% url 'task_delete' task.id %}" class="d-inline">
            {% csrf_token %}
            <button type="submit" class="btn btn-outline-danger btn-sm">Delete</button>
          </form>
```

with:

```html
          <button type="button" class="btn btn-outline-danger btn-sm" data-bs-toggle="modal" data-bs-target="#confirmDeleteModal" data-delete-url="{% url 'task_delete' task.id %}" data-item-name="{{ task.title }}">Delete</button>
```

Then add the same modal + script block (identical to Step 3's block) immediately before `</body>`.

- [ ] **Step 5: Add the modal + remove-button change to `team_detail.html`**

In `dtmanager/users/templates/users/team_detail.html`, replace the per-membership remove form:

```html
              <td>
                <form method="post" action="{% url 'team_remove_member' team.id membership.id %}">
                  {% csrf_token %}
                  <button type="submit" class="btn btn-sm btn-outline-danger">Remove</button>
                </form>
              </td>
```

with:

```html
              <td>
                <button type="button" class="btn btn-sm btn-outline-danger" data-bs-toggle="modal" data-bs-target="#confirmDeleteModal" data-delete-url="{% url 'team_remove_member' team.id membership.id %}" data-item-name="{{ membership.user.name }}">Remove</button>
              </td>
```

Then add the same modal + script block (identical to Step 3's block, but change the modal body wording to fit a member-removal context) immediately before `</body>`:

```html
  <div class="modal fade" id="confirmDeleteModal" tabindex="-1" aria-hidden="true">
    <div class="modal-dialog">
      <div class="modal-content">
        <div class="modal-header">
          <h5 class="modal-title">Confirm Removal</h5>
          <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
        </div>
        <div class="modal-body">
          Are you sure you want to remove <strong id="confirmDeleteItemName"></strong> from this team?
        </div>
        <div class="modal-footer">
          <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cancel</button>
          <form id="confirmDeleteForm" method="post">
            {% csrf_token %}
            <button type="submit" class="btn btn-danger">Remove</button>
          </form>
        </div>
      </div>
    </div>
  </div>
  <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
  <script>
    document.getElementById('confirmDeleteModal').addEventListener('show.bs.modal', function (event) {
      var button = event.relatedTarget;
      document.getElementById('confirmDeleteItemName').textContent = button.getAttribute('data-item-name');
      document.getElementById('confirmDeleteForm').setAttribute('action', button.getAttribute('data-delete-url'));
    });
  </script>
```

- [ ] **Step 6: Run tests to verify they pass**

Run:
```
python manage.py test projects.tests tasks.tests users.tests -v 2
```
Expected: PASS, **70 tests total** (67 prior + 3 new).

- [ ] **Step 7: Commit**

```bash
git add dtmanager/projects/templates/projects/project_detail.html dtmanager/tasks/templates/tasks/task_detail.html dtmanager/users/templates/users/team_detail.html dtmanager/projects/tests.py dtmanager/tasks/tests.py dtmanager/users/tests.py
git commit -m "Add confirm-before-delete modals for projects, tasks, and team members"
```

---

### Task 2: Member-add via dropdown

**Files:**
- Modify: `dtmanager/users/views.py` (`TeamAddMemberView`)
- Modify: `dtmanager/users/templates/users/team_add_member.html`
- Modify: `dtmanager/users/tests.py`

- [ ] **Step 1: Update the existing test and write a new one**

In `dtmanager/users/tests.py`, replace `test_manager_can_add_member_by_email` (in `TeamViewTests`) with:

```python
    def test_manager_can_add_member_by_selecting_user(self):
        team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.manager, team=team, role='manager')

        self._login_as(self.manager)
        response = self.client.post(reverse('team_add_member', args=[team.id]), {
            'user_id': self.member.id,
            'role': 'member',
        })
        self.assertRedirects(response, reverse('team_detail', args=[team.id]))
        self.assertTrue(TeamMembership.objects.filter(team=team, user=self.member, role='member').exists())
```

Update `test_manager_cannot_add_member_to_team_they_do_not_manage` (same class) to POST `user_id` instead of `email`:

```python
    def test_manager_cannot_add_member_to_team_they_do_not_manage(self):
        team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.outsider, team=team, role='manager')

        self._login_as(self.manager)
        response = self.client.post(reverse('team_add_member', args=[team.id]), {
            'user_id': self.member.id,
            'role': 'member',
        })
        self.assertRedirects(response, reverse('team_detail', args=[team.id]))
        self.assertFalse(TeamMembership.objects.filter(team=team, user=self.member).exists())
```

Add a new test (e.g. right after `test_manager_can_add_member_by_selecting_user`) verifying the dropdown excludes existing members:

```python
    def test_add_member_form_excludes_existing_members(self):
        team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.manager, team=team, role='manager')
        TeamMembership.objects.create(user=self.member, team=team, role='member')

        self._login_as(self.manager)
        response = self.client.get(reverse('team_add_member', args=[team.id]))
        self.assertContains(response, self.outsider.name)
        self.assertNotContains(response, self.member.name)
```

- [ ] **Step 2: Run tests to verify they fail**

Run:
```
python manage.py test users.tests.TeamViewTests.test_manager_can_add_member_by_selecting_user users.tests.TeamViewTests.test_add_member_form_excludes_existing_members -v 2
```
Expected: FAIL — the view still expects `email` in POST data and doesn't pass `available_users` to the template.

- [ ] **Step 3: Update `TeamAddMemberView`**

In `dtmanager/users/views.py`, replace the entire `TeamAddMemberView` class with:

```python
class TeamAddMemberView(RoleRequiredMixin, View):
    allowed_roles = ['manager']
    template_name = 'users/team_add_member.html'

    def get(self, request, team_id):
        team = get_object_or_404(Team, id=team_id)
        if not _manages_team(request, team):
            messages.error(request, 'You do not have permission to manage that team.')
            return redirect('team_detail', team_id=team.id)
        return render(request, self.template_name, {'team': team, 'available_users': self._available_users(team)})

    def post(self, request, team_id):
        team = get_object_or_404(Team, id=team_id)
        if not _manages_team(request, team):
            messages.error(request, 'You do not have permission to manage that team.')
            return redirect('team_detail', team_id=team.id)

        available_users = self._available_users(team)
        context = {'team': team, 'available_users': available_users}

        try:
            user_id = int(request.POST.get('user_id'))
        except (TypeError, ValueError):
            messages.error(request, 'Please select a user.')
            return render(request, self.template_name, context)

        role = request.POST.get('role')
        if role not in ('manager', 'member'):
            messages.error(request, 'Please select a valid role.')
            return render(request, self.template_name, context)

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            messages.error(request, 'Please select a valid user.')
            return render(request, self.template_name, context)

        if TeamMembership.objects.filter(team=team, user=user).exists():
            messages.error(request, f'{user.name} is already a member of this team.')
            return render(request, self.template_name, context)

        try:
            TeamMembership.objects.create(user=user, team=team, role=role)
        except IntegrityError:
            messages.error(request, f'{user.name} is already a member of this team.')
            return render(request, self.template_name, context)
        messages.success(request, f'{user.name} added to {team.name}.')
        return redirect('team_detail', team_id=team.id)

    def _available_users(self, team):
        existing_ids = TeamMembership.objects.filter(team=team).values_list('user_id', flat=True)
        return User.objects.exclude(id__in=existing_ids).order_by('name')
```

- [ ] **Step 4: Update `team_add_member.html`**

In `dtmanager/users/templates/users/team_add_member.html`, replace:

```html
        <div class="mb-3">
          <label class="form-label">Member email</label>
          <input type="email" class="form-control" name="email" required>
        </div>
```

with:

```html
        <div class="mb-3">
          <label class="form-label">Member</label>
          <select class="form-select" name="user_id" required>
            <option value="">Select a user</option>
            {% for user in available_users %}
              <option value="{{ user.id }}">{{ user.name }} ({{ user.email }})</option>
            {% endfor %}
          </select>
        </div>
```

- [ ] **Step 5: Run tests to verify they pass**

Run:
```
python manage.py test users.tests -v 2
```
Expected: PASS, **71 tests total** (70 prior + 1 net new — one test was replaced in place, one added).

- [ ] **Step 6: Commit**

```bash
git add dtmanager/users/views.py dtmanager/users/templates/users/team_add_member.html dtmanager/users/tests.py
git commit -m "Replace member-add email field with a dropdown of existing users"
```

---

### Task 3: Task completion treatment (strikethrough + sort to bottom)

**Files:**
- Modify: `dtmanager/projects/views.py` (`ProjectDetailView`)
- Modify: `dtmanager/projects/templates/projects/project_detail.html`
- Modify: `dtmanager/users/views.py` (`DashboardView`)
- Modify: `dtmanager/users/templates/users/dashboard.html`
- Modify: `dtmanager/projects/tests.py`, `dtmanager/users/tests.py`

- [ ] **Step 1: Write the failing tests**

Append to `dtmanager/projects/tests.py` (inside `ProjectViewTests`):

```python
    def test_completed_tasks_sort_to_bottom_and_show_strikethrough(self):
        from tasks.models import Task
        project = Project.objects.create(name='Sortable', created_by=self.manager, team=self.team)
        Task.objects.create(title='Pending One', created_by=self.manager, project=project, status='pending')
        Task.objects.create(title='Completed One', created_by=self.manager, project=project, status='completed')
        Task.objects.create(title='InProgress One', created_by=self.manager, project=project, status='in_progress')

        self._login_as(self.manager)
        response = self.client.get(reverse('project_detail', args=[project.id]))
        content = response.content.decode()

        self.assertIn('<del', content)
        self.assertLess(content.index('Pending One'), content.index('Completed One'))
        self.assertLess(content.index('InProgress One'), content.index('Completed One'))
```

Append to `dtmanager/users/tests.py` (inside `DashboardViewTests`):

```python
    def test_completed_assigned_tasks_sort_to_bottom_and_show_strikethrough(self):
        completed_task = Task.objects.create(
            title='Completed Assigned', created_by=self.manager, project=self.project, status='completed'
        )
        TaskAssignment.objects.create(task=completed_task, user=self.member)

        self._login_as(self.member)
        response = self.client.get(reverse('dashboard'))
        content = response.content.decode()

        self.assertIn('<del', content)
        self.assertLess(content.index('Build homepage'), content.index('Completed Assigned'))
```

- [ ] **Step 2: Run tests to verify they fail**

Run:
```
python manage.py test projects.tests.ProjectViewTests.test_completed_tasks_sort_to_bottom_and_show_strikethrough users.tests.DashboardViewTests.test_completed_assigned_tasks_sort_to_bottom_and_show_strikethrough -v 2
```
Expected: both FAIL — no `<del` in the response, and/or ordering not guaranteed (tasks currently ordered by `-created_at` only).

- [ ] **Step 3: Update `ProjectDetailView`'s task ordering**

In `dtmanager/projects/views.py`, add to the imports at the top:

```python
from django.db.models import Case, When, Value, IntegerField
```

In `ProjectDetailView.get`, replace:

```python
        tasks = project.tasks.all()
        if not can_manage:
            tasks = tasks.filter(assigned_users__id=request.session['user_id'])
        context = {
            'project': project,
            'tasks': tasks.order_by('-created_at'),
            'can_manage': can_manage,
        }
```

with:

```python
        tasks = project.tasks.all()
        if not can_manage:
            tasks = tasks.filter(assigned_users__id=request.session['user_id'])
        tasks = tasks.annotate(
            _status_rank=Case(
                When(status='completed', then=Value(1)),
                default=Value(0),
                output_field=IntegerField(),
            )
        ).order_by('_status_rank', '-created_at')
        context = {
            'project': project,
            'tasks': tasks,
            'can_manage': can_manage,
        }
```

- [ ] **Step 4: Update `project_detail.html`'s task list markup**

In `dtmanager/projects/templates/projects/project_detail.html`, replace:

```html
    <ul class="list-group">
      {% for task in tasks %}
        <li class="list-group-item">
          <a href="{% url 'task_detail' task.id %}">{{ task.title }}</a>
          <span class="badge bg-secondary">{{ task.get_status_display }}</span>
        </li>
      {% empty %}
        <li class="list-group-item">No tasks yet.</li>
      {% endfor %}
    </ul>
```

with:

```html
    <ul class="list-group">
      {% for task in tasks %}
        <li class="list-group-item">
          {% if task.status == 'completed' %}
            <del class="text-muted"><a class="text-muted" href="{% url 'task_detail' task.id %}">{{ task.title }}</a></del>
          {% else %}
            <a href="{% url 'task_detail' task.id %}">{{ task.title }}</a>
          {% endif %}
          <span class="badge bg-secondary">{{ task.get_status_display }}</span>
        </li>
      {% empty %}
        <li class="list-group-item">No tasks yet.</li>
      {% endfor %}
    </ul>
```

- [ ] **Step 5: Update `DashboardView`'s assigned-tasks ordering**

In `dtmanager/users/views.py`, add to the imports at the top:

```python
from django.db.models import Case, When, Value, IntegerField
```

In `DashboardView.get`, replace:

```python
        else:
            context['assigned_tasks'] = Task.objects.filter(
                assigned_users__id=user_id
            ).order_by('status', 'due_date')
            reminders = Reminder.objects.select_related('task').filter(task__assigned_users__id=user_id)
```

with:

```python
        else:
            context['assigned_tasks'] = Task.objects.filter(
                assigned_users__id=user_id
            ).annotate(
                _status_rank=Case(
                    When(status='completed', then=Value(1)),
                    default=Value(0),
                    output_field=IntegerField(),
                )
            ).order_by('_status_rank', 'due_date')
            reminders = Reminder.objects.select_related('task').filter(task__assigned_users__id=user_id)
```

- [ ] **Step 6: Update `dashboard.html`'s assigned-tasks list markup**

In `dtmanager/users/templates/users/dashboard.html`, replace:

```html
      <ul class="list-group mb-3">
        {% for task in assigned_tasks %}
          <li class="list-group-item d-flex justify-content-between">
            <a href="{% url 'task_detail' task.id %}">{{ task.title }}</a>
            <span class="badge bg-secondary">{{ task.get_status_display }}</span>
          </li>
        {% empty %}
          <li class="list-group-item">No tasks assigned to you yet.</li>
        {% endfor %}
      </ul>
```

with:

```html
      <ul class="list-group mb-3">
        {% for task in assigned_tasks %}
          <li class="list-group-item d-flex justify-content-between">
            {% if task.status == 'completed' %}
              <del class="text-muted"><a class="text-muted" href="{% url 'task_detail' task.id %}">{{ task.title }}</a></del>
            {% else %}
              <a href="{% url 'task_detail' task.id %}">{{ task.title }}</a>
            {% endif %}
            <span class="badge bg-secondary">{{ task.get_status_display }}</span>
          </li>
        {% empty %}
          <li class="list-group-item">No tasks assigned to you yet.</li>
        {% endfor %}
      </ul>
```

- [ ] **Step 7: Run tests to verify they pass**

Run:
```
python manage.py test projects.tests users.tests -v 2
```
Expected: PASS, **73 tests total** (71 prior + 2 new).

Also run the full suite: `python manage.py test -v 2` — confirm no regressions.

- [ ] **Step 8: Commit**

```bash
git add dtmanager/projects/views.py dtmanager/projects/templates/projects/project_detail.html dtmanager/users/views.py dtmanager/users/templates/users/dashboard.html dtmanager/projects/tests.py dtmanager/users/tests.py
git commit -m "Sort completed tasks to bottom with strikethrough styling"
```

---

### Task 4: Reminder visibility (Overdue/Upcoming badges)

**Files:**
- Modify: `dtmanager/tasks/views.py` (`TaskDetailView`)
- Modify: `dtmanager/tasks/templates/tasks/task_detail.html`
- Modify: `dtmanager/users/views.py` (`DashboardView`)
- Modify: `dtmanager/users/templates/users/dashboard.html`
- Modify: `dtmanager/tasks/tests.py`, `dtmanager/users/tests.py`

- [ ] **Step 1: Write the failing tests**

Append to `dtmanager/tasks/tests.py` (inside `TaskViewTests`):

```python
    def test_task_detail_shows_overdue_badge_for_past_reminder(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        Reminder.objects.create(task=task, reminder_time='2020-01-01 09:00:00', reminder_type='popup')
        self._login_as(self.manager)
        response = self.client.get(reverse('task_detail', args=[task.id]))
        self.assertContains(response, 'Overdue')

    def test_task_detail_shows_upcoming_badge_for_future_reminder(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        Reminder.objects.create(task=task, reminder_time='2030-01-01 09:00:00', reminder_type='popup')
        self._login_as(self.manager)
        response = self.client.get(reverse('task_detail', args=[task.id]))
        self.assertContains(response, 'Upcoming')
```

Append to `dtmanager/users/tests.py` (inside `DashboardViewTests`):

```python
    def test_dashboard_shows_overdue_reminder_badge(self):
        Reminder.objects.create(task=self.task, reminder_time='2020-01-01 09:00:00', reminder_type='popup')
        self._login_as(self.member)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'Overdue')
```

- [ ] **Step 2: Run tests to verify they fail**

Run:
```
python manage.py test tasks.tests.TaskViewTests.test_task_detail_shows_overdue_badge_for_past_reminder tasks.tests.TaskViewTests.test_task_detail_shows_upcoming_badge_for_future_reminder users.tests.DashboardViewTests.test_dashboard_shows_overdue_reminder_badge -v 2
```
Expected: all 3 FAIL — no "Overdue"/"Upcoming" text in either page yet.

- [ ] **Step 3: Add `now` to `TaskDetailView`'s context**

In `dtmanager/tasks/views.py`, in `TaskDetailView.get`, replace:

```python
        context = {
            'task': task,
            'subtasks': task.subtasks.all(),
            'assignments': TaskAssignment.objects.select_related('user').filter(task=task),
            'reminders': task.reminders.all().order_by('reminder_time'),
            'can_manage': can_manage,
            'can_update_status': can_manage or is_assigned,
            'team_members': TeamMembership.objects.select_related('user').filter(
                team=task.project.team
            ) if can_manage else None,
        }
```

with:

```python
        context = {
            'task': task,
            'subtasks': task.subtasks.all(),
            'assignments': TaskAssignment.objects.select_related('user').filter(task=task),
            'reminders': task.reminders.all().order_by('reminder_time'),
            'can_manage': can_manage,
            'can_update_status': can_manage or is_assigned,
            'team_members': TeamMembership.objects.select_related('user').filter(
                team=task.project.team
            ) if can_manage else None,
            'now': timezone.now(),
        }
```

(`timezone` is already imported at the top of `dtmanager/tasks/views.py` — no new import needed.)

- [ ] **Step 4: Update `task_detail.html`'s reminders list to show the badge**

In `dtmanager/tasks/templates/tasks/task_detail.html`, replace:

```html
    <ul class="list-group mb-2">
      {% for reminder in reminders %}
        <li class="list-group-item">{{ reminder.reminder_time }} — {{ reminder.get_reminder_type_display }}</li>
      {% empty %}
        <li class="list-group-item">No reminders set.</li>
      {% endfor %}
    </ul>
```

with:

```html
    <ul class="list-group mb-2">
      {% for reminder in reminders %}
        <li class="list-group-item d-flex justify-content-between align-items-center">
          <span>{{ reminder.reminder_time }} — {{ reminder.get_reminder_type_display }}</span>
          {% if reminder.reminder_time < now %}
            <span class="badge bg-danger">Overdue</span>
          {% else %}
            <span class="badge bg-info text-dark">Upcoming</span>
          {% endif %}
        </li>
      {% empty %}
        <li class="list-group-item">No reminders set.</li>
      {% endfor %}
    </ul>
```

- [ ] **Step 5: Add `now` to `DashboardView`'s context**

In `dtmanager/users/views.py`, add to the imports at the top:

```python
from django.utils import timezone
```

In `DashboardView.get`, replace:

```python
        context['reminders'] = reminders.order_by('reminder_time')[:10]
        return render(request, self.template_name, context)
```

with:

```python
        context['reminders'] = reminders.order_by('reminder_time')[:10]
        context['now'] = timezone.now()
        return render(request, self.template_name, context)
```

- [ ] **Step 6: Update `dashboard.html`'s reminders list to show the badge**

In `dtmanager/users/templates/users/dashboard.html`, replace:

```html
    <ul class="list-group">
      {% for reminder in reminders %}
        <li class="list-group-item">
          <a href="{% url 'task_detail' reminder.task.id %}">{{ reminder.task.title }}</a>
          — {{ reminder.reminder_time }} ({{ reminder.get_reminder_type_display }})
        </li>
      {% empty %}
        <li class="list-group-item">No reminders set.</li>
      {% endfor %}
    </ul>
```

with:

```html
    <ul class="list-group">
      {% for reminder in reminders %}
        <li class="list-group-item d-flex justify-content-between align-items-center">
          <span><a href="{% url 'task_detail' reminder.task.id %}">{{ reminder.task.title }}</a> — {{ reminder.reminder_time }} ({{ reminder.get_reminder_type_display }})</span>
          {% if reminder.reminder_time < now %}
            <span class="badge bg-danger">Overdue</span>
          {% else %}
            <span class="badge bg-info text-dark">Upcoming</span>
          {% endif %}
        </li>
      {% empty %}
        <li class="list-group-item">No reminders set.</li>
      {% endfor %}
    </ul>
```

- [ ] **Step 7: Run tests to verify they pass**

Run:
```
python manage.py test tasks.tests users.tests -v 2
```
Expected: PASS, **76 tests total** (73 prior + 3 new).

Also run the full suite: `python manage.py test -v 2` — confirm no regressions.

- [ ] **Step 8: Commit**

```bash
git add dtmanager/tasks/views.py dtmanager/tasks/templates/tasks/task_detail.html dtmanager/users/views.py dtmanager/users/templates/users/dashboard.html dtmanager/tasks/tests.py dtmanager/users/tests.py
git commit -m "Show Overdue/Upcoming badges on reminders"
```

---

### Task 5: Role visibility badge in navbar

**Files:**
- Modify: all 13 authenticated templates' nav block (list below)
- Modify: `dtmanager/users/tests.py`

This is the same one-line change repeated across every authenticated template. The current nav block (identical in all 13 files) has this line:

```html
          <li class="nav-item"><a class="nav-link" href="{% url 'edit_profile' %}">{{ request.session.name }}</a></li>
```

It becomes:

```html
          <li class="nav-item"><a class="nav-link" href="{% url 'edit_profile' %}">{{ request.session.name }} <span class="badge bg-secondary">{{ request.session.role|title }}</span></a></li>
```

- [ ] **Step 1: Write the failing test**

Append to `dtmanager/users/tests.py` (inside `DashboardViewTests`):

```python
    def test_navbar_shows_role_badge(self):
        self._login_as(self.manager)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, '<span class="badge bg-secondary">Manager</span>')

        self._login_as(self.member)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, '<span class="badge bg-secondary">Member</span>')

        self._login_as(self.admin)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, '<span class="badge bg-secondary">Admin</span>')
```

- [ ] **Step 2: Run test to verify it fails**

Run:
```
python manage.py test users.tests.DashboardViewTests.test_navbar_shows_role_badge -v 2
```
Expected: FAIL — no role badge in the nav yet.

- [ ] **Step 3: Apply the one-line nav change to every authenticated template**

In each of the following 13 files, find the line:

```html
          <li class="nav-item"><a class="nav-link" href="{% url 'edit_profile' %}">{{ request.session.name }}</a></li>
```

and replace it with:

```html
          <li class="nav-item"><a class="nav-link" href="{% url 'edit_profile' %}">{{ request.session.name }} <span class="badge bg-secondary">{{ request.session.role|title }}</span></a></li>
```

Files to update:
- `dtmanager/users/templates/users/dashboard.html`
- `dtmanager/users/templates/users/team_list.html`
- `dtmanager/users/templates/users/team_detail.html`
- `dtmanager/users/templates/users/team_create.html`
- `dtmanager/users/templates/users/team_add_member.html`
- `dtmanager/users/templates/users/edit_profile.html`
- `dtmanager/projects/templates/projects/project_list.html`
- `dtmanager/projects/templates/projects/project_detail.html`
- `dtmanager/projects/templates/projects/project_create.html`
- `dtmanager/projects/templates/projects/project_edit.html`
- `dtmanager/tasks/templates/tasks/task_detail.html`
- `dtmanager/tasks/templates/tasks/task_create.html`
- `dtmanager/tasks/templates/tasks/task_edit.html`

- [ ] **Step 4: Run test to verify it passes**

Run:
```
python manage.py test users.tests.DashboardViewTests.test_navbar_shows_role_badge -v 2
```
Expected: PASS.

Also run the full suite: `python manage.py test -v 2` — expected **77 tests total** (76 prior + 1 new), all passing, confirming the repeated template edit didn't break any other page.

- [ ] **Step 5: Commit**

```bash
git add dtmanager/users/templates dtmanager/projects/templates dtmanager/tasks/templates dtmanager/users/tests.py
git commit -m "Show current user's role badge in the navbar"
```

---

### Task 6: Admin in-app tooling — Manage Users page

**Files:**
- Modify: `dtmanager/users/views.py` (new `AdminUserListView`, `AdminUserRoleUpdateView`)
- Modify: `dtmanager/users/urls.py`
- Create: `dtmanager/users/templates/users/manage_users.html`
- Modify: `dtmanager/users/templates/users/dashboard.html` (admin section link)
- Modify: all 13 templates from Task 5 plus `manage_users.html` itself (admin-only nav link) — 14 files total
- Modify: `dtmanager/users/tests.py`

Deliberately **not included**: deleting users from this page. `Project.created_by` and `Task.created_by` are `on_delete=CASCADE`, so deleting a `User` silently deletes everything they created — that stays confined to Django admin's own delete-confirmation flow at `/admin/`, not duplicated here.

- [ ] **Step 1: Write the failing tests**

Append to `dtmanager/users/tests.py` (new test class, e.g. after `TeamViewTests`):

```python
class AdminUserManagementTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create(name='Admin', email='admin5@example.com', password='x', role='admin')
        self.manager = User.objects.create(name='Mgr', email='mgr5@example.com', password='x', role='manager')

    def _login_as(self, user):
        session = self.client.session
        session['user_id'] = user.id
        session['role'] = user.role
        session.save()

    def test_admin_can_view_manage_users_page(self):
        self._login_as(self.admin)
        response = self.client.get(reverse('admin_user_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Mgr')

    def test_non_admin_cannot_view_manage_users_page(self):
        self._login_as(self.manager)
        response = self.client.get(reverse('admin_user_list'))
        self.assertRedirects(response, reverse('login'))

    def test_admin_can_change_user_role(self):
        self._login_as(self.admin)
        response = self.client.post(reverse('admin_user_role_update', args=[self.manager.id]), {
            'role': 'admin',
        })
        self.assertRedirects(response, reverse('admin_user_list'))
        self.manager.refresh_from_db()
        self.assertEqual(self.manager.role, 'admin')

    def test_admin_role_update_rejects_invalid_role(self):
        self._login_as(self.admin)
        response = self.client.post(reverse('admin_user_role_update', args=[self.manager.id]), {
            'role': 'not-a-real-role',
        })
        self.assertRedirects(response, reverse('admin_user_list'))
        self.manager.refresh_from_db()
        self.assertEqual(self.manager.role, 'manager')
```

- [ ] **Step 2: Run tests to verify they fail**

Run:
```
python manage.py test users.tests.AdminUserManagementTests -v 2
```
Expected: FAIL with `NoReverseMatch` — `admin_user_list`/`admin_user_role_update` don't exist yet.

- [ ] **Step 3: Add the views**

In `dtmanager/users/views.py`, add these two classes at the end of the file:

```python
class AdminUserListView(RoleRequiredMixin, View):
    allowed_roles = ['admin']
    template_name = 'users/manage_users.html'

    def get(self, request):
        users = User.objects.all().order_by('name')
        return render(request, self.template_name, {'users': users})


class AdminUserRoleUpdateView(RoleRequiredMixin, View):
    allowed_roles = ['admin']

    def post(self, request, user_id):
        user = get_object_or_404(User, id=user_id)
        role = request.POST.get('role')
        if role not in dict(User.ROLE_CHOICES):
            messages.error(request, 'Invalid role.')
            return redirect('admin_user_list')
        user.role = role
        user.save()
        messages.success(request, f"{user.name}'s role updated to {role}.")
        return redirect('admin_user_list')
```

- [ ] **Step 4: Wire up the urls**

In `dtmanager/users/urls.py`, add to `urlpatterns`:

```python
    path('manage/', views.AdminUserListView.as_view(), name='admin_user_list'),
    path('manage/<int:user_id>/role/', views.AdminUserRoleUpdateView.as_view(), name='admin_user_role_update'),
```

- [ ] **Step 5: Write the template**

Create `dtmanager/users/templates/users/manage_users.html`:

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>TaskSphere | Manage Users</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
</head>
<body>
  <nav class="navbar navbar-expand-lg navbar-dark bg-dark">
    <div class="container-fluid">
      <a class="navbar-brand" href="{% url 'index' %}">TaskSphere</a>
      <div class="collapse navbar-collapse">
        <ul class="navbar-nav ms-auto">
          <li class="nav-item"><a class="nav-link" href="{% url 'dashboard' %}">Dashboard</a></li>
          <li class="nav-item"><a class="nav-link" href="{% url 'team_list' %}">Teams</a></li>
          <li class="nav-item"><a class="nav-link" href="{% url 'project_list' %}">Projects</a></li>
          {% if request.session.role == 'admin' %}
            <li class="nav-item"><a class="nav-link" href="{% url 'admin_user_list' %}">Manage Users</a></li>
          {% endif %}
          <li class="nav-item"><a class="nav-link" href="{% url 'edit_profile' %}">{{ request.session.name }} <span class="badge bg-secondary">{{ request.session.role|title }}</span></a></li>
          <li class="nav-item"><a class="nav-link" href="{% url 'logout' %}">Logout</a></li>
        </ul>
      </div>
    </div>
  </nav>
  <main class="container mt-4">
    {% if messages %}
      {% for message in messages %}
        <div class="alert alert-{{ message.tags }}">{{ message }}</div>
      {% endfor %}
    {% endif %}
    <a href="{% url 'dashboard' %}" class="d-inline-block mb-2">&larr; Back to Dashboard</a>
    <h2>Manage Users</h2>
    <table class="table table-striped">
      <thead><tr><th>Name</th><th>Email</th><th>Role</th></tr></thead>
      <tbody>
        {% for user in users %}
          <tr>
            <td>{{ user.name }}</td>
            <td>{{ user.email }}</td>
            <td>
              <form method="post" action="{% url 'admin_user_role_update' user.id %}" class="d-flex gap-2">
                {% csrf_token %}
                <select name="role" class="form-select form-select-sm w-auto">
                  <option value="admin" {% if user.role == 'admin' %}selected{% endif %}>Admin</option>
                  <option value="manager" {% if user.role == 'manager' %}selected{% endif %}>Manager</option>
                  <option value="member" {% if user.role == 'member' %}selected{% endif %}>Member</option>
                </select>
                <button type="submit" class="btn btn-sm btn-outline-primary">Save</button>
              </form>
            </td>
          </tr>
        {% empty %}
          <tr><td colspan="3">No users yet.</td></tr>
        {% endfor %}
      </tbody>
    </table>
  </main>
</body>
</html>
```

- [ ] **Step 6: Run tests to verify they pass**

Run:
```
python manage.py test users.tests.AdminUserManagementTests -v 2
```
Expected: PASS (4 tests).

- [ ] **Step 7: Add an admin-only "Manage Users" nav link to the other 13 templates, and a dashboard admin-section link**

In each of the 13 templates listed in Task 5 (`dashboard.html`, `team_list.html`, `team_detail.html`, `team_create.html`, `team_add_member.html`, `edit_profile.html`, `project_list.html`, `project_detail.html`, `project_create.html`, `project_edit.html`, `task_detail.html`, `task_create.html`, `task_edit.html`), find:

```html
          <li class="nav-item"><a class="nav-link" href="{% url 'project_list' %}">Projects</a></li>
```

and replace it with:

```html
          <li class="nav-item"><a class="nav-link" href="{% url 'project_list' %}">Projects</a></li>
          {% if request.session.role == 'admin' %}
            <li class="nav-item"><a class="nav-link" href="{% url 'admin_user_list' %}">Manage Users</a></li>
          {% endif %}
```

In `dtmanager/users/templates/users/dashboard.html`, in the `{% if role == 'admin' %}` branch, replace:

```html
      <h4>All Projects</h4>
      <ul class="list-group mb-3">
        {% for project in projects %}
          <li class="list-group-item"><a href="{% url 'project_detail' project.id %}">{{ project.name }}</a></li>
        {% empty %}
          <li class="list-group-item">No projects yet.</li>
        {% endfor %}
      </ul>
    {% elif role == 'manager' %}
```

with:

```html
      <h4>All Projects</h4>
      <ul class="list-group mb-3">
        {% for project in projects %}
          <li class="list-group-item"><a href="{% url 'project_detail' project.id %}">{{ project.name }}</a></li>
        {% empty %}
          <li class="list-group-item">No projects yet.</li>
        {% endfor %}
      </ul>
      <a class="btn btn-secondary btn-sm" href="{% url 'admin_user_list' %}">Manage Users</a>
    {% elif role == 'manager' %}
```

- [ ] **Step 8: Run the full suite**

Run:
```
python manage.py test -v 2
```
Expected: PASS, **81 tests total** (77 prior + 4 new), no regressions from the repeated nav edits.

- [ ] **Step 9: Commit**

```bash
git add dtmanager/users/views.py dtmanager/users/urls.py dtmanager/users/templates dtmanager/projects/templates dtmanager/tasks/templates dtmanager/users/tests.py
git commit -m "Add in-app Manage Users page for admins"
```

---

### Task 7: General visual polish

**Files:**
- Modify: all 15 templates (14 from Tasks 5-6, plus `manage_users.html`) — add Bootstrap Icons CDN link
- Modify: `dtmanager/users/templates/users/team_list.html` (icons, empty state)
- Modify: `dtmanager/users/templates/users/team_detail.html` (icons, avatar initials, empty state)
- Modify: `dtmanager/projects/templates/projects/project_list.html` (icons, empty state)
- Modify: `dtmanager/projects/templates/projects/project_detail.html` (icons, badge colors, empty state)
- Modify: `dtmanager/tasks/templates/tasks/task_detail.html` (badge colors, avatar initials, empty states)
- Modify: `dtmanager/users/templates/users/dashboard.html` (badge colors)
- Modify: `dtmanager/users/tests.py`, `dtmanager/tasks/tests.py`

This task is pure presentation — no view/URL changes.

- [ ] **Step 1: Write the failing tests**

Append to `dtmanager/users/tests.py` (inside `DashboardViewTests`):

```python
    def test_dashboard_loads_bootstrap_icons(self):
        self._login_as(self.admin)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'bootstrap-icons')
```

Append to `dtmanager/users/tests.py` (inside `TeamViewTests`):

```python
    def test_team_list_empty_state_shows_create_cta_for_manager(self):
        self._login_as(self.manager)
        response = self.client.get(reverse('team_list'))
        self.assertContains(response, 'Create your first team')

    def test_team_detail_shows_avatar_initial_for_members(self):
        team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.manager, team=team, role='manager')
        self._login_as(self.manager)
        response = self.client.get(reverse('team_detail', args=[team.id]))
        self.assertContains(response, '>M<')
```

Priority badges only render on the task detail page (not the project list), so that coverage is added directly in `dtmanager/tasks/tests.py` below — no separate `projects/tests.py` addition is needed for this task.

Append to `dtmanager/tasks/tests.py` (inside `TaskViewTests`):

```python
    def test_high_priority_badge_uses_danger_color(self):
        task = Task.objects.create(title='Urgent', created_by=self.manager, project=self.project, priority='high')
        self._login_as(self.manager)
        response = self.client.get(reverse('task_detail', args=[task.id]))
        self.assertContains(response, 'bg-danger')

    def test_completed_status_badge_uses_success_color(self):
        task = Task.objects.create(title='Done', created_by=self.manager, project=self.project, status='completed')
        self._login_as(self.manager)
        response = self.client.get(reverse('task_detail', args=[task.id]))
        self.assertContains(response, 'bg-success')
```

- [ ] **Step 2: Run tests to verify they fail**

Run:
```
python manage.py test users.tests.DashboardViewTests.test_dashboard_loads_bootstrap_icons users.tests.TeamViewTests.test_team_list_empty_state_shows_create_cta_for_manager users.tests.TeamViewTests.test_team_detail_shows_avatar_initial_for_members tasks.tests.TaskViewTests.test_high_priority_badge_uses_danger_color tasks.tests.TaskViewTests.test_completed_status_badge_uses_success_color -v 2
```
Expected: all 5 FAIL — none of this markup exists yet.

- [ ] **Step 3: Add the Bootstrap Icons CDN link to every template's `<head>`**

In each of these 15 files, find the line:

```html
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
```

and add this line immediately after it:

```html
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.css">
```

Files: `dtmanager/users/templates/users/dashboard.html`, `team_list.html`, `team_detail.html`, `team_create.html`, `team_add_member.html`, `edit_profile.html`, `manage_users.html`, `dtmanager/projects/templates/projects/project_list.html`, `project_detail.html`, `project_create.html`, `project_edit.html`, `dtmanager/tasks/templates/tasks/task_detail.html`, `task_create.html`, `task_edit.html`, and `dtmanager/users/templates/users/index.html` (the one page that also needs it isn't authenticated-only, but gets it too for consistency since it shares the same visual language).

- [ ] **Step 4: Empty states + icons on `team_list.html`**

In `dtmanager/users/templates/users/team_list.html`, replace:

```html
        {% empty %}
          <tr><td colspan="2">No teams yet.</td></tr>
        {% endfor %}
```

with:

```html
        {% empty %}
          <tr>
            <td colspan="2" class="text-center text-muted py-4">
              <i class="bi bi-people display-6 d-block mb-2"></i>
              No teams yet.
              {% if request.session.role == 'manager' or request.session.role == 'admin' %}
                <br><a href="{% url 'team_create' %}" class="btn btn-sm btn-primary mt-2">Create your first team</a>
              {% endif %}
            </td>
          </tr>
        {% endfor %}
```

Also replace the "+ New Team" button:

```html
        <a class="btn btn-primary" href="{% url 'team_create' %}">+ New Team</a>
```

with:

```html
        <a class="btn btn-primary" href="{% url 'team_create' %}"><i class="bi bi-plus-lg"></i> New Team</a>
```

- [ ] **Step 5: Empty state + icons + avatar initials on `team_detail.html`**

In `dtmanager/users/templates/users/team_detail.html`, replace the member row:

```html
          <tr>
            <td>{{ membership.user.name }}</td>
```

with:

```html
          <tr>
            <td><span class="d-inline-flex align-items-center justify-content-center bg-primary text-white rounded-circle me-2" style="width: 28px; height: 28px; font-size: 0.85rem;">{{ membership.user.name|first|upper }}</span>{{ membership.user.name }}</td>
```

Replace the projects empty state:

```html
    <ul class="list-group">
      {% for project in projects %}
        <li class="list-group-item"><a href="{% url 'project_detail' project.id %}">{{ project.name }}</a></li>
      {% empty %}
        <li class="list-group-item">No projects yet.</li>
      {% endfor %}
    </ul>
```

with:

```html
    <ul class="list-group">
      {% for project in projects %}
        <li class="list-group-item"><a href="{% url 'project_detail' project.id %}">{{ project.name }}</a></li>
      {% empty %}
        <li class="list-group-item text-center text-muted py-4">
          <i class="bi bi-kanban display-6 d-block mb-2"></i>
          No projects yet.
        </li>
      {% endfor %}
    </ul>
```

Replace the "+ Add Member" and "+ New Project" buttons:

```html
      <a class="btn btn-secondary btn-sm" href="{% url 'team_add_member' team.id %}">+ Add Member</a>
```

with:

```html
      <a class="btn btn-secondary btn-sm" href="{% url 'team_add_member' team.id %}"><i class="bi bi-person-plus"></i> Add Member</a>
```

and:

```html
      <a class="btn btn-secondary btn-sm mb-2" href="{% url 'project_create' %}">+ New Project</a>
```

with:

```html
      <a class="btn btn-secondary btn-sm mb-2" href="{% url 'project_create' %}"><i class="bi bi-plus-lg"></i> New Project</a>
```

- [ ] **Step 6: Empty state + icon on `project_list.html`**

In `dtmanager/projects/templates/projects/project_list.html`, replace:

```html
        {% empty %}
          <tr><td colspan="3">No projects yet.</td></tr>
        {% endfor %}
```

with:

```html
        {% empty %}
          <tr>
            <td colspan="3" class="text-center text-muted py-4">
              <i class="bi bi-kanban display-6 d-block mb-2"></i>
              No projects yet.
              {% if request.session.role == 'manager' or request.session.role == 'admin' %}
                <br><a href="{% url 'project_create' %}" class="btn btn-sm btn-primary mt-2">Create your first project</a>
              {% endif %}
            </td>
          </tr>
        {% endfor %}
```

- [ ] **Step 7: Badge colors + empty state on `project_detail.html`**

In `dtmanager/projects/templates/projects/project_detail.html`, replace the task list (from Task 3's version):

```html
    <ul class="list-group">
      {% for task in tasks %}
        <li class="list-group-item">
          {% if task.status == 'completed' %}
            <del class="text-muted"><a class="text-muted" href="{% url 'task_detail' task.id %}">{{ task.title }}</a></del>
          {% else %}
            <a href="{% url 'task_detail' task.id %}">{{ task.title }}</a>
          {% endif %}
          <span class="badge bg-secondary">{{ task.get_status_display }}</span>
        </li>
      {% empty %}
        <li class="list-group-item">No tasks yet.</li>
      {% endfor %}
    </ul>
```

with:

```html
    <ul class="list-group">
      {% for task in tasks %}
        <li class="list-group-item">
          {% if task.status == 'completed' %}
            <del class="text-muted"><a class="text-muted" href="{% url 'task_detail' task.id %}">{{ task.title }}</a></del>
          {% else %}
            <a href="{% url 'task_detail' task.id %}">{{ task.title }}</a>
          {% endif %}
          <span class="badge {% if task.status == 'completed' %}bg-success{% elif task.status == 'in_progress' %}bg-info text-dark{% else %}bg-secondary{% endif %}">{{ task.get_status_display }}</span>
        </li>
      {% empty %}
        <li class="list-group-item text-center text-muted py-4">
          <i class="bi bi-list-task display-6 d-block mb-2"></i>
          No tasks yet.
        </li>
      {% endfor %}
    </ul>
```

- [ ] **Step 8: Badge colors + avatar initials + empty states on `task_detail.html`**

In `dtmanager/tasks/templates/tasks/task_detail.html`, replace the status badge in the header:

```html
      <span class="badge bg-secondary">{{ task.get_status_display }}</span>
      <span class="badge bg-info text-dark">{{ task.get_priority_display }} priority</span>
```

with:

```html
      <span class="badge {% if task.status == 'completed' %}bg-success{% elif task.status == 'in_progress' %}bg-info text-dark{% else %}bg-secondary{% endif %}">{{ task.get_status_display }}</span>
      <span class="badge {% if task.priority == 'high' %}bg-danger{% elif task.priority == 'medium' %}bg-warning text-dark{% else %}bg-secondary{% endif %}">{{ task.get_priority_display }} priority</span>
```

Replace the subtasks empty state:

```html
      {% empty %}
        <li class="list-group-item">No subtasks yet.</li>
      {% endfor %}
    </ul>
    {% if can_manage %}
      <form method="post" action="{% url 'subtask_create' task.id %}" class="d-flex gap-2 mb-4">
```

with:

```html
      {% empty %}
        <li class="list-group-item text-center text-muted py-3">
          <i class="bi bi-list-check d-block mb-1"></i>
          No subtasks yet.
        </li>
      {% endfor %}
    </ul>
    {% if can_manage %}
      <form method="post" action="{% url 'subtask_create' task.id %}" class="d-flex gap-2 mb-4">
```

Replace the assigned-members row and its empty state:

```html
      {% for assignment in assignments %}
        <li class="list-group-item d-flex justify-content-between align-items-center">
          {{ assignment.user.name }}
          {% if can_manage %}
            <form method="post" action="{% url 'task_unassign' task.id assignment.user.id %}">
              {% csrf_token %}
              <button type="submit" class="btn btn-sm btn-outline-danger">Unassign</button>
            </form>
          {% endif %}
        </li>
      {% empty %}
        <li class="list-group-item">No one assigned yet.</li>
      {% endfor %}
```

with:

```html
      {% for assignment in assignments %}
        <li class="list-group-item d-flex justify-content-between align-items-center">
          <span><span class="d-inline-flex align-items-center justify-content-center bg-primary text-white rounded-circle me-2" style="width: 28px; height: 28px; font-size: 0.85rem;">{{ assignment.user.name|first|upper }}</span>{{ assignment.user.name }}</span>
          {% if can_manage %}
            <form method="post" action="{% url 'task_unassign' task.id assignment.user.id %}">
              {% csrf_token %}
              <button type="submit" class="btn btn-sm btn-outline-danger">Unassign</button>
            </form>
          {% endif %}
        </li>
      {% empty %}
        <li class="list-group-item text-center text-muted py-3">
          <i class="bi bi-person-x d-block mb-1"></i>
          No one assigned yet.
        </li>
      {% endfor %}
```

- [ ] **Step 9: Badge colors on `dashboard.html`**

In `dtmanager/users/templates/users/dashboard.html`, replace the assigned-tasks status badge (from Task 3's version):

```html
            <span class="badge bg-secondary">{{ task.get_status_display }}</span>
```

with:

```html
            <span class="badge {% if task.status == 'completed' %}bg-success{% elif task.status == 'in_progress' %}bg-info text-dark{% else %}bg-secondary{% endif %}">{{ task.get_status_display }}</span>
```

- [ ] **Step 10: Run tests to verify they pass**

Run:
```
python manage.py test users.tests projects.tests tasks.tests -v 2
```
Expected: PASS, **86 tests total** (81 prior + 5 new).

Also run the full suite: `python manage.py test -v 2` — confirm no regressions.

- [ ] **Step 11: Commit**

```bash
git add dtmanager/users/templates dtmanager/projects/templates dtmanager/tasks/templates dtmanager/users/tests.py dtmanager/tasks/tests.py
git commit -m "Add icons, color-coded badges, avatar initials, and friendlier empty states"
```

---

### Task 8: Final verification

**Files:** none (verification only)

- [ ] **Step 1: Run the full automated test suite**

Run (from `dtmanager/`): `python manage.py test -v 2`
Expected: **86 tests, all PASS**, `System check identified no issues (0 silenced)` when also running `python manage.py check`.

- [ ] **Step 2: Manual smoke test of the new UX**

Start the server: `python manage.py runserver` (from `dtmanager/`)

Walk through, in a browser:
1. Log in as a manager. Click a project's Delete button — confirm the modal appears with the project's name, Cancel closes it without deleting, and clicking Delete in the modal actually deletes the project.
2. On a team detail page, click "Add Member" — confirm it's a dropdown of users (not a text field), and that a user already on the team doesn't appear in the list.
3. Mark a task "Completed" — confirm it gets a strikethrough and sinks below other tasks on the project and dashboard pages.
4. Add a reminder with a past date/time — confirm it shows a red "Overdue" badge; add one in the future — confirm "Upcoming" (blue).
5. Confirm your role badge (Admin/Manager/Member) shows next to your name in the navbar on every page.
6. Log in as an admin, visit "Manage Users" from the nav, change a user's role, confirm it takes effect (e.g. that user's dashboard now reflects the new role on their next login).
7. Confirm icons appear on nav links and buttons, priority/status badges are color-coded, and an empty teams/projects list shows the friendlier empty state with a "Create your first..." button.

- [ ] **Step 3: Report any issues found**

If the manual walkthrough finds anything broken, fix it and add a regression test before considering this plan complete.
