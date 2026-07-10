from django.shortcuts import render, redirect
from django.views import View
from django.contrib import messages
from django.db import IntegrityError
from .models import User
from .mixins import LoginRequiredMixin
from .utils import get_session_user


class HomeView(View):
    template_name = 'users/index.html'

    def get(self, request):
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
        return redirect('index')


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
