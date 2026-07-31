# TaskSphere (DTManager)

Django + MySQL task/project management app.

## Setup

```bash
git clone <repo-url>
cd DTManager
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
```

Requires MySQL running. Connection settings are in `dtmanager/dtmanager/settings.py`:

```
HOST: 127.0.0.1
PORT: 3307
USER: root
PASSWORD: root
NAME: dtmanagerdb
```

Create the database (adjust host/port/creds to match your MySQL, or edit `settings.py` to match yours):

```bash
mysql -h 127.0.0.1 -P 3307 -u root -proot -e "CREATE DATABASE dtmanagerdb;"
```

Run migrations and start the server:

```bash
cd dtmanager
python manage.py migrate
python manage.py runserver
```

`migrate` creates all tables and also sets up the stored procedures and views (see below) — no extra step needed.

## Stored procedures & views

Defined in `dtmanager/tasks/migrations/0002_stored_procedures_and_views.py`, applied to MySQL automatically by `migrate`.

**Procedures** (called via `connection.cursor()` in `dtmanager/tasks/views.py`):

| Procedure | Called from | Purpose |
|---|---|---|
| `sp_create_task_with_reminder` | `TaskCreateView.post` | Inserts task, and if a due date is set, also inserts a default popup reminder — one transaction |
| `sp_assign_user_to_task` | `TaskAssignView.post` | Checks team membership then inserts the assignment — one transaction |
| `sp_delete_task_cascade` | `TaskDeleteView.post` | Deletes reminders, subtasks, assignments, then the task — one transaction |

**Views:**

| View | Used in | Purpose |
|---|---|---|
| `vw_project_summary` | `projects/views.py` `ProjectListView` | Per-project task counts by status |
| `vw_user_task_load` | `projects/views.py` `ProjectDetailView` | Per-user assigned + overdue task counts |

### Viewing them in MySQL Workbench

Navigator → **Schemas** → `dtmanagerdb` → expand **Stored Procedures** / **Views**. Right-click an object → **Alter Procedure/View** to see its SQL body.

## Tests

```bash
cd dtmanager
python manage.py test
```

Requires a real MySQL connection (stored procedures/views aren't supported by SQLite).
