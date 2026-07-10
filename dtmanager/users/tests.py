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
        self.assertRedirects(response, reverse('index'))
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
