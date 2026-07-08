"""
Script to automatically add images to products from the internet
Downloads images and associates them with products
"""

import os
import django
import requests
from io import BytesIO
from django.core.files.base import ContentFile
from pathlib import Path

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafe_project.settings')
django.setup()

from apps.products.models import Product
from PIL import Image

# Image search queries for different product types
IMAGE_QUERIES = {
    'coffee': 'https://images.unsplash.com/photo-1559056199-641a0ac8b3f7?w=500&h=500&fit=crop',
    'tea': 'https://images.unsplash.com/photo-1597318972485-0ffc1f4752a5?w=500&h=500&fit=crop',
    'espresso': 'https://images.unsplash.com/photo-1514432324607-2e467ad76fbe?w=500&h=500&fit=crop',
    'latte': 'https://images.unsplash.com/photo-1517668808822-9ebb02ae2a0e?w=500&h=500&fit=crop',
    'cappuccino': 'https://images.unsplash.com/photo-1517668808822-9ebb02ae2a0e?w=500&h=500&fit=crop',
    'mocha': 'https://images.unsplash.com/photo-1559056199-641a0ac8b3f7?w=500&h=500&fit=crop',
    'americano': 'https://images.unsplash.com/photo-1493857671505-72967e2e2760?w=500&h=500&fit=crop',
    'macchiato': 'https://images.unsplash.com/photo-1559056199-641a0ac8b3f7?w=500&h=500&fit=crop',
    'green tea': 'https://images.unsplash.com/photo-1597318972485-0ffc1f4752a5?w=500&h=500&fit=crop',
    'black tea': 'https://images.unsplash.com/photo-1597318972485-0ffc1f4752a5?w=500&h=500&fit=crop',
    'oolong': 'https://images.unsplash.com/photo-1597318972485-0ffc1f4752a5?w=500&h=500&fit=crop',
    'herbal': 'https://images.unsplash.com/photo-1597318972485-0ffc1f4752a5?w=500&h=500&fit=crop',
    'juice': 'https://images.unsplash.com/photo-1600271886742-f049cd451bba?w=500&h=500&fit=crop',
    'smoothie': 'https://images.unsplash.com/photo-1590301157890-4810ed352733?w=500&h=500&fit=crop',
    'water': 'https://images.unsplash.com/photo-1517668808822-9ebb02ae2a0e?w=500&h=500&fit=crop',
    'coke': 'https://images.unsplash.com/photo-1587573956585-207b97c4cd6f?w=500&h=500&fit=crop',
    'burger': 'https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=500&h=500&fit=crop',
    'pizza': 'https://images.unsplash.com/photo-1565299585323-38d6b0865b47?w=500&h=500&fit=crop',
    'sandwich': 'https://images.unsplash.com/photo-1527457881594-4dc5666b7d68?w=500&h=500&fit=crop',
    'salad': 'https://images.unsplash.com/photo-1546069901-ba9599a7e63c?w=500&h=500&fit=crop',
    'pasta': 'https://images.unsplash.com/photo-1621996346565-e3dbc646d9a9?w=500&h=500&fit=crop',
    'chicken': 'https://images.unsplash.com/photo-1598103442097-8b74394b95c6?w=500&h=500&fit=crop',
    'fish': 'https://images.unsplash.com/photo-1580959375944-abd7e991f971?w=500&h=500&fit=crop',
    'fries': 'https://images.unsplash.com/photo-1585238341710-4b6c6649f3b2?w=500&h=500&fit=crop',
    'dessert': 'https://images.unsplash.com/photo-1578985545062-69928b1d9587?w=500&h=500&fit=crop',
    'cake': 'https://images.unsplash.com/photo-1578985545062-69928b1d9587?w=500&h=500&fit=crop',
    'ice cream': 'https://images.unsplash.com/photo-1563805042-7684c019e1cb?w=500&h=500&fit=crop',
}

def get_image_url_for_product(product_name):
    """Get appropriate image URL based on product name"""
    product_lower = product_name.lower()
    
    # Try to find exact match
    for keyword, url in IMAGE_QUERIES.items():
        if keyword in product_lower:
            return url
    
    # Default to coffee if no match found
    return IMAGE_QUERIES['coffee']

def download_image(url, product_name):
    """Download image from URL"""
    try:
        print(f"  Downloading image for '{product_name}'...", end=" ")
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        print("✓ Downloaded")
        return BytesIO(response.content)
    except Exception as e:
        print(f"✗ Error: {str(e)}")
        return None

def add_images_to_products():
    """Add images to all products"""
    products = Product.objects.all()
    
    if not products.exists():
        print("No products found!")
        return
    
    print(f"\n{'='*60}")
    print(f"Adding images to {products.count()} products...")
    print(f"{'='*60}\n")
    
    success_count = 0
    skip_count = 0
    
    for product in products:
        if product.image:
            print(f"⊘ {product.name} - Already has image, skipping")
            skip_count += 1
            continue
        
        print(f"\n→ {product.name}")
        
        # Get appropriate image URL
        image_url = get_image_url_for_product(product.name)
        
        # Download image
        image_bytes = download_image(image_url, product.name)
        if not image_bytes:
            print(f"  ✗ Failed to add image")
            continue
        
        try:
            # Verify it's a valid image
            img = Image.open(image_bytes)
            image_bytes.seek(0)
            
            # Create filename
            filename = f"{product.sku or product.name.lower().replace(' ', '_')}.jpg"
            
            # Save to product
            product.image.save(
                filename,
                ContentFile(image_bytes.read()),
                save=True
            )
            
            print(f"  ✓ Image saved as '{filename}'")
            success_count += 1
            
        except Exception as e:
            print(f"  ✗ Error saving image: {str(e)}")
    
    print(f"\n{'='*60}")
    print(f"Summary:")
    print(f"  ✓ Images added: {success_count}")
    print(f"  ⊘ Skipped: {skip_count}")
    print(f"  Total products: {products.count()}")
    print(f"{'='*60}\n")

if __name__ == '__main__':
    add_images_to_products()
    print("Done! Refresh your browser to see the images.")
