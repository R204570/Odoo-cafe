"""
Management command to automatically download and add images to products
Usage: python manage.py add_product_images
"""

import requests
from io import BytesIO
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import InMemoryUploadedFile
from apps.products.models import Product
from PIL import Image

# Image URLs for different product types (using placeholder service)
IMAGE_URLS = {
    'coffee': 'https://via.placeholder.com/500x500/8B4513/FFFFFF?text=Coffee',
    'tea': 'https://via.placeholder.com/500x500/90EE90/000000?text=Tea',
    'espresso': 'https://via.placeholder.com/500x500/654321/FFFFFF?text=Espresso',
    'latte': 'https://via.placeholder.com/500x500/D2B48C/000000?text=Latte',
    'cappuccino': 'https://via.placeholder.com/500x500/A0826D/FFFFFF?text=Cappuccino',
    'mocha': 'https://via.placeholder.com/500x500/6F4E37/FFFFFF?text=Mocha',
    'americano': 'https://via.placeholder.com/500x500/8B7355/FFFFFF?text=Americano',
    'green tea': 'https://via.placeholder.com/500x500/90EE90/000000?text=GreenTea',
    'black tea': 'https://via.placeholder.com/500x500/2F4F4F/FFFFFF?text=BlackTea',
    'juice': 'https://via.placeholder.com/500x500/FF8C00/000000?text=Juice',
    'smoothie': 'https://via.placeholder.com/500x500/FFB6C1/000000?text=Smoothie',
    'cola': 'https://via.placeholder.com/500x500/8B0000/FFFFFF?text=Cola',
    'burger': 'https://via.placeholder.com/500x500/CD853F/000000?text=Burger',
    'pizza': 'https://via.placeholder.com/500x500/DC143C/FFFFFF?text=Pizza',
    'sandwich': 'https://via.placeholder.com/500x500/DAA520/000000?text=Sandwich',
    'salad': 'https://via.placeholder.com/500x500/90EE90/000000?text=Salad',
    'pasta': 'https://via.placeholder.com/500x500/F4A460/000000?text=Pasta',
    'chicken': 'https://via.placeholder.com/500x500/A0522D/FFFFFF?text=Chicken',
    'fish': 'https://via.placeholder.com/500x500/D3D3D3/000000?text=Fish',
    'fries': 'https://via.placeholder.com/500x500/FFD700/000000?text=Fries',
    'cake': 'https://via.placeholder.com/500x500/DEB887/000000?text=Cake',
    'ice cream': 'https://via.placeholder.com/500x500/FFB6C1/000000?text=IceCream',
    'biryani': 'https://via.placeholder.com/500x500/8B4513/FFFFFF?text=Biryani',
    'curry': 'https://via.placeholder.com/500x500/DAA520/000000?text=Curry',
    'pancakes': 'https://via.placeholder.com/500x500/FFE4B5/000000?text=Pancakes',
    'croissant': 'https://via.placeholder.com/500x500/F4A460/000000?text=Croissant',
    'bread': 'https://via.placeholder.com/500x500/D2691E/FFFFFF?text=Bread',
}

class Command(BaseCommand):
    help = 'Download and add images to all products from the internet'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Force update even if product already has an image',
        )
    
    def get_image_url(self, product_name):
        """Get appropriate image URL based on product name"""
        product_lower = product_name.lower()
        
        for keyword, url in IMAGE_URLS.items():
            if keyword in product_lower:
                return url
        
        return IMAGE_URLS['coffee']  # Default
    
    def download_image(self, url):
        """Download image from URL"""
        try:
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            return BytesIO(response.content)
        except Exception as e:
            self.stdout.write(f"    Error downloading: {str(e)}")
            return None
    
    def handle(self, *args, **options):
        force = options.get('force', False)
        products = Product.objects.all()
        
        if not products.exists():
            self.stdout.write(self.style.WARNING("No products found!"))
            return
        
        self.stdout.write(self.style.SUCCESS(f'\n{"="*70}'))
        self.stdout.write(self.style.SUCCESS(f'Adding images to {products.count()} products...'))
        self.stdout.write(self.style.SUCCESS(f'{"="*70}\n'))
        
        success_count = 0
        skip_count = 0
        error_count = 0
        
        for product in products:
            if product.image and not force:
                self.stdout.write(f"⊘ {product.name} - Already has image")
                skip_count += 1
                continue
            
            self.stdout.write(f"\n→ Processing: {product.name}")
            
            # Get image URL
            image_url = self.get_image_url(product.name)
            self.stdout.write(f"  URL: {image_url[:60]}...")
            
            # Download image
            image_bytes = self.download_image(image_url)
            if not image_bytes:
                error_count += 1
                continue
            
            try:
                # Verify it's a valid image
                img = Image.open(image_bytes)
                image_bytes.seek(0)
                
                # Create filename
                filename = f"{product.sku or product.name.lower().replace(' ', '_')}.jpg"
                
                # Save to product
                product.image.save(filename, ContentFile(image_bytes.read()), save=True)
                
                self.stdout.write(self.style.SUCCESS(f'  ✓ Image saved as "{filename}"'))
                success_count += 1
                
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'  ✗ Error saving image: {str(e)}'))
                error_count += 1
        
        self.stdout.write(self.style.SUCCESS(f'\n{"="*70}'))
        self.stdout.write(self.style.SUCCESS(f'Summary:'))
        self.stdout.write(self.style.SUCCESS(f'  ✓ Images added: {success_count}'))
        self.stdout.write(self.style.WARNING(f'  ⊘ Skipped: {skip_count}'))
        self.stdout.write(self.style.ERROR(f'  ✗ Errors: {error_count}'))
        self.stdout.write(self.style.SUCCESS(f'  Total products: {products.count()}'))
        self.stdout.write(self.style.SUCCESS(f'{"="*70}\n'))
        
        self.stdout.write(self.style.SUCCESS('Done! Refresh your browser to see the images.'))
