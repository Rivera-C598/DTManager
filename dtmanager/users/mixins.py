from django.shortcuts import redirect
from django.contrib import messages


class LoginRequiredMixin:
    login_redirect = 'login'

    def dispatch(self, request, *args, **kwargs):
        if not request.session.get('user_id'):
            messages.error(request, 'Please login first.')
            return redirect(self.login_redirect)
        return super().dispatch(request, *args, **kwargs)


class RoleRequiredMixin:
    allowed_roles = []
    login_redirect = 'login'
    permission_denied_redirect = 'login'

    def dispatch(self, request, *args, **kwargs):
        if not request.session.get('user_id'):
            messages.error(request, 'Please login first.')
            return redirect(self.login_redirect)

        role = request.session.get('role')
        if role != 'admin' and role not in self.allowed_roles:
            messages.error(request, 'You do not have permission to access this page.')
            return redirect(self.permission_denied_redirect)

        return super().dispatch(request, *args, **kwargs)
