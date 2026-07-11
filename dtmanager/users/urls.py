from django.urls import path
from . import views

urlpatterns = [
    path('', views.HomeView.as_view(), name='index'),
    path('register/', views.RegisterView.as_view(), name='register'),
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', views.LogoutView.as_view(), name='logout'),
    path('profile/', views.EditProfileView.as_view(), name='edit_profile'),
    path('dashboard/', views.DashboardView.as_view(), name='dashboard'),
    path('teams/', views.TeamListView.as_view(), name='team_list'),
    path('teams/create/', views.TeamCreateView.as_view(), name='team_create'),
    path('teams/<int:team_id>/', views.TeamDetailView.as_view(), name='team_detail'),
    path('teams/<int:team_id>/add-member/', views.TeamAddMemberView.as_view(), name='team_add_member'),
    path('teams/<int:team_id>/remove-member/<int:membership_id>/', views.TeamRemoveMemberView.as_view(), name='team_remove_member'),
    path('manage/', views.AdminUserListView.as_view(), name='admin_user_list'),
    path('manage/<int:user_id>/role/', views.AdminUserRoleUpdateView.as_view(), name='admin_user_role_update'),
]
