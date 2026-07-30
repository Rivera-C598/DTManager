from django.shortcuts import render, redirect, get_object_or_404
from django.views import View
from django.contrib import messages
from django.db import connection
from django.db.models import Case, When, Value, IntegerField
from .models import Project
from users.mixins import LoginRequiredMixin, RoleRequiredMixin
from users.models import Team, TeamMembership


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


class ProjectCreateView(RoleRequiredMixin, View):
    allowed_roles = ['manager']
    template_name = 'projects/project_create.html'

    def get(self, request):
        return render(request, self.template_name, {'teams': self._available_teams(request)})

    def post(self, request):
        teams = self._available_teams(request)
        name = request.POST.get('name', '').strip()
        description = request.POST.get('description', '').strip()
        team_id = request.POST.get('team_id')

        if not name or not team_id:
            messages.error(request, 'Name and team are required.')
            return render(request, self.template_name, {'teams': teams})

        try:
            team_id = int(team_id)
        except (TypeError, ValueError):
            messages.error(request, 'Invalid team selected.')
            return render(request, self.template_name, {'teams': teams})

        if not teams.filter(id=team_id).exists():
            messages.error(request, 'Invalid team selected.')
            return render(request, self.template_name, {'teams': teams})

        project = Project.objects.create(
            name=name,
            description=description,
            created_by_id=request.session['user_id'],
            team_id=team_id,
        )
        messages.success(request, f'Project "{project.name}" created.')
        return redirect('project_detail', project_id=project.id)

    def _available_teams(self, request):
        role = request.session.get('role')
        if role == 'admin':
            return Team.objects.all().order_by('name')
        return Team.objects.filter(
            teammembership__user_id=request.session['user_id'],
            teammembership__role='manager',
        ).order_by('name')


class ProjectDetailView(LoginRequiredMixin, View):
    template_name = 'projects/project_detail.html'

    def get(self, request, project_id):
        project = get_object_or_404(Project, id=project_id)
        role = request.session.get('role')
        is_member = project.team and TeamMembership.objects.filter(
            team=project.team, user_id=request.session['user_id']
        ).exists()
        if role != 'admin' and not is_member:
            messages.error(request, 'You do not have access to that project.')
            return redirect('project_list')

        can_manage = role == 'admin' or TeamMembership.objects.filter(
            team=project.team, user_id=request.session['user_id'], role='manager'
        ).exists()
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


class ProjectEditView(RoleRequiredMixin, View):
    allowed_roles = ['manager']
    template_name = 'projects/project_edit.html'

    def get(self, request, project_id):
        project = self._get_editable_project(request, project_id)
        if project is None:
            return redirect('project_list')
        return render(request, self.template_name, {'project': project})

    def post(self, request, project_id):
        project = self._get_editable_project(request, project_id)
        if project is None:
            return redirect('project_list')

        project.name = request.POST.get('name', '').strip()
        project.description = request.POST.get('description', '').strip()
        project.save()
        messages.success(request, 'Project updated.')
        return redirect('project_detail', project_id=project.id)

    def _get_editable_project(self, request, project_id):
        project = get_object_or_404(Project, id=project_id)
        role = request.session.get('role')
        can_manage = role == 'admin' or TeamMembership.objects.filter(
            team=project.team, user_id=request.session['user_id'], role='manager'
        ).exists()
        if not can_manage:
            messages.error(request, 'You do not have permission to edit that project.')
            return None
        return project


class ProjectDeleteView(RoleRequiredMixin, View):
    allowed_roles = ['manager']

    def post(self, request, project_id):
        project = get_object_or_404(Project, id=project_id)
        role = request.session.get('role')
        can_manage = role == 'admin' or TeamMembership.objects.filter(
            team=project.team, user_id=request.session['user_id'], role='manager'
        ).exists()
        if not can_manage:
            messages.error(request, 'You do not have permission to delete that project.')
            return redirect('project_list')
        project.delete()
        messages.success(request, 'Project deleted.')
        return redirect('project_list')
