from django.shortcuts import render, redirect, get_object_or_404
from django.views import View
from django.contrib import messages
from django.db import IntegrityError
from django.db.models import Case, When, Value, IntegerField
from django.utils import timezone
from .models import User, Team, TeamMembership
from .mixins import LoginRequiredMixin, RoleRequiredMixin
from .utils import get_session_user
from projects.models import Project
from tasks.models import Task, Reminder


class HomeView(View):
    template_name = 'users/index.html'

    def get(self, request):
        if request.session.get('user_id'):
            return redirect('dashboard')
        return render(request, self.template_name)


class RegisterView(View):
    template_name = 'users/register.html'

    def get(self, request):
        return render(request, self.template_name)

    def post(self, request):
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')
        role = request.POST.get('role')

        if role not in ('manager', 'member'):
            messages.error(request, 'Please select a valid role.')
            return render(request, self.template_name)

        if not name or not email or not password:
            messages.error(request, 'All fields are required.')
            return render(request, self.template_name)

        if password != confirm_password:
            messages.error(request, 'Passwords do not match.')
            return render(request, self.template_name)

        if User.objects.filter(email=email).exists():
            messages.error(request, 'An account with that email already exists.')
            return render(request, self.template_name)

        try:
            User.objects.create(name=name, email=email, password=password, role=role)
        except IntegrityError:
            messages.error(request, 'An account with that email already exists.')
            return render(request, self.template_name)

        messages.success(request, 'Registration successful! Please log in.')
        return redirect('login')


class LoginView(View):
    template_name = 'users/login.html'

    def get(self, request):
        return render(request, self.template_name)

    def post(self, request):
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')

        try:
            user = User.objects.get(email=email, password=password)
        except User.DoesNotExist:
            messages.error(request, 'Invalid email or password.')
            return render(request, self.template_name)

        request.session['user_id'] = user.id
        request.session['role'] = user.role
        request.session['name'] = user.name
        messages.success(request, f'Welcome back, {user.name}!')
        return redirect('dashboard')


class LogoutView(View):
    def get(self, request):
        request.session.flush()
        messages.success(request, 'You have been logged out.')
        return redirect('index')


class EditProfileView(LoginRequiredMixin, View):
    template_name = 'users/edit_profile.html'

    def get(self, request):
        user = get_session_user(request)
        return render(request, self.template_name, {'user': user})

    def post(self, request):
        user = get_session_user(request)
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip().lower()

        if not name or not email:
            messages.error(request, 'Name and email are required.')
            return render(request, self.template_name, {'user': user})

        if User.objects.exclude(id=user.id).filter(email=email).exists():
            messages.error(request, 'That email is already in use by another account.')
            return render(request, self.template_name, {'user': user})

        user.name = name
        user.email = email

        new_password = request.POST.get('new_password')
        confirm_password = request.POST.get('confirm_password')
        if new_password:
            if new_password != confirm_password:
                try:
                    user.save()
                except IntegrityError:
                    messages.error(request, 'That email is already in use by another account.')
                    return render(request, self.template_name, {'user': user})
                request.session['name'] = user.name
                messages.warning(request, 'Profile updated, but passwords did not match so password was not changed.')
                return render(request, self.template_name, {'user': user})
            user.password = new_password

        try:
            user.save()
        except IntegrityError:
            messages.error(request, 'That email is already in use by another account.')
            return render(request, self.template_name, {'user': user})

        request.session['name'] = user.name
        messages.success(request, 'Profile updated successfully.')
        return render(request, self.template_name, {'user': user})


class DashboardView(LoginRequiredMixin, View):
    template_name = 'users/dashboard.html'

    def get(self, request):
        role = request.session.get('role')
        user_id = request.session['user_id']
        context = {'role': role}

        if role == 'admin':
            context['teams'] = Team.objects.all().order_by('name')
            context['projects'] = Project.objects.all().order_by('-created_at')
            reminders = Reminder.objects.select_related('task').all()
        elif role == 'manager':
            teams = Team.objects.filter(teammembership__user_id=user_id).order_by('name')
            context['teams'] = teams
            context['projects'] = Project.objects.filter(team__in=teams).order_by('-created_at')
            reminders = Reminder.objects.select_related('task').filter(task__project__team__in=teams)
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

        context['reminders'] = reminders.order_by('reminder_time')[:10]
        context['now'] = timezone.now()
        return render(request, self.template_name, context)


class TeamListView(LoginRequiredMixin, View):
    template_name = 'users/team_list.html'

    def get(self, request):
        role = request.session.get('role')
        if role == 'admin':
            teams = Team.objects.all().order_by('name')
        else:
            teams = Team.objects.filter(teammembership__user_id=request.session['user_id']).order_by('name')
        return render(request, self.template_name, {'teams': teams})


class TeamCreateView(RoleRequiredMixin, View):
    allowed_roles = ['manager']
    template_name = 'users/team_create.html'

    def get(self, request):
        return render(request, self.template_name)

    def post(self, request):
        name = request.POST.get('name', '').strip()
        description = request.POST.get('description', '').strip()
        if not name:
            messages.error(request, 'Team name is required.')
            return render(request, self.template_name)

        team = Team.objects.create(name=name, description=description)
        TeamMembership.objects.create(
            user_id=request.session['user_id'],
            team=team,
            role=request.session['role'],
        )
        messages.success(request, f'Team "{team.name}" created.')
        return redirect('team_detail', team_id=team.id)


class TeamDetailView(LoginRequiredMixin, View):
    template_name = 'users/team_detail.html'

    def get(self, request, team_id):
        team = get_object_or_404(Team, id=team_id)
        role = request.session.get('role')
        is_member = TeamMembership.objects.filter(team=team, user_id=request.session['user_id']).exists()
        if role not in ('admin', 'manager') and not is_member:
            messages.error(request, 'You are not a member of that team.')
            return redirect('team_list')

        memberships = TeamMembership.objects.select_related('user').filter(team=team)
        can_manage = role == 'admin' or memberships.filter(
            user_id=request.session['user_id'], role='manager'
        ).exists()
        context = {
            'team': team,
            'memberships': memberships,
            'projects': Project.objects.filter(team=team),
            'can_manage': can_manage,
        }
        return render(request, self.template_name, context)


def _manages_team(request, team):
    role = request.session.get('role')
    return role == 'admin' or TeamMembership.objects.filter(
        team=team, user_id=request.session['user_id'], role='manager'
    ).exists()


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


class TeamRemoveMemberView(RoleRequiredMixin, View):
    allowed_roles = ['manager']

    def post(self, request, team_id, membership_id):
        team = get_object_or_404(Team, id=team_id)
        if not _manages_team(request, team):
            messages.error(request, 'You do not have permission to manage that team.')
            return redirect('team_detail', team_id=team_id)

        membership = get_object_or_404(TeamMembership, id=membership_id, team_id=team_id)
        membership.delete()
        messages.success(request, 'Member removed from team.')
        return redirect('team_detail', team_id=team_id)


class AdminUserListView(RoleRequiredMixin, View):
    allowed_roles = ['admin']
    template_name = 'users/manage_users.html'

    def get(self, request):
        users = User.objects.all().order_by('name')
        return render(request, self.template_name, {'users': users})


class AdminUserRoleUpdateView(RoleRequiredMixin, View):
    allowed_roles = ['admin']

    def post(self, request, user_id):
        # Note: role changes take effect on the target user's next login —
        # their current session (if any) keeps the old role until then,
        # since RoleRequiredMixin reads role from the session, not a live DB read.
        user = get_object_or_404(User, id=user_id)
        role = request.POST.get('role')
        if role not in dict(User.ROLE_CHOICES):
            messages.error(request, 'Invalid role.')
            return redirect('admin_user_list')

        if user.role == 'admin' and role != 'admin' and User.objects.filter(role='admin').count() <= 1:
            messages.error(request, 'Cannot change this role: at least one admin must remain.')
            return redirect('admin_user_list')

        user.role = role
        user.save()
        messages.success(request, f"{user.name}'s role updated to {role}. This takes effect the next time they log in.")
        return redirect('admin_user_list')
