"""
Management command to populate database with dummy data
"""

from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from apps.products.models import Category, Product
from apps.orders.models import Order, OrderItem, Customer
from apps.tables.models import Floor, Table
from decimal import Decimal
from datetime import datetime, timedelta
import random
import uuid

User = get_user_model()


class Command(BaseCommand):
    help = 'Populate database with dummy data for testing'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('🚀 Starting dummy data population...\n'))

        # 1. Create Categories
        self.stdout.write('📁 Creating categories...')
        categories_data = [
            {'name': 'Beverages', 'description': 'Hot and cold drinks'},
            {'name': 'Appetizers', 'description': 'Starters and snacks'},
            {'name': 'Main Courses', 'description': 'Delicious main dishes'},
            {'name': 'Desserts', 'description': 'Sweet treats'},
            {'name': 'Breakfast', 'description': 'Morning specials'},
        ]
        
        categories = {}
        for cat_data in categories_data:
            cat, created = Category.objects.get_or_create(
                name=cat_data['name'],
                defaults={'description': cat_data['description'], 'is_active': True}
            )
            categories[cat_data['name']] = cat
            status = '✅ Created' if created else '🔄 Exists'
            self.stdout.write(f"  {status}: {cat.name}")

        # 2. Create Products
        self.stdout.write('\n🍽️  Creating products...')
        products_data = {
            'Beverages': [
                {'name': 'Coffee', 'price': '3.50', 'description': 'Freshly brewed espresso'},
                {'name': 'Tea', 'price': '2.50', 'description': 'Assorted hot tea'},
                {'name': 'Cola', 'price': '2.00', 'description': 'Refreshing cola drink'},
                {'name': 'Orange Juice', 'price': '3.00', 'description': 'Fresh orange juice'},
                {'name': 'Water', 'price': '1.00', 'description': 'Bottled water'},
            ],
            'Appetizers': [
                {'name': 'Spring Rolls', 'price': '5.00', 'description': 'Crispy spring rolls'},
                {'name': 'Samosa', 'price': '4.00', 'description': 'Traditional samosa'},
                {'name': 'Bruschetta', 'price': '6.00', 'description': 'Toasted bread with toppings'},
                {'name': 'Nachos', 'price': '5.50', 'description': 'Crispy nachos with cheese'},
                {'name': 'Calamari', 'price': '7.00', 'description': 'Fried calamari rings'},
            ],
            'Main Courses': [
                {'name': 'Grilled Fish', 'price': '12.00', 'description': 'Fresh grilled fish'},
                {'name': 'Chicken Biryani', 'price': '10.00', 'description': 'Fragrant rice with chicken'},
                {'name': 'Beef Steak', 'price': '15.00', 'description': 'Premium beef steak'},
                {'name': 'Pasta Carbonara', 'price': '11.00', 'description': 'Classic Italian pasta'},
                {'name': 'Vegetable Curry', 'price': '8.00', 'description': 'Mixed vegetable curry'},
            ],
            'Desserts': [
                {'name': 'Chocolate Cake', 'price': '5.00', 'description': 'Rich chocolate cake'},
                {'name': 'Ice Cream', 'price': '4.00', 'description': 'Assorted ice cream flavors'},
                {'name': 'Cheesecake', 'price': '6.00', 'description': 'Creamy cheesecake'},
                {'name': 'Brownie', 'price': '4.50', 'description': 'Fudgy brownie'},
                {'name': 'Tiramisu', 'price': '5.50', 'description': 'Italian tiramisu'},
            ],
            'Breakfast': [
                {'name': 'Pancakes', 'price': '7.00', 'description': 'Fluffy pancakes with syrup'},
                {'name': 'Omelette', 'price': '6.00', 'description': 'Cheese omelette'},
                {'name': 'Toast & Jam', 'price': '3.00', 'description': 'Toasted bread with jam'},
                {'name': 'Fruit Bowl', 'price': '5.00', 'description': 'Fresh fruit salad'},
                {'name': 'Bacon & Eggs', 'price': '7.50', 'description': 'Bacon with fried eggs'},
            ],
        }
        
        products = {}
        for category_name, products_list in products_data.items():
            for prod_data in products_list:
                # Generate unique SKU from category and product name
                sku = f"{category_name.upper()[:3]}-{prod_data['name'].upper()[:3]}-{uuid.uuid4().hex[:6]}"
                prod, created = Product.objects.get_or_create(
                    name=prod_data['name'],
                    defaults={
                        'sku': sku,
                        'category': categories[category_name],
                        'price': Decimal(prod_data['price']),
                        'description': prod_data['description'],
                        'is_active': True
                    }
                )
                products[prod_data['name']] = prod
                status = '✅ Created' if created else '🔄 Exists'
                self.stdout.write(f"  {status}: {prod.name} - ${prod.price}")

        # 3. Create Customers (using Customer model)
        self.stdout.write('\n👥 Creating customers...')
        customers_data = [
            {'first_name': 'John', 'last_name': 'Doe', 'email': 'john@example.com', 'phone': '9876543210'},
            {'first_name': 'Jane', 'last_name': 'Smith', 'email': 'jane@example.com', 'phone': '9876543211'},
            {'first_name': 'Bob', 'last_name': 'Johnson', 'email': 'bob@example.com', 'phone': '9876543212'},
            {'first_name': 'Alice', 'last_name': 'Brown', 'email': 'alice@example.com', 'phone': '9876543213'},
            {'first_name': 'Charlie', 'last_name': 'Wilson', 'email': 'charlie@example.com', 'phone': '9876543214'},
        ]
        
        customers_list = []
        for cust_data in customers_data:
            customer, created = Customer.objects.get_or_create(
                email=cust_data['email'],
                defaults={
                    'first_name': cust_data['first_name'],
                    'last_name': cust_data['last_name'],
                    'phone': cust_data['phone'],
                }
            )
            customers_list.append(customer)
            status = '✅ Created' if created else '🔄 Exists'
            self.stdout.write(f"  {status}: {customer.name}")

        # 4. Create Sample Orders
        self.stdout.write('\n📦 Creating sample orders...')
        
        try:
            floor = Floor.objects.first()
            tables = floor.tables.all() if floor else []
            
            if tables.exists():
                for i, table in enumerate(tables[:3]):  # Create orders for first 3 tables
                    order, created = Order.objects.get_or_create(
                        order_number=f'ORD-{1000 + i}',
                        defaults={
                            'customer': random.choice(customers_list),
                            'status': random.choice(['pending', 'completed', 'pending']),
                            'total_amount': Decimal('0.00'),
                            'payment_status': 'completed' if random.random() > 0.5 else 'pending',
                        }
                    )
                    
                    if created:
                        # Add random items to order
                        num_items = random.randint(2, 4)
                        selected_products = random.sample(list(products.values()), num_items)
                        total = Decimal('0.00')
                        
                        for product in selected_products:
                            quantity = random.randint(1, 3)
                            item_price = product.price * quantity
                            total += item_price
                            
                            OrderItem.objects.create(
                                order=order,
                                product=product,
                                quantity=quantity,
                                price=product.price
                            )
                        
                        # Calculate totals
                        order.calculate_totals()
                        order.save()
                        self.stdout.write(f"  ✅ Created: Order {order.order_number} for Table {table.table_number}")
                    else:
                        self.stdout.write(f"  🔄 Exists: Order {order.order_number}")
        except Exception as e:
            self.stdout.write(self.style.WARNING(f"  ⚠️  Could not create orders: {str(e)}"))

        # 5. Summary
        self.stdout.write(self.style.SUCCESS('\n✨ Dummy data population complete!\n'))
        self.stdout.write(self.style.SUCCESS('📊 Summary:'))
        self.stdout.write(f"  ✅ Categories: {Category.objects.count()}")
        self.stdout.write(f"  ✅ Products: {Product.objects.count()}")
        self.stdout.write(f"  ✅ Customers: {Customer.objects.count()}")
        self.stdout.write(f"  ✅ Orders: {Order.objects.count()}")
        self.stdout.write(f"  ✅ Order Items: {OrderItem.objects.count()}")
        self.stdout.write(f"  ✅ Tables: {Table.objects.count()}")
        self.stdout.write(self.style.SUCCESS('\n🎉 Ready to test!\n'))
