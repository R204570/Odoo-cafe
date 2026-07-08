#!/usr/bin/env python
"""
Setup script to initialize hotel floors and tables
3 Floors with 5 tables each
"""
import os
import django
import sys

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafe_project.settings.development')
django.setup()

from apps.tables.models import Floor, Table
from apps.orders.qrcode_service import QRCodeService

# Create 3 floors
floors_data = [
    {'name': 'Ground Floor', 'description': 'Main dining area'},
    {'name': 'First Floor', 'description': 'Upper dining area'},
    {'name': 'Second Floor', 'description': 'Rooftop dining area'},
]

print("="*60)
print("SETTING UP YOUR HOTEL - 3 FLOORS, 5 TABLES EACH")
print("="*60)

floors = []
for floor_data in floors_data:
    floor, created = Floor.objects.get_or_create(
        name=floor_data['name'],
        defaults={'description': floor_data['description']}
    )
    floors.append(floor)
    status = "✓ Created" if created else "→ Already exists"
    print(f"\n{status}: {floor_data['name']}")
    print(f"   Floor ID: {floor.id}")

# Create 5 tables in each floor
print("\n" + "="*60)
print("CREATING TABLES")
print("="*60)

for floor in floors:
    print(f"\n{floor.name}:")
    for table_num in range(1, 6):
        table, created = Table.objects.get_or_create(
            floor=floor,
            table_number=table_num,
            defaults={
                'seating_capacity': 4,
                'status': 'available',
                'is_active': True
            }
        )
        status = "✓" if created else "→"
        print(f"  {status} Table {table_num}")
        print(f"     ID: {table.id}")
        print(f"     QR Token: {table.unique_token}")
        print(f"     QR Scan URL: http://localhost:8000/api/v1/tables/table/{table.unique_token}/menu/")

# Show final summary
print("\n" + "="*60)
print("SETUP COMPLETE - SUMMARY")
print("="*60)

for floor in Floor.objects.all():
    tables = floor.tables.all()
    print(f"\n📍 {floor.name}:")
    print(f"   Floor ID: {floor.id}")
    print(f"   Total Tables: {tables.count()}")
    print(f"   Tables: {', '.join([f'T{t.table_number}' for t in tables])}")

print("\n" + "="*60)
print("HOW IT WORKS:")
print("="*60)
print("""
1. CUSTOMER SCANS QR CODE:
   - QR Code points to: /api/v1/tables/table/{token}/menu/
   - System auto-fills: Floor + Table details
   - Customer places order
   
2. WEBSITE ORDER (no floor/table):
   - Placed via: /api/v1/orders/
   - Floor = "NA"
   - Table = "NA"
   
3. STAFF CREATES ORDER:
   - Staff selects Floor + Table manually
   - Or scans QR code for auto-fill
   
4. GENERATE QR CODES:
   - POST: /api/v1/tables/floors/{floor_id}/generate_qr_codes/
   - Downloads all QR codes for a floor
""")

print("\n✅ Hotel setup ready for operations!")
