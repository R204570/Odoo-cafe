#!/usr/bin/env python
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cafe_project.settings.development")
django.setup()

from apps.tables.models import Floor, Table, TableQRCode
from apps.orders.qrcode_service import QRCodeService

f = Floor.objects.first()
if f:
    print(f"🏪 Generating QR codes for {f.name}...\n")
    
    for table in f.tables.all().order_by('table_number'):
        # Generate QR code
        qr_image = QRCodeService.generate_order_qr(
            order_id=str(table.id),
            order_number=f"TABLE-{table.table_number}"
        )
        
        # Create or update TableQRCode
        qr_code, created = TableQRCode.objects.update_or_create(
            table=table,
            defaults={
                'qr_data': qr_image,
                'token': table.unique_token,
                'qr_url': f"http://localhost:8000/api/v1/tables/table/{table.unique_token}/menu/"
            }
        )
        
        status_text = "✅ Created" if created else "🔄 Updated"
        print(f"{status_text}: Table {table.table_number} QR Code")
        print(f"   Token: {table.unique_token[:20]}...")
        print(f"   URL: http://localhost:8000/api/v1/tables/table/{table.unique_token}/menu/\n")
    
    print(f"✨ QR code generation complete for all {f.tables.count()} tables!")
else:
    print("❌ No floor found")
