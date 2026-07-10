from django.contrib import admin
from tasks.models import Task, TaskAssignment, Reminder, Subtask

admin.site.register(TaskAssignment)
admin.site.register(Task)
admin.site.register(Reminder)
admin.site.register(Subtask)

# Register your models here.
