from django.core.management.base import BaseCommand
from django.conf import settings
from apps.tables.models import Table, TableQRCode
import qrcode
from io import BytesIO
import base64
import os

class Command(BaseCommand):
    help = 'Generate QR codes for all tables'

    def add_arguments(self, parser):
        parser.add_argument(
            '--site-url',
            type=str,
            default='http://localhost:8000',
            help='Base URL for QR codes (default: http://localhost:8000)',
        )

    def handle(self, *args, **options):
        site_url = options.get('site_url', 'http://localhost:8000')
        tables = Table.objects.filter(is_active=True)
        created_count = 0
        updated_count = 0

        self.stdout.write(f"Using base URL: {site_url}\n")

        for table in tables:
            try:
                # Generate QR code URL (pointing to the customer order page)
                token = table.unique_token
                qr_url = f"{site_url}/table/{token}/order/"
                
                self.stdout.write(f"Generating QR for {table.floor.name} - Table {table.table_number}")
                
                # Create QR code
                qr = qrcode.QRCode(
                    version=1,
                    error_correction=qrcode.constants.ERROR_CORRECT_L,
                    box_size=10,
                    border=2,
                )
                qr.add_data(qr_url)
                qr.make(fit=True)
                
                # Convert to image
                img = qr.make_image(fill_color="black", back_color="white")
                
                # Convert to base64
                buffer = BytesIO()
                img.save(buffer, format='PNG')
                buffer.seek(0)
                qr_base64 = base64.b64encode(buffer.getvalue()).decode()
                qr_data = f"data:image/png;base64,{qr_base64}"
                
                # Create or update QR code record
                qr_code, created = TableQRCode.objects.update_or_create(
                    table=table,
                    defaults={
                        'qr_data': qr_data,
                        'qr_url': qr_url,
                        'token': token,
                    }
                )
                
                if created:
                    created_count += 1
                    self.stdout.write(self.style.SUCCESS(f"  ✓ Created QR code"))
                else:
                    updated_count += 1
                    self.stdout.write(self.style.SUCCESS(f"  ✓ Updated QR code"))
                    
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"  ✗ Error: {str(e)}"))

        self.stdout.write(self.style.SUCCESS(f"\n✓ Complete!"))
        self.stdout.write(f"  Created: {created_count}")
        self.stdout.write(f"  Updated: {updated_count}")
        self.stdout.write(f"  Total tables: {tables.count()}")

