# Stored Procedures & Views (CCS630Q requirement)

## Purpose

Course requirement (CCS630Q_2025_2026): 3 transactions implemented using Stored Procedures (excluding login/register), and 2 views. Currently all writes go through plain Django ORM — no SPs or views exist in the DB. This spec adds them and wires them into real app flows (not a standalone demo page), so the DB layer is genuinely exercised during normal use.

## Scope

- MySQL stored procedures + views, added via a Django migration (`RunSQL`, reversible with `DROP PROCEDURE`/`DROP VIEW`).
- Existing Django models/tables are unchanged — procs/views operate on current schema (`tasks_task`, `tasks_reminder`, `tasks_taskassignment`, `tasks_subtask`, `projects_project`, `users_team`, `users_teammembership`, `users_user`).
- Three existing view flows in `tasks/views.py` are rewritten to call the SPs instead of ORM `create()`/`delete()`. One view flow in `projects/views.py` is rewritten to query `vw_project_summary`. `project_detail.html` gains a new "Team Workload" section sourced from `vw_user_task_load`.

## Stored Procedures

### 1. `sp_create_task_with_reminder`

Replaces `TaskCreateView.post`'s `Task.objects.create(...)`. Inserts the task; if `due_date` is set, also inserts a default popup `Reminder` at that date — both in one transaction. No UI change (form is unchanged); if the reminder insert fails, the task insert rolls back too.

```sql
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
```

### 2. `sp_assign_user_to_task`

Replaces `TaskAssignView.post`'s membership check + `TaskAssignment.objects.get_or_create(...)`. Atomically checks team membership then inserts the assignment — same check-then-act, but as a single DB transaction instead of two separate ORM round-trips.

```sql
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
```

`'NOT_MEMBER'` maps to the same `messages.error` the view already shows today; `'OK'` maps to the existing success message.

### 3. `sp_delete_task_cascade`

Replaces `TaskDeleteView.post`'s `task.delete()`. Deletes reminders, subtasks, and assignments before the task row, all in one transaction — if any step fails, nothing is deleted.

```sql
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
```

## Views

### 1. `vw_project_summary`

Per-project task counts by status, joined with team name. Replaces the per-row task counting that would otherwise happen in `ProjectListView`.

```sql
CREATE VIEW vw_project_summary AS
SELECT p.id AS project_id, p.name AS project_name, t.name AS team_name,
  COUNT(tk.id) AS total_tasks,
  SUM(CASE WHEN tk.status='pending' THEN 1 ELSE 0 END) AS pending_tasks,
  SUM(CASE WHEN tk.status='in_progress' THEN 1 ELSE 0 END) AS in_progress_tasks,
  SUM(CASE WHEN tk.status='completed' THEN 1 ELSE 0 END) AS completed_tasks
FROM projects_project p
LEFT JOIN users_team t ON p.team_id = t.id
LEFT JOIN tasks_task tk ON tk.project_id = p.id
GROUP BY p.id, p.name, t.name;
```

### 2. `vw_user_task_load`

Per-user assigned task count and overdue count (due date passed, not completed).

```sql
CREATE VIEW vw_user_task_load AS
SELECT u.id AS user_id, u.name AS user_name,
  COUNT(ta.task_id) AS assigned_count,
  SUM(CASE WHEN tk.due_date < CURDATE() AND tk.status <> 'completed' THEN 1 ELSE 0 END) AS overdue_count
FROM users_user u
LEFT JOIN tasks_taskassignment ta ON ta.user_id = u.id
LEFT JOIN tasks_task tk ON tk.id = ta.task_id
GROUP BY u.id, u.name;
```

## Django integration

Migration lives in the `tasks` app (touches `tasks`, `projects`, `users` tables — placed there since 2 of 3 SPs are task-centric). `RunSQL` with a reverse SQL that drops all 3 procedures and both views.

Call pattern — procedures that return a value end with a trailing `SELECT`, fetched via `callproc` + `fetchone()` (no OUT params, keeps mysqlclient usage simple):

```python
from django.db import connection

with connection.cursor() as cursor:
    cursor.callproc('sp_create_task_with_reminder', [title, description, due_date, status, priority, user_id, project.id])
    task_id = cursor.fetchone()[0]
```

`sp_delete_task_cascade` has no return value — plain `cursor.execute("CALL sp_delete_task_cascade(%s)", [task_id])`.

View queries use `cursor.execute("SELECT ... FROM vw_x WHERE ...")` + `cursor.fetchall()`, mapped into plain dicts/namedtuples for template context (views are read-only, no model needed).

### Files touched

- `dtmanager/tasks/migrations/000N_stored_procedures_and_views.py` (new)
- `dtmanager/tasks/views.py` — `TaskCreateView.post`, `TaskAssignView.post`, `TaskDeleteView.post`
- `dtmanager/projects/views.py` — `ProjectListView.get`
- `dtmanager/projects/templates/projects/project_detail.html` — new "Team Workload" section

## Error handling

- SP-level `EXIT HANDLER FOR SQLEXCEPTION` + `ROLLBACK` + `RESIGNAL` ensures any unexpected DB error aborts the whole transaction and re-raises to Django (surfaces as a normal 500 in dev, same as any other DB error today).
- `sp_assign_user_to_task`'s `'NOT_MEMBER'` result is an expected business-rule outcome, not an exception — handled same as today's `messages.error` branch.

## Testing

Django `TestCase`s hitting the view endpoints (not the SPs directly), asserting on DB state after:
- Task create with `due_date` set → `Task` row exists AND a `Reminder` row exists for it.
- Task create without `due_date` → `Task` row exists, no `Reminder` row.
- Assign non-team-member → no `TaskAssignment` row, error message shown.
- Assign team member → `TaskAssignment` row exists, success message shown.
- Delete task → task, its subtasks, assignments, and reminders are all gone.
- `ProjectListView` renders task-status counts matching `vw_project_summary`.
- `project_detail.html`'s workload section renders counts matching `vw_user_task_load`.

Requires a real MySQL test DB (SPs/views aren't supported by SQLite) — matches the project's existing MySQL-only setup.
