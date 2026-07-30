from datetime import datetime

from django.db import connection
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from users.models import User, Team, TeamMembership
from projects.models import Project
from tasks.models import Task, TaskAssignment, Subtask, Reminder


class TaskViewTests(TransactionTestCase):
    def setUp(self):
        self.manager = User.objects.create(name='Mgr', email='mgr@example.com', password='x', role='manager')
        self.member = User.objects.create(name='Mem', email='mem@example.com', password='x', role='member')
        self.other_member = User.objects.create(name='Mem2', email='mem2@example.com', password='x', role='member')

        self.team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.manager, team=self.team, role='manager')
        TeamMembership.objects.create(user=self.member, team=self.team, role='member')

        self.project = Project.objects.create(name='Website', created_by=self.manager, team=self.team)

    def _login_as(self, user):
        session = self.client.session
        session['user_id'] = user.id
        session['role'] = user.role
        session.save()

    def test_manager_can_create_task(self):
        self._login_as(self.manager)
        response = self.client.post(reverse('task_create', args=[self.project.id]), {
            'title': 'Build homepage',
            'description': 'Landing page',
            'status': 'pending',
            'priority': 'high',
        })
        task = Task.objects.get(title='Build homepage')
        self.assertRedirects(response, reverse('task_detail', args=[task.id]))
        self.assertEqual(task.created_by, self.manager)
        self.assertEqual(task.project, self.project)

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

    def test_member_cannot_create_task(self):
        self._login_as(self.member)
        response = self.client.post(reverse('task_create', args=[self.project.id]), {'title': 'Sneaky'})
        self.assertRedirects(response, reverse('login'))
        self.assertFalse(Task.objects.filter(title='Sneaky').exists())

    def test_outsider_cannot_view_task_detail(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.other_member)
        response = self.client.get(reverse('task_detail', args=[task.id]))
        self.assertRedirects(response, reverse('project_list'))

    def test_team_member_cannot_view_task_not_assigned_to_them(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.member)
        response = self.client.get(reverse('task_detail', args=[task.id]))
        self.assertRedirects(response, reverse('project_list'))

    def test_assigned_member_can_view_task_detail(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        TaskAssignment.objects.create(task=task, user=self.member)
        self._login_as(self.member)
        response = self.client.get(reverse('task_detail', args=[task.id]))
        self.assertEqual(response.status_code, 200)

    def test_manager_can_view_any_task_in_their_teams_project(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.manager)
        response = self.client.get(reverse('task_detail', args=[task.id]))
        self.assertEqual(response.status_code, 200)

    def test_assigned_member_can_update_status(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        TaskAssignment.objects.create(task=task, user=self.member)
        self._login_as(self.member)
        response = self.client.post(reverse('task_status_update', args=[task.id]), {'status': 'in_progress'})
        self.assertRedirects(response, reverse('task_detail', args=[task.id]))
        task.refresh_from_db()
        self.assertEqual(task.status, 'in_progress')

    def test_unassigned_member_cannot_update_status(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.member)
        response = self.client.post(reverse('task_status_update', args=[task.id]), {'status': 'in_progress'})
        self.assertRedirects(response, reverse('project_list'))
        task.refresh_from_db()
        self.assertEqual(task.status, 'pending')

    def test_manager_can_add_subtask(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.manager)
        response = self.client.post(reverse('subtask_create', args=[task.id]), {'title': 'Design mockup'})
        self.assertRedirects(response, reverse('task_detail', args=[task.id]))
        self.assertTrue(Subtask.objects.filter(task=task, title='Design mockup').exists())

    def test_subtask_toggle_cycles_status(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        subtask = Subtask.objects.create(task=task, title='Design mockup', status='pending')
        TaskAssignment.objects.create(task=task, user=self.member)
        self._login_as(self.member)

        self.client.post(reverse('subtask_toggle', args=[task.id, subtask.id]))
        subtask.refresh_from_db()
        self.assertEqual(subtask.status, 'in_progress')

        self.client.post(reverse('subtask_toggle', args=[task.id, subtask.id]))
        subtask.refresh_from_db()
        self.assertEqual(subtask.status, 'completed')

    def test_manager_can_assign_and_unassign_task(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.manager)

        response = self.client.post(reverse('task_assign', args=[task.id]), {'user_id': self.member.id})
        self.assertRedirects(response, reverse('task_detail', args=[task.id]))
        self.assertTrue(TaskAssignment.objects.filter(task=task, user=self.member).exists())

        response = self.client.post(reverse('task_unassign', args=[task.id, self.member.id]))
        self.assertRedirects(response, reverse('task_detail', args=[task.id]))
        self.assertFalse(TaskAssignment.objects.filter(task=task, user=self.member).exists())

    def test_manager_cannot_assign_non_team_member(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        outsider = User.objects.create(name='Outsider', email='outsider@example.com', password='x', role='member')
        self._login_as(self.manager)

        response = self.client.post(reverse('task_assign', args=[task.id]), {'user_id': outsider.id})
        self.assertRedirects(response, reverse('task_detail', args=[task.id]))
        self.assertFalse(TaskAssignment.objects.filter(task=task, user=outsider).exists())

    def test_manager_can_add_reminder(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.manager)
        response = self.client.post(reverse('reminder_create', args=[task.id]), {
            'reminder_time': '2026-08-01 09:00:00',
            'reminder_type': 'popup',
        })
        self.assertRedirects(response, reverse('task_detail', args=[task.id]))
        self.assertTrue(Reminder.objects.filter(task=task, reminder_type='popup').exists())

    def test_manager_can_delete_task(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.manager)
        response = self.client.post(reverse('task_delete', args=[task.id]))
        self.assertRedirects(response, reverse('project_detail', args=[self.project.id]))
        self.assertFalse(Task.objects.filter(id=task.id).exists())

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

    def test_task_detail_renders_delete_confirmation_modal(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.manager)
        response = self.client.get(reverse('task_detail', args=[task.id]))
        self.assertContains(response, 'id="confirmDeleteModal"')
        self.assertContains(response, f'data-delete-url="{reverse("task_delete", args=[task.id])}"')

    def test_assign_rejects_non_numeric_user_id(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.manager)
        response = self.client.post(reverse('task_assign', args=[task.id]), {'user_id': 'not-a-number'})
        self.assertRedirects(response, reverse('task_detail', args=[task.id]))
        self.assertFalse(TaskAssignment.objects.filter(task=task).exists())

    def test_reminder_rejects_malformed_time(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.manager)
        response = self.client.post(reverse('reminder_create', args=[task.id]), {
            'reminder_time': 'not-a-date',
            'reminder_type': 'popup',
        })
        self.assertRedirects(response, reverse('task_detail', args=[task.id]))
        self.assertFalse(Reminder.objects.filter(task=task).exists())

    def test_create_rejects_invalid_priority(self):
        self._login_as(self.manager)
        response = self.client.post(reverse('task_create', args=[self.project.id]), {
            'title': 'Bad Priority Task',
            'priority': 'urgent-ish',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Task.objects.filter(title='Bad Priority Task').exists())

    def test_create_rejects_invalid_due_date(self):
        self._login_as(self.manager)
        response = self.client.post(reverse('task_create', args=[self.project.id]), {
            'title': 'Bad Date Task',
            'due_date': 'not-a-date',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Task.objects.filter(title='Bad Date Task').exists())

    def test_edit_rejects_invalid_status(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        self._login_as(self.manager)
        response = self.client.post(reverse('task_edit', args=[task.id]), {
            'title': 'T1',
            'status': 'not-a-real-status',
        })
        self.assertEqual(response.status_code, 200)
        task.refresh_from_db()
        self.assertEqual(task.status, 'pending')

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

    def test_reminder_created_with_naive_datetime_is_stored_aware(self):
        task = Task.objects.create(title='T1', created_by=self.manager, project=self.project)
        reminder = Reminder.objects.create(
            task=task, reminder_time=datetime(2026, 8, 1, 9, 0, 0), reminder_type='popup'
        )
        self.assertTrue(timezone.is_aware(reminder.reminder_time))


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
