# Stored Procedures & Views Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Satisfy the CCS630Q requirement (3 transactions via Stored Procedure excluding login/register, 2 views) by adding 3 MySQL stored procedures + 2 views via Django migration, and wiring them into real task/project write flows instead of plain ORM calls.

**Architecture:** One new migration in the `tasks` app adds the procedures/views with `RunSQL` (reversible). `tasks/views.py` and `projects/views.py` call the procedures/views via `django.db.connection.cursor()` (`callproc` for procedures that return a value, `execute("CALL ...")` for the cascade delete, `execute("SELECT * FROM vw_...")` for views). Two templates gain small additions to surface view data.

**Tech Stack:** Django 5.2, MySQL (mysqlclient driver), existing `TestCase`-based test suite in `tasks/tests.py` and `projects/tests.py`.

**Prerequisite:** MySQL must be running and reachable at the host/port in `dtmanager/dtmanager/settings.py` (`127.0.0.1:3307` as of this writing) — stored procedures/views are MySQL-specific and Django's test runner will create/migrate a real test DB against that server. Verify before starting:

```bash
cd dtmanager
python manage.py dbshell -c "SELECT 1;"
```

If this fails to connect, start MySQL first — none of the steps below will work otherwise.

---

### Task 1: Migration — stored procedures + views

**Files:**
- Create: `dtmanager/tasks/migrations/0002_stored_procedures_and_views.py`
- Modify: `dtmanager/tasks/tests.py` (add test class at end of file)

- [ ] **Step 1: Write the failing test**

Add to the end of `dtmanager/tasks/tests.py`:

```python
from django.db import connection


class StoredProcedureSetupTests(TestCase):
    def test_procedures_and_views_exist(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT ROUTINE_NAME FROM information_schema.ROUTINES "
                "WHERE ROUTINE_SCHEMA = DATABASE() AND ROUTINE_TYPE = 'PROCEDURE' "
                "AND ROUTINE_NAME IN (%s, %s, %s)",
                ['sp_create_task_with_reminder', 'sp_assign_user_to_task', 'sp_delete_task_cascade'],
            )
            procedures = {row[0] for row in cursor.fetchall()}

            cursor.execute(
                "SELECT TABLE_NAME FROM information_schema.VIEWS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN (%s, %s)",
                ['vw_project_summary', 'vw_user_task_load'],
            )
            views = {row[0] for row in cursor.fetchall()}

        self.assertEqual(procedures, {
            'sp_create_task_with_reminder', 'sp_assign_user_to_task', 'sp_delete_task_cascade',
        })
        self.assertEqual(views, {'vw_project_summary', 'vw_user_task_load'})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd dtmanager && python manage.py test tasks.tests.StoredProcedureSetupTests -v 2`
Expected: FAIL — `procedures` and `views` are empty sets, assertion fails.

- [ ] **Step 3: Write the migration**

Create `dtmanager/tasks/migrations/0002_stored_procedures_and_views.py`:

```python
from django.db import migrations

CREATE_SP_CREATE_TASK_WITH_REMINDER = """
CREATE PROCEDURE sp_create_task_with_reminder(
  IN p_title VARCHAR(100), IN p_description TEXT, IN p_due_date DATE,
  IN p_status VARCHAR(20), IN p_priority VARCHAR(10),
  IN p_created_by_id INT, IN p_project_id INT
)
BEGIN
  DECLARE v_task_id INT;
  DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
  START TRANSACTION;
  INSERT INTO tasks_task (title, description, due_date, status, priority, created_at, updated_at, created_by_id, project_id)
  VALUES (p_title, p_description, p_due_date, p_status, p_priority, NOW(), NOW(), p_created_by_id, p_project_id);
  SET v_task_id = LAST_INSERT_ID();
  IF p_due_date IS NOT NULL THEN
    INSERT INTO tasks_reminder (task_id, reminder_time, reminder_type)
    VALUES (v_task_id, TIMESTAMP(p_due_date), 'popup');
  END IF;
  COMMIT;
  SELECT v_task_id AS task_id;
END
"""

CREATE_SP_ASSIGN_USER_TO_TASK = """
CREATE PROCEDURE sp_assign_user_to_task(IN p_task_id INT, IN p_user_id INT, IN p_team_id INT)
BEGIN
  DECLARE v_count INT;
  DECLARE v_result VARCHAR(20);
  DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
  START TRANSACTION;
  SELECT COUNT(*) INTO v_count FROM users_teammembership WHERE user_id = p_user_id AND team_id = p_team_id;
  IF v_count = 0 THEN
    SET v_result = 'NOT_MEMBER';
    ROLLBACK;
  ELSE
    INSERT IGNORE INTO tasks_taskassignment (task_id, user_id, assigned_at) VALUES (p_task_id, p_user_id, NOW());
    SET v_result = 'OK';
    COMMIT;
  END IF;
  SELECT v_result AS result;
END
"""

CREATE_SP_DELETE_TASK_CASCADE = """
CREATE PROCEDURE sp_delete_task_cascade(IN p_task_id INT)
BEGIN
  DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
  START TRANSACTION;
  DELETE FROM tasks_reminder WHERE task_id = p_task_id;
  DELETE FROM tasks_subtask WHERE task_id = p_task_id;
  DELETE FROM tasks_taskassignment WHERE task_id = p_task_id;
  DELETE FROM tasks_task WHERE id = p_task_id;
  COMMIT;
END
"""

CREATE_VIEW_PROJECT_SUMMARY = """
CREATE VIEW vw_project_summary AS
SELECT p.id AS project_id, p.name AS project_name, t.name AS team_name,
  COUNT(tk.id) AS total_tasks,
  SUM(CASE WHEN tk.status='pending' THEN 1 ELSE 0 END) AS pending_tasks,
  SUM(CASE WHEN tk.status='in_progress' THEN 1 ELSE 0 END) AS in_progress_tasks,
  SUM(CASE WHEN tk.status='completed' THEN 1 ELSE 0 END) AS completed_tasks
FROM projects_project p
LEFT JOIN users_team t ON p.team_id = t.id
LEFT JOIN tasks_task tk ON tk.project_id = p.id
GROUP BY p.id, p.name, t.name
"""

CREATE_VIEW_USER_TASK_LOAD = """
CREATE VIEW vw_user_task_load AS
SELECT u.id AS user_id, u.name AS user_name,
  COUNT(ta.task_id) AS assigned_count,
  SUM(CASE WHEN tk.due_date < CURDATE() AND tk.status <> 'completed' THEN 1 ELSE 0 END) AS overdue_count
FROM users_user u
LEFT JOIN tasks_taskassignment ta ON ta.user_id = u.id
LEFT JOIN tasks_task tk ON tk.id = ta.task_id
GROUP BY u.id, u.name
"""


class Migration(migrations.Migration):

    dependencies = [
        ('tasks', '0001_initial'),
        ('projects', '0001_initial'),
        ('users', '0001_initial'),
    ]

    operations = [
        migrations.RunSQL(
            sql=CREATE_SP_CREATE_TASK_WITH_REMINDER,
            reverse_sql="DROP PROCEDURE IF EXISTS sp_create_task_with_reminder",
        ),
        migrations.RunSQL(
            sql=CREATE_SP_ASSIGN_USER_TO_TASK,
            reverse_sql="DROP PROCEDURE IF EXISTS sp_assign_user_to_task",
        ),
        migrations.RunSQL(
            sql=CREATE_SP_DELETE_TASK_CASCADE,
            reverse_sql="DROP PROCEDURE IF EXISTS sp_delete_task_cascade",
        ),
        migrations.RunSQL(
            sql=CREATE_VIEW_PROJECT_SUMMARY,
            reverse_sql="DROP VIEW IF EXISTS vw_project_summary",
        ),
        migrations.RunSQL(
            sql=CREATE_VIEW_USER_TASK_LOAD,
            reverse_sql="DROP VIEW IF EXISTS vw_user_task_load",
        ),
    ]
```

- [ ] **Step 4: Apply the migration to the dev DB and run the test**

Run:
```bash
cd dtmanager
python manage.py migrate tasks
python manage.py test tasks.tests.StoredProcedureSetupTests -v 2
```
Expected: migration applies cleanly, test PASSES.

- [ ] **Step 5: Commit**

```bash
git add dtmanager/tasks/migrations/0002_stored_procedures_and_views.py dtmanager/tasks/tests.py
git commit -m "Add stored procedures and views for task/project transactions"
```

---

### Task 2: Task creation uses `sp_create_task_with_reminder`

**Files:**
- Modify: `dtmanager/tasks/views.py:1-9` (imports), `dtmanager/tasks/views.py:29-65` (`TaskCreateView.post`)
- Modify: `dtmanager/tasks/tests.py`

- [ ] **Step 1: Write the failing tests**

Add to `TaskViewTests` in `dtmanager/tasks/tests.py` (after `test_manager_can_create_task`):

```python
    def test_create_task_with_due_date_creates_default_reminder(self):
        self._login_as(self.manager)
        self.client.post(reverse('task_create', args=[self.project.id]), {
            'title': 'Ship release',
            'due_date': '2026-08-15',
            'status': 'pending',
            'priority': 'medium',
        })
        task = Task.objects.get(title='Ship release')
        reminder = Reminder.objects.get(task=task)
        self.assertEqual(reminder.reminder_type, 'popup')
        self.assertEqual(reminder.reminder_time.date().isoformat(), '2026-08-15')

    def test_create_task_without_due_date_creates_no_reminder(self):
        self._login_as(self.manager)
        self.client.post(reverse('task_create', args=[self.project.id]), {
            'title': 'No due date task',
            'status': 'pending',
            'priority': 'medium',
        })
        task = Task.objects.get(title='No due date task')
        self.assertFalse(Reminder.objects.filter(task=task).exists())
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd dtmanager && python manage.py test tasks.tests.TaskViewTests.test_create_task_with_due_date_creates_default_reminder tasks.tests.TaskViewTests.test_create_task_without_due_date_creates_no_reminder -v 2`
Expected: FAIL — no `Reminder` is created today (task creation is a plain ORM `create()` with no reminder logic).

- [ ] **Step 3: Rewrite `TaskCreateView.post` to call the stored procedure**

In `dtmanager/tasks/views.py`, add the import at the top (line 1-9 area):

```python
from django.db import connection
```

Replace the body of `TaskCreateView.post` (currently ends with the `Task.objects.create(...)` call and its `messages.success`/`redirect`) with:

```python
    def post(self, request, project_id):
        project = self._get_manageable_project(request, project_id)
        if project is None:
            return redirect('project_list')

        title = request.POST.get('title', '').strip()
        if not title:
            messages.error(request, 'Title is required.')
            return render(request, self.template_name, {'project': project})

        due_date_raw = request.POST.get('due_date')
        due_date = parse_date(due_date_raw) if due_date_raw else None
        if due_date_raw and due_date is None:
            messages.error(request, 'Invalid due date.')
            return render(request, self.template_name, {'project': project})

        status = request.POST.get('status') or 'pending'
        if status not in dict(Task.STATUS_CHOICES):
            messages.error(request, 'Invalid status.')
            return render(request, self.template_name, {'project': project})

        priority = request.POST.get('priority') or 'medium'
        if priority not in dict(Task.PRIORITY_CHOICES):
            messages.error(request, 'Invalid priority.')
            return render(request, self.template_name, {'project': project})

        with connection.cursor() as cursor:
            cursor.callproc('sp_create_task_with_reminder', [
                title,
                request.POST.get('description', '').strip(),
                due_date,
                status,
                priority,
                request.session['user_id'],
                project.id,
            ])
            task_id = cursor.fetchone()[0]

        messages.success(request, f'Task "{title}" created.')
        return redirect('task_detail', task_id=task_id)
```

- [ ] **Step 4: Run the full task test suite**

Run: `cd dtmanager && python manage.py test tasks -v 2`
Expected: all PASS, including the two new tests and the pre-existing `test_manager_can_create_task`, `test_create_rejects_invalid_priority`, `test_create_rejects_invalid_due_date`.

- [ ] **Step 5: Commit**

```bash
git add dtmanager/tasks/views.py dtmanager/tasks/tests.py
git commit -m "Create tasks via sp_create_task_with_reminder stored procedure"
```

---

### Task 3: Task assignment uses `sp_assign_user_to_task`

**Files:**
- Modify: `dtmanager/tasks/views.py:218-241` (`TaskAssignView.post`)
- Modify: `dtmanager/tasks/tests.py`

- [ ] **Step 1: Write the failing test**

Add to `TaskViewTests` in `dtmanager/tasks/tests.py` (after `test_manager_can_assign_and_unassign_task`):

```python
    def test_manager_cannot_assign_non_team_member(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        outsider = User.objects.create(name='Outsider', email='outsider@example.com', password='x', role='member')
        self._login_as(self.manager)

        response = self.client.post(reverse('task_assign', args=[task.id]), {'user_id': outsider.id})
        self.assertRedirects(response, reverse('task_detail', args=[task.id]))
        self.assertFalse(TaskAssignment.objects.filter(task=task, user=outsider).exists())
```

- [ ] **Step 2: Run test to verify it fails or passes for the wrong reason**

Run: `cd dtmanager && python manage.py test tasks.tests.TaskViewTests.test_manager_cannot_assign_non_team_member -v 2`

This currently passes under the existing ORM implementation (it already checks membership) — that's expected; it's a regression guard we're adding before swapping the implementation underneath it. Confirm it passes now, then proceed to the rewrite so it keeps passing afterward.

- [ ] **Step 3: Rewrite `TaskAssignView.post` to call the stored procedure**

In `dtmanager/tasks/views.py`, replace the `TaskAssignView` class body:

```python
class TaskAssignView(RoleRequiredMixin, View):
    allowed_roles = ['manager']

    def post(self, request, task_id):
        task = get_object_or_404(Task, id=task_id)
        if not _can_manage(request, task):
            messages.error(request, 'You do not have permission to assign that task.')
            return redirect('task_detail', task_id=task.id)

        try:
            user_id = int(request.POST.get('user_id'))
        except (TypeError, ValueError):
            messages.error(request, 'Invalid user selected.')
            return redirect('task_detail', task_id=task.id)

        with connection.cursor() as cursor:
            cursor.callproc('sp_assign_user_to_task', [task.id, user_id, task.project.team_id])
            result = cursor.fetchone()[0]

        if result == 'NOT_MEMBER':
            messages.error(request, "That user is not a member of this task's team.")
        else:
            messages.success(request, 'User assigned to task.')
        return redirect('task_detail', task_id=task.id)
```

- [ ] **Step 4: Run the full task test suite**

Run: `cd dtmanager && python manage.py test tasks -v 2`
Expected: all PASS, including `test_manager_cannot_assign_non_team_member`, `test_manager_can_assign_and_unassign_task`, `test_assign_rejects_non_numeric_user_id`.

- [ ] **Step 5: Commit**

```bash
git add dtmanager/tasks/views.py dtmanager/tasks/tests.py
git commit -m "Assign tasks via sp_assign_user_to_task stored procedure"
```

---

### Task 4: Task deletion uses `sp_delete_task_cascade`

**Files:**
- Modify: `dtmanager/tasks/views.py:153-164` (`TaskDeleteView.post`)
- Modify: `dtmanager/tasks/tests.py`

- [ ] **Step 1: Write the failing test**

Add to `TaskViewTests` in `dtmanager/tasks/tests.py` (after `test_manager_can_delete_task`):

```python
    def test_delete_task_removes_subtasks_assignments_and_reminders(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        Subtask.objects.create(task=task, title='Sub 1')
        TaskAssignment.objects.create(task=task, user=self.member)
        Reminder.objects.create(task=task, reminder_time='2026-08-01 09:00:00', reminder_type='popup')
        self._login_as(self.manager)

        self.client.post(reverse('task_delete', args=[task.id]))

        self.assertFalse(Task.objects.filter(id=task.id).exists())
        self.assertFalse(Subtask.objects.filter(task_id=task.id).exists())
        self.assertFalse(TaskAssignment.objects.filter(task_id=task.id).exists())
        self.assertFalse(Reminder.objects.filter(task_id=task.id).exists())
```

- [ ] **Step 2: Run test to verify it passes under the current ORM cascade (baseline)**

Run: `cd dtmanager && python manage.py test tasks.tests.TaskViewTests.test_delete_task_removes_subtasks_assignments_and_reminders -v 2`

This passes today via Django's `on_delete=CASCADE`. It's a regression guard for the upcoming swap to the stored procedure — confirm it passes now, then proceed.

- [ ] **Step 3: Rewrite `TaskDeleteView.post` to call the stored procedure**

In `dtmanager/tasks/views.py`, replace the `TaskDeleteView` class body:

```python
class TaskDeleteView(RoleRequiredMixin, View):
    allowed_roles = ['manager']

    def post(self, request, task_id):
        task = get_object_or_404(Task, id=task_id)
        if not _can_manage(request, task):
            messages.error(request, 'You do not have permission to delete that task.')
            return redirect('task_detail', task_id=task.id)
        project_id = task.project_id
        with connection.cursor() as cursor:
            cursor.execute('CALL sp_delete_task_cascade(%s)', [task.id])
        messages.success(request, 'Task deleted.')
        return redirect('project_detail', project_id=project_id)
```

- [ ] **Step 4: Run the full task test suite**

Run: `cd dtmanager && python manage.py test tasks -v 2`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add dtmanager/tasks/views.py dtmanager/tasks/tests.py
git commit -m "Delete tasks via sp_delete_task_cascade stored procedure"
```

---

### Task 5: Project list shows task-status counts from `vw_project_summary`

**Files:**
- Modify: `dtmanager/projects/views.py:1-21` (imports + `ProjectListView`)
- Modify: `dtmanager/projects/templates/projects/project_list.html:40-61`
- Modify: `dtmanager/projects/tests.py`

- [ ] **Step 1: Write the failing test**

Add to `ProjectViewTests` in `dtmanager/projects/tests.py` (after `test_project_list_scoped_to_own_teams`):

```python
    def test_project_list_shows_task_status_counts(self):
        from tasks.models import Task
        project = Project.objects.create(name='Countable', created_by=self.manager, team=self.team)
        Task.objects.create(title='P1', created_by=self.manager, project=project, status='pending')
        Task.objects.create(title='P2', created_by=self.manager, project=project, status='pending')
        Task.objects.create(title='C1', created_by=self.manager, project=project, status='completed')

        self._login_as(self.manager)
        response = self.client.get(reverse('project_list'))
        content = response.content.decode()

        self.assertIn('Countable', content)
        row_start = content.index('Countable')
        row = content[row_start:row_start + 400]
        self.assertIn('2', row)
        self.assertIn('1', row)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd dtmanager && python manage.py test projects.tests.ProjectViewTests.test_project_list_shows_task_status_counts -v 2`
Expected: FAIL — `project_list.html` currently has no status count columns.

- [ ] **Step 3: Update `ProjectListView` to attach summary counts**

In `dtmanager/projects/views.py`, add the import at the top:

```python
from django.db import connection
```

Replace `ProjectListView`:

```python
class ProjectListView(LoginRequiredMixin, View):
    template_name = 'projects/project_list.html'

    def get(self, request):
        role = request.session.get('role')
        if role == 'admin':
            projects = list(Project.objects.select_related('team').all().order_by('-created_at'))
        else:
            projects = list(Project.objects.select_related('team').filter(
                team__teammembership__user_id=request.session['user_id']
            ).distinct().order_by('-created_at'))

        self._attach_task_summaries(projects)
        return render(request, self.template_name, {'projects': projects})

    def _attach_task_summaries(self, projects):
        default_summary = {'pending': 0, 'in_progress': 0, 'completed': 0}
        if not projects:
            return
        ids = [p.id for p in projects]
        placeholders = ','.join(['%s'] * len(ids))
        with connection.cursor() as cursor:
            cursor.execute(
                f'SELECT project_id, pending_tasks, in_progress_tasks, completed_tasks '
                f'FROM vw_project_summary WHERE project_id IN ({placeholders})',
                ids,
            )
            summaries = {
                row[0]: {'pending': row[1], 'in_progress': row[2], 'completed': row[3]}
                for row in cursor.fetchall()
            }
        for project in projects:
            project.task_summary = summaries.get(project.id, default_summary)
```

- [ ] **Step 4: Add status count columns to the template**

In `dtmanager/projects/templates/projects/project_list.html`, replace the `<table>` block (lines 40-61):

```html
    <table class="table table-striped">
      <thead><tr><th>Name</th><th>Team</th><th>Created</th><th>Pending</th><th>In Progress</th><th>Completed</th></tr></thead>
      <tbody>
        {% for project in projects %}
          <tr>
            <td><a href="{% url 'project_detail' project.id %}">{{ project.name }}</a></td>
            <td>{{ project.team.name }}</td>
            <td>{{ project.created_at|date:"Y-m-d" }}</td>
            <td><span class="badge bg-secondary">{{ project.task_summary.pending }}</span></td>
            <td><span class="badge bg-info text-dark">{{ project.task_summary.in_progress }}</span></td>
            <td><span class="badge bg-success">{{ project.task_summary.completed }}</span></td>
          </tr>
        {% empty %}
          <tr>
            <td colspan="6" class="text-center text-muted py-4">
              <i class="bi bi-kanban display-6 d-block mb-2"></i>
              No projects yet.
              {% if request.session.role == 'manager' or request.session.role == 'admin' %}
                <br><a href="{% url 'project_create' %}" class="btn btn-sm btn-primary mt-2">Create your first project</a>
              {% endif %}
            </td>
          </tr>
        {% endfor %}
      </tbody>
    </table>
```

- [ ] **Step 5: Run the full projects test suite**

Run: `cd dtmanager && python manage.py test projects -v 2`
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add dtmanager/projects/views.py dtmanager/projects/templates/projects/project_list.html dtmanager/projects/tests.py
git commit -m "Show per-status task counts on project list via vw_project_summary"
```

---

### Task 6: Project detail shows team workload from `vw_user_task_load`

**Files:**
- Modify: `dtmanager/projects/views.py:1-9` (imports), `dtmanager/projects/views.py:70-101` (`ProjectDetailView.get`)
- Modify: `dtmanager/projects/templates/projects/project_detail.html:44-46`
- Modify: `dtmanager/projects/tests.py`

- [ ] **Step 1: Write the failing test**

Add to `ProjectViewTests` in `dtmanager/projects/tests.py` (after `test_completed_tasks_sort_to_bottom_and_show_strikethrough`):

```python
    def test_project_detail_shows_team_workload(self):
        from tasks.models import Task, TaskAssignment
        project = Project.objects.create(name='Workload Test', created_by=self.manager, team=self.team)
        task = Task.objects.create(
            title='Overdue task', created_by=self.manager, project=project,
            status='pending', due_date='2020-01-01',
        )
        TaskAssignment.objects.create(task=task, user=self.member)

        self._login_as(self.manager)
        response = self.client.get(reverse('project_detail', args=[project.id]))
        content = response.content.decode()

        self.assertIn('Mem', content)
        self.assertIn('1 assigned', content)
        self.assertIn('1 overdue', content)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd dtmanager && python manage.py test projects.tests.ProjectViewTests.test_project_detail_shows_team_workload -v 2`
Expected: FAIL — `project_detail.html` has no workload section yet.

- [ ] **Step 3: Update `ProjectDetailView` to fetch workload data**

`from django.db import connection` was already added to `dtmanager/projects/views.py` in Task 5 — no new import needed here.

In `ProjectDetailView.get`, after the `context = {...}` block currently at the end of the method, add workload fetching and include it in context. Replace the tail of `ProjectDetailView.get` (from `context = {` to the final `return render(...)`) with:

```python
        context = {
            'project': project,
            'tasks': tasks,
            'can_manage': can_manage,
            'workload': self._workload(project),
        }
        return render(request, self.template_name, context)

    def _workload(self, project):
        if project.team_id is None:
            return []
        member_ids = list(
            TeamMembership.objects.filter(team_id=project.team_id).values_list('user_id', flat=True)
        )
        if not member_ids:
            return []
        placeholders = ','.join(['%s'] * len(member_ids))
        with connection.cursor() as cursor:
            cursor.execute(
                f'SELECT user_id, user_name, assigned_count, overdue_count '
                f'FROM vw_user_task_load WHERE user_id IN ({placeholders}) ORDER BY user_name',
                member_ids,
            )
            rows = cursor.fetchall()
        return [
            {'user_id': row[0], 'user_name': row[1], 'assigned_count': row[2], 'overdue_count': row[3]}
            for row in rows
        ]
```

- [ ] **Step 4: Add the Team Workload section to the template**

In `dtmanager/projects/templates/projects/project_detail.html`, after the `Team:` line (line 45, `<p class="text-muted">Team: ...</p>`) and before `<h4 class="mt-4">Tasks</h4>`, insert:

```html
    <h4 class="mt-4">Team Workload</h4>
    <ul class="list-group mb-4">
      {% for member in workload %}
        <li class="list-group-item d-flex justify-content-between align-items-center">
          {{ member.user_name }}
          <span>
            <span class="badge bg-secondary">{{ member.assigned_count }} assigned</span>
            {% if member.overdue_count %}<span class="badge bg-danger">{{ member.overdue_count }} overdue</span>{% endif %}
          </span>
        </li>
      {% empty %}
        <li class="list-group-item text-center text-muted py-3">No team members yet.</li>
      {% endfor %}
    </ul>
```

- [ ] **Step 5: Run the full projects test suite**

Run: `cd dtmanager && python manage.py test projects -v 2`
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add dtmanager/projects/views.py dtmanager/projects/templates/projects/project_detail.html dtmanager/projects/tests.py
git commit -m "Show team workload on project detail via vw_user_task_load"
```

---

### Task 7: Full regression pass

**Files:** none (verification only)

- [ ] **Step 1: Run the entire test suite**

Run: `cd dtmanager && python manage.py test -v 2`
Expected: all PASS (users, projects, tasks apps).

- [ ] **Step 2: Manual smoke test in browser**

Run: `cd dtmanager && python manage.py runserver`
- Log in as a manager, create a task with a due date on a project → confirm a popup reminder appears in the task detail's Reminders list.
- Assign a non-team-member (if reachable via API/shell) or confirm normal assignment still works and shows in Assigned Members.
- Delete a task that has a subtask, assignment, and reminder → confirm it's gone and no errors.
- Visit the project list → confirm Pending/In Progress/Completed columns show correct counts.
- Visit a project detail page → confirm Team Workload section lists members with assigned/overdue counts.

No commit for this task — verification only.
