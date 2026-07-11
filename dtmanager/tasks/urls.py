from django.urls import path
from . import views

urlpatterns = [
    path('project/<int:project_id>/new/', views.TaskCreateView.as_view(), name='task_create'),
    path('<int:task_id>/', views.TaskDetailView.as_view(), name='task_detail'),
    path('<int:task_id>/edit/', views.TaskEditView.as_view(), name='task_edit'),
    path('<int:task_id>/delete/', views.TaskDeleteView.as_view(), name='task_delete'),
    path('<int:task_id>/status/', views.TaskStatusUpdateView.as_view(), name='task_status_update'),
    path('<int:task_id>/subtasks/add/', views.SubtaskCreateView.as_view(), name='subtask_create'),
    path('<int:task_id>/subtasks/<int:subtask_id>/toggle/', views.SubtaskToggleView.as_view(), name='subtask_toggle'),
    path('<int:task_id>/assign/', views.TaskAssignView.as_view(), name='task_assign'),
    path('<int:task_id>/unassign/<int:user_id>/', views.TaskUnassignView.as_view(), name='task_unassign'),
    path('<int:task_id>/reminders/add/', views.ReminderCreateView.as_view(), name='reminder_create'),
]
