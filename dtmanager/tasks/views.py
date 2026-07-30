from django.shortcuts import render, redirect, get_object_or_404
from django.views import View
from django.contrib import messages
from django.db import connection
from django.utils.dateparse import parse_datetime, parse_date
from django.utils import timezone
from .models import Task, TaskAssignment, Subtask, Reminder
from projects.models import Project
from users.mixins import LoginRequiredMixin, RoleRequiredMixin
from users.models import TeamMembership


def _can_manage(request, task):
    role = request.session.get('role')
    return role == 'admin' or TeamMembership.objects.filter(
        team=task.project.team, user_id=request.session['user_id'], role='manager'
    ).exists()


class TaskCreateView(RoleRequiredMixin, View):
    allowed_roles = ['manager']
    template_name = 'tasks/task_create.html'

    def get(self, request, project_id):
        project = self._get_manageable_project(request, project_id)
        if project is None:
            return redirect('project_list')
        return render(request, self.template_name, {'project': project})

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

    def _get_manageable_project(self, request, project_id):
        project = get_object_or_404(Project, id=project_id)
        role = request.session.get('role')
        can_manage = role == 'admin' or TeamMembership.objects.filter(
            team=project.team, user_id=request.session['user_id'], role='manager'
        ).exists()
        if not can_manage:
            messages.error(request, 'You do not have permission to add tasks to that project.')
            return None
        return project


class TaskDetailView(LoginRequiredMixin, View):
    template_name = 'tasks/task_detail.html'

    def get(self, request, task_id):
        task = get_object_or_404(Task, id=task_id)
        can_manage = _can_manage(request, task)
        is_assigned = TaskAssignment.objects.filter(task=task, user_id=request.session['user_id']).exists()
        if not can_manage and not is_assigned:
            messages.error(request, 'You do not have access to that task.')
            return redirect('project_list')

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
        return render(request, self.template_name, context)


class TaskEditView(RoleRequiredMixin, View):
    allowed_roles = ['manager']
    template_name = 'tasks/task_edit.html'

    def get(self, request, task_id):
        task = self._get_manageable_task(request, task_id)
        if task is None:
            return redirect('project_list')
        return render(request, self.template_name, {'task': task})

    def post(self, request, task_id):
        task = self._get_manageable_task(request, task_id)
        if task is None:
            return redirect('project_list')

        due_date_raw = request.POST.get('due_date')
        due_date = parse_date(due_date_raw) if due_date_raw else None
        if due_date_raw and due_date is None:
            messages.error(request, 'Invalid due date.')
            return render(request, self.template_name, {'task': task})

        status = request.POST.get('status', task.status)
        if status not in dict(Task.STATUS_CHOICES):
            messages.error(request, 'Invalid status.')
            return render(request, self.template_name, {'task': task})

        priority = request.POST.get('priority', task.priority)
        if priority not in dict(Task.PRIORITY_CHOICES):
            messages.error(request, 'Invalid priority.')
            return render(request, self.template_name, {'task': task})

        task.title = request.POST.get('title', '').strip()
        task.description = request.POST.get('description', '').strip()
        task.due_date = due_date
        task.status = status
        task.priority = priority
        task.save()
        messages.success(request, 'Task updated.')
        return redirect('task_detail', task_id=task.id)

    def _get_manageable_task(self, request, task_id):
        task = get_object_or_404(Task, id=task_id)
        if not _can_manage(request, task):
            messages.error(request, 'You do not have permission to edit that task.')
            return None
        return task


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


class TaskStatusUpdateView(LoginRequiredMixin, View):
    def post(self, request, task_id):
        task = get_object_or_404(Task, id=task_id)
        is_assigned = TaskAssignment.objects.filter(task=task, user_id=request.session['user_id']).exists()
        if not (is_assigned or _can_manage(request, task)):
            messages.error(request, 'You do not have permission to update that task.')
            return redirect('project_list')

        status = request.POST.get('status')
        if status not in dict(Task.STATUS_CHOICES):
            messages.error(request, 'Invalid status.')
            return redirect('task_detail', task_id=task.id)

        task.status = status
        task.save()
        messages.success(request, 'Task status updated.')
        return redirect('task_detail', task_id=task.id)


class SubtaskCreateView(RoleRequiredMixin, View):
    allowed_roles = ['manager']

    def post(self, request, task_id):
        task = get_object_or_404(Task, id=task_id)
        if not _can_manage(request, task):
            messages.error(request, 'You do not have permission to add subtasks.')
            return redirect('task_detail', task_id=task.id)

        title = request.POST.get('title', '').strip()
        if title:
            Subtask.objects.create(task=task, title=title)
            messages.success(request, 'Subtask added.')
        return redirect('task_detail', task_id=task.id)


class SubtaskToggleView(LoginRequiredMixin, View):
    STATUS_ORDER = ['pending', 'in_progress', 'completed']

    def post(self, request, task_id, subtask_id):
        subtask = get_object_or_404(Subtask, id=subtask_id, task_id=task_id)
        is_assigned = TaskAssignment.objects.filter(task_id=task_id, user_id=request.session['user_id']).exists()
        if not (is_assigned or _can_manage(request, subtask.task)):
            messages.error(request, 'You do not have permission to update that subtask.')
            return redirect('task_detail', task_id=task_id)

        current_index = self.STATUS_ORDER.index(subtask.status) if subtask.status in self.STATUS_ORDER else 0
        subtask.status = self.STATUS_ORDER[(current_index + 1) % len(self.STATUS_ORDER)]
        subtask.save()
        return redirect('task_detail', task_id=task_id)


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


class TaskUnassignView(RoleRequiredMixin, View):
    allowed_roles = ['manager']

    def post(self, request, task_id, user_id):
        task = get_object_or_404(Task, id=task_id)
        if not _can_manage(request, task):
            messages.error(request, 'You do not have permission to modify assignments.')
            return redirect('task_detail', task_id=task.id)

        TaskAssignment.objects.filter(task=task, user_id=user_id).delete()
        messages.success(request, 'User unassigned from task.')
        return redirect('task_detail', task_id=task.id)


class ReminderCreateView(RoleRequiredMixin, View):
    allowed_roles = ['manager']

    def post(self, request, task_id):
        task = get_object_or_404(Task, id=task_id)
        if not _can_manage(request, task):
            messages.error(request, 'You do not have permission to add reminders.')
            return redirect('task_detail', task_id=task.id)

        reminder_time = request.POST.get('reminder_time')
        reminder_type = request.POST.get('reminder_type')
        parsed_time = parse_datetime(reminder_time) if reminder_time else None
        if parsed_time and timezone.is_naive(parsed_time):
            parsed_time = timezone.make_aware(parsed_time)
        if not parsed_time or reminder_type not in ('email', 'popup'):
            messages.error(request, 'A valid date/time and reminder type are required.')
            return redirect('task_detail', task_id=task.id)

        Reminder.objects.create(task=task, reminder_time=parsed_time, reminder_type=reminder_type)
        messages.success(request, 'Reminder added.')
        return redirect('task_detail', task_id=task.id)
