#!/usr/bin/env python
"""
Setup script to create kitchen staff user
Run this from the backend directory:
    python setup_kitchen_staff.py
"""
import os
import sys
import django

# Add the backend directory to the Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Setup Django settings
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafe_project.settings.development')
django.setup()

from django.core.management import call_command
from apps.users.models import User

print("=" * 60)
print("Kitchen Staff Setup")
print("=" * 60)

# Run migrations
print("\n📦 Running migrations...")
try:
    call_command('migrate', 'users')
    print("✅ Migrations completed")
except Exception as e:
    print(f"❌ Migration failed: {e}")
    sys.exit(1)

# Create kitchen staff user
print("\n👨‍🍳 Creating kitchen staff user...")
try:
    call_command('create_kitchen_staff', username='kitchenstaff', password='kitchen123', email='kitchen@cafe.local')
except Exception as e:
    print(f"⚠️  Error: {e}")

print("\n" + "=" * 60)
print("✅ Setup completed!")
print("=" * 60)
print("\nKitchen Staff Login Credentials:")
print(f"  Username: kitchenstaff")
print(f"  Password: kitchen123")
print(f"  Email: kitchen@cafe.local")
print(f"  Role: Kitchen Staff (Only sees Kitchen Display page)")
print("=" * 60 + "\n")
