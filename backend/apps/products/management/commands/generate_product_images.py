"""
Management command to generate local placeholder images for products
"""

from io import BytesIO
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from apps.products.models import Product
from PIL import Image, ImageDraw, ImageFont
import random

class Command(BaseCommand):
    help = 'Generate placeholder images for all products'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Force update even if product already has an image',
        )
    
    def generate_color(self, product_name):
        """Generate a consistent color based on product name"""
        # Color palette for different product types
        colors = {
            'coffee': '#8B4513',
            'tea': '#90EE90',
            'espresso': '#654321',
            'juice': '#FF8C00',
            'smoothie': '#FFB6C1',
            'cola': '#8B0000',
            'burger': '#CD853F',
            'pizza': '#DC143C',
            'pasta': '#F4A460',
            'chicken': '#A0522D',
            'fish': '#D3D3D3',
            'fries': '#FFD700',
            'cake': '#DEB887',
            'ice cream': '#FFB6C1',
            'salad': '#90EE90',
            'bread': '#D2691E',
        }
        
        product_lower = product_name.lower()
        for keyword, color in colors.items():
            if keyword in product_lower:
                return color
        
        return '#' + '%06x' % random.randint(0, 0xFFFFFF)
    
    def generate_image(self, product_name, bg_color):
        """Generate a simple placeholder image with text"""
        # Create image
        img = Image.new('RGB', (500, 500))
        # Convert hex color to RGB
        bg_color = bg_color.lstrip('#')
        rgb = tuple(int(bg_color[i:i+2], 16) for i in (0, 2, 4))
        
        # Fill with color
        img.paste(rgb)
        
        # Draw text
        draw = ImageDraw.Draw(img)
        
        # Text settings
        text = product_name
        text_color = (255, 255, 255)
        
        # Split text if too long
        words = text.split()
        if len(words) > 1:
            line1 = ' '.join(words[:len(words)//2])
            line2 = ' '.join(words[len(words)//2:])
            
            draw.text((50, 200), line1, fill=text_color)
            draw.text((50, 290), line2, fill=text_color)
        else:
            draw.text((50, 220), text, fill=text_color)
        
        # Add "Product" label at bottom
        draw.text((150, 430), "Product Image", fill=text_color)
        
        # Convert to bytes
        img_bytes = BytesIO()
        img.save(img_bytes, format='JPEG', quality=85)
        img_bytes.seek(0)
        return img_bytes
    
    def handle(self, *args, **options):
        force = options.get('force', False)
        products = Product.objects.all()
        
        if not products.exists():
            self.stdout.write(self.style.WARNING("No products found!"))
            return
        
        self.stdout.write(self.style.SUCCESS(f'\n{"="*70}'))
        self.stdout.write(self.style.SUCCESS(f'Generating images for {products.count()} products...'))
        self.stdout.write(self.style.SUCCESS(f'{"="*70}\n'))
        
        success_count = 0
        skip_count = 0
        
        for product in products:
            if product.image and not force:
                self.stdout.write(f"⊘ {product.name} - Already has image")
                skip_count += 1
                continue
            
            self.stdout.write(f"→ Generating image for: {product.name}... ", ending='')
            
            try:
                # Generate color
                bg_color = self.generate_color(product.name)
                
                # Generate image
                img_bytes = self.generate_image(product.name, bg_color)
                
                # Create filename
                filename = f"{product.sku or product.name.lower().replace(' ', '_')}.jpg"
                
                # Save to product
                product.image.save(filename, ContentFile(img_bytes.read()), save=True)
                
                self.stdout.write(self.style.SUCCESS('✓'))
                success_count += 1
                
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'✗ Error: {str(e)}'))
        
        self.stdout.write(self.style.SUCCESS(f'\n{"="*70}'))
        self.stdout.write(self.style.SUCCESS(f'Summary:'))
        self.stdout.write(self.style.SUCCESS(f'  ✓ Images generated: {success_count}'))
        self.stdout.write(self.style.WARNING(f'  ⊘ Skipped: {skip_count}'))
        self.stdout.write(self.style.SUCCESS(f'  Total products: {products.count()}'))
        self.stdout.write(self.style.SUCCESS(f'{"="*70}\n'))
        
        self.stdout.write(self.style.SUCCESS('Done! Refresh your browser to see the images.'))
