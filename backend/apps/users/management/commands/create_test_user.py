"""
Management command to create a test user for development
"""

from django.core.management.base import BaseCommand
from apps.users.models import User


class Command(BaseCommand):
    help = 'Create a test user for development'

    def handle(self, *args, **options):
        # Check if user already exists
        if User.objects.filter(username='admin').exists():
            self.stdout.write(self.style.WARNING('Test user already exists'))
            return

        # Create test user
        user = User.objects.create_user(
            username='admin',
            email='admin@cafe.local',
            password='Admin@12345'
        )
        user.is_staff = True
        user.is_superuser = True
        user.save()

        self.stdout.write(
            self.style.SUCCESS(
                f'Successfully created test user:\n'
                f'  Username: admin\n'
                f'  Email: admin@cafe.local\n'
                f'  Password: Admin@12345'
            )
        )
