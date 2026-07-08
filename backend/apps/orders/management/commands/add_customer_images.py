"""
Management command to download customer profile images from the internet
Downloads images for customer profiles
"""

import os
import requests
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from apps.orders.models import Customer


class Command(BaseCommand):
    help = 'Download and assign profile images to customers from the internet'

    # Sample image URLs for customer avatars (using placeholder services)
    # These are generic avatar images that work well for customer profiles
    CUSTOMER_AVATAR_URLS = {
        'male': [
            'https://i.pravatar.cc/150?img=1',
            'https://i.pravatar.cc/150?img=2',
            'https://i.pravatar.cc/150?img=3',
            'https://i.pravatar.cc/150?img=4',
            'https://i.pravatar.cc/150?img=5',
            'https://i.pravatar.cc/150?img=6',
            'https://i.pravatar.cc/150?img=7',
            'https://i.pravatar.cc/150?img=8',
        ],
        'female': [
            'https://i.pravatar.cc/150?img=47',
            'https://i.pravatar.cc/150?img=48',
            'https://i.pravatar.cc/150?img=49',
            'https://i.pravatar.cc/150?img=50',
            'https://i.pravatar.cc/150?img=51',
            'https://i.pravatar.cc/150?img=52',
            'https://i.pravatar.cc/150?img=53',
            'https://i.pravatar.cc/150?img=54',
        ]
    }

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('Starting customer image download...'))

        customers_without_images = Customer.objects.filter(
            profile_image__exact=''
        ) | Customer.objects.filter(profile_image__isnull=True)

        total_customers = customers_without_images.count()
        self.stdout.write(f'Found {total_customers} customers without images')

        success_count = 0
        error_count = 0
        male_index = 0
        female_index = 0

        for customer in customers_without_images:
            try:
                # Determine gender based on first name or alternate
                # Using a simple heuristic: if first name ends with 'a', likely female
                is_female = customer.first_name.lower().endswith('a')
                
                if is_female:
                    url = self.CUSTOMER_AVATAR_URLS['female'][female_index % len(self.CUSTOMER_AVATAR_URLS['female'])]
                    female_index += 1
                else:
                    url = self.CUSTOMER_AVATAR_URLS['male'][male_index % len(self.CUSTOMER_AVATAR_URLS['male'])]
                    male_index += 1

                self.stdout.write(f'Downloading image for {customer.name}...')
                
                response = requests.get(url, timeout=10)
                response.raise_for_status()

                # Generate filename
                filename = f'customer_{customer.id}.jpg'
                
                # Save to profile_image field
                customer.profile_image.save(
                    filename,
                    ContentFile(response.content),
                    save=True
                )
                
                self.stdout.write(self.style.SUCCESS(f'✓ {customer.name}: {filename}'))
                success_count += 1

            except requests.RequestException as e:
                self.stdout.write(self.style.WARNING(f'✗ Error downloading for {customer.name}: {str(e)}'))
                error_count += 1
            except Exception as e:
                self.stdout.write(self.style.WARNING(f'✗ Error processing {customer.name}: {str(e)}'))
                error_count += 1

        # Summary
        self.stdout.write('\n' + '='*60)
        self.stdout.write(self.style.SUCCESS(f'✓ Images added: {success_count}'))
        self.stdout.write(self.style.WARNING(f'⊘ Skipped: 0'))
        self.stdout.write(self.style.WARNING(f'✗ Errors: {error_count}'))
        self.stdout.write(self.style.WARNING(f'Total customers: {total_customers}'))
        self.stdout.write('='*60)
