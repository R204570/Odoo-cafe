from django.core.management.base import BaseCommand
from apps.users.models import User


class Command(BaseCommand):
    help = 'Create a kitchen staff user'

    def add_arguments(self, parser):
        parser.add_argument('--username', type=str, default='kitchenstaff', help='Username for kitchen staff')
        parser.add_argument('--password', type=str, default='kitchen123', help='Password for kitchen staff')
        parser.add_argument('--email', type=str, default='kitchen@cafe.local', help='Email for kitchen staff')

    def handle(self, *args, **options):
        username = options['username']
        password = options['password']
        email = options['email']
        
        # Check if user already exists
        if User.objects.filter(username=username).exists():
            self.stdout.write(self.style.WARNING(f'Kitchen staff user "{username}" already exists!'))
            return
        
        # Create kitchen staff user
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name='Kitchen',
            last_name='Staff',
            is_staff=True,
            is_active=True,
            role='kitchen'
        )
        
        self.stdout.write(self.style.SUCCESS(f'✅ Kitchen staff user "{username}" created successfully!'))
        self.stdout.write(f'   Email: {email}')
        self.stdout.write(f'   Password: {password}')
        self.stdout.write(f'   Role: Kitchen Staff')
