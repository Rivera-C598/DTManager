from django.contrib import admin
from users.models import User, Team, TeamMembership

admin.site.register(User)
admin.site.register(Team)
admin.site.register(TeamMembership)

# Register your models here.
