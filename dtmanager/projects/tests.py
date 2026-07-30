from django.test import TestCase
from django.urls import reverse
from users.models import User, Team, TeamMembership
from projects.models import Project


class ProjectViewTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create(name='Mgr', email='mgr@example.com', password='x', role='manager')
        self.other_manager = User.objects.create(name='Mgr2', email='mgr2@example.com', password='x', role='manager')
        self.member = User.objects.create(name='Mem', email='mem@example.com', password='x', role='member')
        self.admin = User.objects.create(name='Admin', email='admin@example.com', password='x', role='admin')

        self.team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.manager, team=self.team, role='manager')
        TeamMembership.objects.create(user=self.member, team=self.team, role='member')

        self.other_team = Team.objects.create(name='Team B')
        TeamMembership.objects.create(user=self.other_manager, team=self.other_team, role='manager')

    def _login_as(self, user):
        session = self.client.session
        session['user_id'] = user.id
        session['role'] = user.role
        session.save()

    def test_manager_can_create_project_for_own_team(self):
        self._login_as(self.manager)
        response = self.client.post(reverse('project_create'), {
            'name': 'Website Revamp',
            'description': 'Redo the site',
            'team_id': self.team.id,
        })
        project = Project.objects.get(name='Website Revamp')
        self.assertRedirects(response, reverse('project_detail', args=[project.id]))
        self.assertEqual(project.created_by, self.manager)
        self.assertEqual(project.team, self.team)

    def test_create_rejects_non_numeric_team_id(self):
        self._login_as(self.manager)
        response = self.client.post(reverse('project_create'), {
            'name': 'Bad Team Id',
            'team_id': 'not-a-number',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Project.objects.filter(name='Bad Team Id').exists())

    def test_manager_cannot_create_project_for_team_they_do_not_manage(self):
        self._login_as(self.manager)
        response = self.client.post(reverse('project_create'), {
            'name': 'Sneaky Project',
            'team_id': self.other_team.id,
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Project.objects.filter(name='Sneaky Project').exists())

    def test_member_cannot_create_project(self):
        self._login_as(self.member)
        response = self.client.post(reverse('project_create'), {
            'name': 'Member Project',
            'team_id': self.team.id,
        })
        self.assertRedirects(response, reverse('login'))
        self.assertFalse(Project.objects.filter(name='Member Project').exists())

    def test_project_list_scoped_to_own_teams(self):
        Project.objects.create(name='Visible', created_by=self.manager, team=self.team)
        Project.objects.create(name='Hidden', created_by=self.other_manager, team=self.other_team)

        self._login_as(self.manager)
        response = self.client.get(reverse('project_list'))
        self.assertContains(response, 'Visible')
        self.assertNotContains(response, 'Hidden')

    def test_project_list_shows_task_status_counts(self):
        from tasks.models import Task
        project = Project.objects.create(name='Countable', created_by=self.manager, team=self.team)
        Task.objects.create(title='P1', created_by=self.manager, project=project, status='pending')
        Task.objects.create(title='P2', created_by=self.manager, project=project, status='pending')
        Task.objects.create(title='C1', created_by=self.manager, project=project, status='completed')

        self._login_as(self.manager)
        response = self.client.get(reverse('project_list'))

        self.assertContains(response, 'Countable')
        self.assertContains(response, '<span class="badge bg-secondary">2</span>')
        self.assertContains(response, '<span class="badge bg-info text-dark">0</span>')
        self.assertContains(response, '<span class="badge bg-success">1</span>')

    def test_non_team_member_cannot_view_project_detail(self):
        project = Project.objects.create(name='Visible', created_by=self.manager, team=self.team)
        self._login_as(self.other_manager)
        response = self.client.get(reverse('project_detail', args=[project.id]))
        self.assertRedirects(response, reverse('project_list'))

    def test_manager_can_edit_own_teams_project(self):
        project = Project.objects.create(name='Old Name', created_by=self.manager, team=self.team)
        self._login_as(self.manager)
        response = self.client.post(reverse('project_edit', args=[project.id]), {
            'name': 'New Name',
            'description': 'Updated',
        })
        self.assertRedirects(response, reverse('project_detail', args=[project.id]))
        project.refresh_from_db()
        self.assertEqual(project.name, 'New Name')

    def test_manager_cannot_edit_other_teams_project(self):
        project = Project.objects.create(name='Old Name', created_by=self.other_manager, team=self.other_team)
        self._login_as(self.manager)
        response = self.client.post(reverse('project_edit', args=[project.id]), {'name': 'Hacked'})
        self.assertRedirects(response, reverse('project_list'))
        project.refresh_from_db()
        self.assertEqual(project.name, 'Old Name')

    def test_manager_can_delete_own_teams_project(self):
        project = Project.objects.create(name='Doomed', created_by=self.manager, team=self.team)
        self._login_as(self.manager)
        response = self.client.post(reverse('project_delete', args=[project.id]))
        self.assertRedirects(response, reverse('project_list'))
        self.assertFalse(Project.objects.filter(id=project.id).exists())

    def test_project_detail_renders_delete_confirmation_modal(self):
        project = Project.objects.create(name='Doomed', created_by=self.manager, team=self.team)
        self._login_as(self.manager)
        response = self.client.get(reverse('project_detail', args=[project.id]))
        self.assertContains(response, 'id="confirmDeleteModal"')
        self.assertContains(response, f'data-delete-url="{reverse("project_delete", args=[project.id])}"')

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

    def test_project_detail_shows_team_workload(self):
        from tasks.models import Task, TaskAssignment
        project = Project.objects.create(name='Workload Test', created_by=self.manager, team=self.team)
        overdue_task = Task.objects.create(
            title='Overdue task', created_by=self.manager, project=project,
            status='pending', due_date='2020-01-01',
        )
        current_task = Task.objects.create(
            title='Current task', created_by=self.manager, project=project,
            status='pending', due_date='2099-01-01',
        )
        TaskAssignment.objects.create(task=overdue_task, user=self.member)
        TaskAssignment.objects.create(task=current_task, user=self.member)

        self._login_as(self.manager)
        response = self.client.get(reverse('project_detail', args=[project.id]))
        content = response.content.decode()

        self.assertIn('Mem', content)
        self.assertIn('<span class="badge bg-secondary">2 assigned</span>', content)
        self.assertIn('<span class="badge bg-danger">1 overdue</span>', content)
