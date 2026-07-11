from django.test import TestCase
from django.urls import reverse
from users.models import User, TeamMembership


class RoleChoicesTests(TestCase):
    def test_user_role_choices_use_manager_and_member(self):
        role_values = [choice[0] for choice in User.ROLE_CHOICES]
        self.assertEqual(role_values, ['admin', 'manager', 'member'])

    def test_teammembership_role_choices_use_manager_and_member(self):
        role_values = [choice[0] for choice in TeamMembership.ROLE_CHOICES]
        self.assertEqual(role_values, ['admin', 'manager', 'member'])


class AuthViewTests(TestCase):
    def test_home_shows_welcome_page_for_anonymous_user(self):
        response = self.client.get(reverse('index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Welcome to TaskSphere')

    def test_home_redirects_logged_in_user_to_dashboard(self):
        user = User.objects.create(name='Ada', email='ada.home@example.com', password='x', role='member')
        session = self.client.session
        session['user_id'] = user.id
        session['role'] = user.role
        session.save()
        response = self.client.get(reverse('index'))
        self.assertRedirects(response, reverse('dashboard'))

    def test_register_creates_user_and_redirects_to_login(self):
        response = self.client.post(reverse('register'), {
            'name': 'Ada Lovelace',
            'email': 'ada@example.com',
            'password': 'secret123',
            'confirm_password': 'secret123',
            'role': 'manager',
        })
        self.assertRedirects(response, reverse('login'))
        self.assertTrue(User.objects.filter(email='ada@example.com', role='manager').exists())

    def test_register_rejects_mismatched_passwords(self):
        response = self.client.post(reverse('register'), {
            'name': 'Ada Lovelace',
            'email': 'ada2@example.com',
            'password': 'secret123',
            'confirm_password': 'different',
            'role': 'manager',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email='ada2@example.com').exists())

    def test_register_rejects_duplicate_email(self):
        User.objects.create(name='Existing', email='dup@example.com', password='x', role='member')
        response = self.client.post(reverse('register'), {
            'name': 'Ada Lovelace',
            'email': 'dup@example.com',
            'password': 'secret123',
            'confirm_password': 'secret123',
            'role': 'manager',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(email='dup@example.com').count(), 1)

    def test_login_success_sets_session_and_redirects(self):
        User.objects.create(name='Ada', email='ada3@example.com', password='secret123', role='member')
        response = self.client.post(reverse('login'), {
            'email': 'ada3@example.com',
            'password': 'secret123',
        })
        self.assertRedirects(response, reverse('dashboard'))
        self.assertEqual(self.client.session['role'], 'member')

    def test_login_invalid_credentials_shows_error(self):
        response = self.client.post(reverse('login'), {
            'email': 'nope@example.com',
            'password': 'wrong',
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('user_id', self.client.session)

    def test_logout_clears_session(self):
        user = User.objects.create(name='Ada', email='ada4@example.com', password='secret123', role='member')
        session = self.client.session
        session['user_id'] = user.id
        session['role'] = user.role
        session.save()
        response = self.client.get(reverse('logout'))
        self.assertRedirects(response, reverse('index'))
        self.assertNotIn('user_id', self.client.session)


from django.test import RequestFactory
from django.contrib.sessions.middleware import SessionMiddleware
from django.contrib.messages.middleware import MessageMiddleware
from django.views import View
from django.http import HttpResponse
from users.mixins import LoginRequiredMixin, RoleRequiredMixin


class _ProtectedView(LoginRequiredMixin, View):
    def get(self, request):
        return HttpResponse('ok')


class _ManagerOnlyView(RoleRequiredMixin, View):
    allowed_roles = ['manager']

    def get(self, request):
        return HttpResponse('ok')


def _build_request(factory, path='/'):
    request = factory.get(path)
    SessionMiddleware(lambda r: None).process_request(request)
    request.session.save()
    MessageMiddleware(lambda r: None).process_request(request)
    return request


class MixinTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.user = User.objects.create(name='Mixin User', email='mixinuser@example.com', password='x', role='member')

    def test_login_required_mixin_redirects_anonymous_user(self):
        request = _build_request(self.factory)
        response = _ProtectedView.as_view()(request)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/login/')

    def test_login_required_mixin_allows_logged_in_user(self):
        request = _build_request(self.factory)
        request.session['user_id'] = self.user.id
        response = _ProtectedView.as_view()(request)
        self.assertEqual(response.status_code, 200)

    def test_role_required_mixin_redirects_anonymous_user_to_login(self):
        request = _build_request(self.factory)
        response = _ManagerOnlyView.as_view()(request)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/login/')

    def test_role_required_mixin_blocks_wrong_role(self):
        request = _build_request(self.factory)
        request.session['user_id'] = self.user.id
        request.session['role'] = 'member'
        response = _ManagerOnlyView.as_view()(request)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/login/')

    def test_role_required_mixin_allows_admin_regardless_of_allowed_roles(self):
        request = _build_request(self.factory)
        request.session['user_id'] = self.user.id
        request.session['role'] = 'admin'
        response = _ManagerOnlyView.as_view()(request)
        self.assertEqual(response.status_code, 200)

    def test_role_required_mixin_allows_matching_role(self):
        request = _build_request(self.factory)
        request.session['user_id'] = self.user.id
        request.session['role'] = 'manager'
        response = _ManagerOnlyView.as_view()(request)
        self.assertEqual(response.status_code, 200)

    def test_login_required_mixin_redirects_and_flushes_when_session_user_deleted(self):
        request = _build_request(self.factory)
        request.session['user_id'] = 999999
        response = _ProtectedView.as_view()(request)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/login/')
        self.assertNotIn('user_id', request.session)

    def test_role_required_mixin_redirects_and_flushes_when_session_user_deleted(self):
        request = _build_request(self.factory)
        request.session['user_id'] = 999999
        request.session['role'] = 'manager'
        response = _ManagerOnlyView.as_view()(request)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/login/')
        self.assertNotIn('user_id', request.session)


class SessionUserHelperTests(TestCase):
    def test_returns_none_when_not_logged_in(self):
        from users.utils import get_session_user
        request = _build_request(RequestFactory())
        self.assertIsNone(get_session_user(request))

    def test_returns_user_when_logged_in(self):
        from users.utils import get_session_user
        user = User.objects.create(name='Ada', email='ada6@example.com', password='x', role='member')
        request = _build_request(RequestFactory())
        request.session['user_id'] = user.id
        result = get_session_user(request)
        self.assertEqual(result.id, user.id)


class EditProfileViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(name='Ada', email='ada7@example.com', password='old123', role='member')

    def _login(self):
        session = self.client.session
        session['user_id'] = self.user.id
        session['role'] = self.user.role
        session.save()

    def test_requires_login(self):
        response = self.client.get(reverse('edit_profile'))
        self.assertRedirects(response, reverse('login'))

    def test_updates_name_and_email(self):
        self._login()
        response = self.client.post(reverse('edit_profile'), {
            'name': 'Ada K',
            'email': 'adak@example.com',
        })
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.name, 'Ada K')
        self.assertEqual(self.user.email, 'adak@example.com')

    def test_updates_password_when_confirmed(self):
        self._login()
        self.client.post(reverse('edit_profile'), {
            'name': 'Ada',
            'email': 'ada7@example.com',
            'new_password': 'newpass1',
            'confirm_password': 'newpass1',
        })
        self.user.refresh_from_db()
        self.assertEqual(self.user.password, 'newpass1')

    def test_rejects_mismatched_password_change(self):
        self._login()
        self.client.post(reverse('edit_profile'), {
            'name': 'Ada',
            'email': 'ada7@example.com',
            'new_password': 'newpass1',
            'confirm_password': 'nope',
        })
        self.user.refresh_from_db()
        self.assertEqual(self.user.password, 'old123')

    def test_rejects_duplicate_email_on_update(self):
        User.objects.create(name='Other', email='taken@example.com', password='x', role='member')
        self._login()
        response = self.client.post(reverse('edit_profile'), {
            'name': 'Ada',
            'email': 'taken@example.com',
        })
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'ada7@example.com')

    def test_rejects_blank_name_and_email(self):
        self._login()
        response = self.client.post(reverse('edit_profile'), {
            'name': '',
            'email': '',
        })
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.name, 'Ada')
        self.assertEqual(self.user.email, 'ada7@example.com')


from users.models import Team, TeamMembership


class TeamViewTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create(name='Mgr', email='mgr@example.com', password='x', role='manager')
        self.member = User.objects.create(name='Mem', email='mem@example.com', password='x', role='member')
        self.outsider = User.objects.create(name='Out', email='out@example.com', password='x', role='member')
        self.admin = User.objects.create(name='Admin', email='admin@example.com', password='x', role='admin')

    def _login_as(self, user):
        session = self.client.session
        session['user_id'] = user.id
        session['role'] = user.role
        session.save()

    def test_manager_can_create_team(self):
        self._login_as(self.manager)
        response = self.client.post(reverse('team_create'), {
            'name': 'Alpha Team',
            'description': 'Builds things',
        })
        team = Team.objects.get(name='Alpha Team')
        self.assertRedirects(response, reverse('team_detail', args=[team.id]))
        self.assertTrue(TeamMembership.objects.filter(team=team, user=self.manager, role='manager').exists())

    def test_member_cannot_create_team(self):
        self._login_as(self.member)
        response = self.client.post(reverse('team_create'), {'name': 'Beta Team'})
        self.assertRedirects(response, reverse('login'))
        self.assertFalse(Team.objects.filter(name='Beta Team').exists())

    def test_team_list_scoped_to_own_teams(self):
        team_a = Team.objects.create(name='Team A')
        team_b = Team.objects.create(name='Team B')
        TeamMembership.objects.create(user=self.member, team=team_a, role='member')

        self._login_as(self.member)
        response = self.client.get(reverse('team_list'))
        self.assertContains(response, 'Team A')
        self.assertNotContains(response, 'Team B')

    def test_admin_sees_all_teams(self):
        Team.objects.create(name='Team A')
        Team.objects.create(name='Team B')

        self._login_as(self.admin)
        response = self.client.get(reverse('team_list'))
        self.assertContains(response, 'Team A')
        self.assertContains(response, 'Team B')

    def test_non_member_cannot_view_team_detail(self):
        team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.member, team=team, role='member')

        self._login_as(self.outsider)
        response = self.client.get(reverse('team_detail', args=[team.id]))
        self.assertRedirects(response, reverse('team_list'))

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

    def test_add_member_form_excludes_existing_members(self):
        team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.manager, team=team, role='manager')
        TeamMembership.objects.create(user=self.member, team=team, role='member')

        self._login_as(self.manager)
        response = self.client.get(reverse('team_add_member', args=[team.id]))
        # Note: assertNotContains(response, self.member.name) would be the naive check, but
        # self.member.name is 'Mem', which is a substring of the static word "Member" that
        # already appears in this page's heading/label/button copy — so it always "matches"
        # regardless of dropdown contents. Assert on the actual <option> tag instead.
        self.assertContains(response, f'<option value="{self.outsider.id}">')
        self.assertNotContains(response, f'<option value="{self.member.id}">')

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

    def test_manager_can_remove_member(self):
        team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.manager, team=team, role='manager')
        membership = TeamMembership.objects.create(user=self.member, team=team, role='member')

        self._login_as(self.manager)
        response = self.client.post(reverse('team_remove_member', args=[team.id, membership.id]))
        self.assertRedirects(response, reverse('team_detail', args=[team.id]))
        self.assertFalse(TeamMembership.objects.filter(id=membership.id).exists())

    def test_team_detail_renders_remove_confirmation_modal(self):
        team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.manager, team=team, role='manager')
        membership = TeamMembership.objects.create(user=self.member, team=team, role='member')

        self._login_as(self.manager)
        response = self.client.get(reverse('team_detail', args=[team.id]))
        self.assertContains(response, 'id="confirmDeleteModal"')
        self.assertContains(response, f'data-delete-url="{reverse("team_remove_member", args=[team.id, membership.id])}"')

    def test_manager_cannot_remove_member_from_team_they_do_not_manage(self):
        team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.outsider, team=team, role='manager')
        membership = TeamMembership.objects.create(user=self.member, team=team, role='member')

        self._login_as(self.manager)
        response = self.client.post(reverse('team_remove_member', args=[team.id, membership.id]))
        self.assertRedirects(response, reverse('team_detail', args=[team.id]))
        self.assertTrue(TeamMembership.objects.filter(id=membership.id).exists())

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


from projects.models import Project
from tasks.models import Task, TaskAssignment, Reminder


class DashboardViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create(name='Admin', email='admin2@example.com', password='x', role='admin')
        self.manager = User.objects.create(name='Mgr', email='mgr3@example.com', password='x', role='manager')
        self.member = User.objects.create(name='Mem', email='mem3@example.com', password='x', role='member')
        self.other_member = User.objects.create(name='Mem2', email='mem4@example.com', password='x', role='member')

        self.team = Team.objects.create(name='Team A')
        TeamMembership.objects.create(user=self.manager, team=self.team, role='manager')
        TeamMembership.objects.create(user=self.member, team=self.team, role='member')

        self.other_team = Team.objects.create(name='Team B')

        self.project = Project.objects.create(name='Website', created_by=self.manager, team=self.team)
        self.task = Task.objects.create(title='Build homepage', created_by=self.manager, project=self.project)
        TaskAssignment.objects.create(task=self.task, user=self.member)

        self.other_task = Task.objects.create(title='Not mine', created_by=self.manager, project=self.project)
        TaskAssignment.objects.create(task=self.other_task, user=self.other_member)

    def _login_as(self, user):
        session = self.client.session
        session['user_id'] = user.id
        session['role'] = user.role
        session.save()

    def test_admin_sees_all_teams(self):
        self._login_as(self.admin)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'Team A')
        self.assertContains(response, 'Team B')

    def test_manager_sees_only_own_teams(self):
        self._login_as(self.manager)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'Team A')
        self.assertNotContains(response, 'Team B')

    def test_member_sees_only_assigned_tasks(self):
        self._login_as(self.member)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'Build homepage')
        self.assertNotContains(response, 'Not mine')

    def test_login_redirects_to_dashboard(self):
        response = self.client.post(reverse('login'), {
            'email': 'mem3@example.com',
            'password': 'x',
        })
        self.assertRedirects(response, reverse('dashboard'))

    def test_reminders_scoped_by_role(self):
        from tasks.models import Reminder
        Reminder.objects.create(task=self.task, reminder_time='2026-08-01 09:00:00', reminder_type='popup')
        Reminder.objects.create(task=self.other_task, reminder_time='2026-08-02 09:00:00', reminder_type='popup')

        self._login_as(self.member)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'Build homepage')
        self.assertNotContains(response, 'Not mine')

        self._login_as(self.manager)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'Build homepage')
        self.assertContains(response, 'Not mine')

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

    def test_dashboard_shows_overdue_reminder_badge(self):
        Reminder.objects.create(task=self.task, reminder_time='2020-01-01 09:00:00', reminder_type='popup')
        self._login_as(self.member)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'Overdue')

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

    def test_dashboard_loads_bootstrap_icons(self):
        self._login_as(self.admin)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'bootstrap-icons')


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

    def test_cannot_demote_last_remaining_admin(self):
        self._login_as(self.admin)
        response = self.client.post(reverse('admin_user_role_update', args=[self.admin.id]), {
            'role': 'manager',
        })
        self.assertRedirects(response, reverse('admin_user_list'))
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, 'admin')
