#!/usr/bin/env python
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cafe_project.settings.development")
django.setup()

from apps.tables.models import Floor, Table

f = Floor.objects.first()
if f:
    print(f"✅ Floor Created: {f.name}")
    print(f"✅ Total Tables: {f.tables.count()}")
    print(f"\n📋 Table Details:")
    for t in f.tables.all().order_by('table_number'):
        print(f"  • Table {t.table_number}: Status={t.status}, Capacity={t.seating_capacity}, Position=({t.position_x},{t.position_y})")
    print(f"\n✨ Initialization verified successfully!")
else:
    print("❌ No floor found")
