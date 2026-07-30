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
    -- Stored as a naive UTC timestamp, matching settings.TIME_ZONE='UTC'.
    -- Bypasses Reminder.save()'s make_aware() normalization (ORM-created
    -- reminders go through that instead) -- if TIME_ZONE ever changes,
    -- this and the ORM path would need to be reconciled.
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
