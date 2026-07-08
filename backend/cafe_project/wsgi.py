"""
WSGI config for cafe_project project.
"""

import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafe_project.settings.development')

application = get_wsgi_application()
