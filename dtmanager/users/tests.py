from django.test import TestCase
from users.models import User, TeamMembership


class RoleChoicesTests(TestCase):
    def test_user_role_choices_use_manager_and_member(self):
        role_values = [choice[0] for choice in User.ROLE_CHOICES]
        self.assertEqual(role_values, ['admin', 'manager', 'member'])

    def test_teammembership_role_choices_use_manager_and_member(self):
        role_values = [choice[0] for choice in TeamMembership.ROLE_CHOICES]
        self.assertEqual(role_values, ['admin', 'manager', 'member'])
