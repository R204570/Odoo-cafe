"""
Management command to create a **development-only** admin user.

Hardened: refuses to run when DEBUG is False, and never hardcodes a password —
it takes one from --password / the CAFE_TEST_USER_PASSWORD env var, or generates
a strong random one and prints it once. This prevents shipping a well-known
`admin / Admin@12345` superuser backdoor to production.
"""

import os
import secrets

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.users.models import User


class Command(BaseCommand):
    help = 'Create a development admin user (DEBUG only).'

    def add_arguments(self, parser):
        parser.add_argument('--username', default='admin')
        parser.add_argument('--email', default='admin@cafe.local')
        parser.add_argument('--password', default=None,
                            help='If omitted, uses CAFE_TEST_USER_PASSWORD or a random one.')

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                'Refusing to create a test user while DEBUG=False. Use '
                '`createsuperuser` in production.'
            )

        username = options['username']
        if User.objects.filter(username=username).exists():
            self.stdout.write(self.style.WARNING('Test user already exists'))
            return

        password = options['password'] or os.environ.get('CAFE_TEST_USER_PASSWORD')
        generated = False
        if not password:
            password = secrets.token_urlsafe(16)
            generated = True

        try:
            validate_password(password)
        except ValidationError as e:
            raise CommandError('Password too weak: ' + '; '.join(e.messages))

        user = User.objects.create_user(
            username=username, email=options['email'], password=password
        )
        user.is_staff = True
        user.is_superuser = True
        user.save()

        msg = (f'Successfully created dev admin:\n  Username: {username}\n'
               f'  Email: {options["email"]}')
        if generated:
            msg += f'\n  Password (generated, save it now): {password}'
        self.stdout.write(self.style.SUCCESS(msg))
