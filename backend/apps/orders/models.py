"""
Order Models for CAFE POS System
Handles customer orders, payments, and transactions
"""

import uuid
from django.db import models
from django.core.validators import MinValueValidator

# GST applied on every bill: 18% total, split as 9% CGST + 9% SGST.
GST_RATE = 0.18


class Customer(models.Model):
    """Customer Model with loyalty points"""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=20, unique=True, blank=True, null=True)
    email = models.EmailField(unique=True, blank=True, null=True)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    address = models.TextField(blank=True, null=True)
    city = models.CharField(max_length=100, blank=True, null=True)
    postal_code = models.CharField(max_length=20, blank=True, null=True)
    country = models.CharField(max_length=100, blank=True, null=True)
    loyalty_points = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    profile_image = models.ImageField(upload_to='customers/', blank=True, null=True, help_text='Customer profile picture')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = 'Customer'
        verbose_name_plural = 'Customers'
    
    def __str__(self):
        return f'{self.first_name} {self.last_name}'
    
    @property
    def name(self):
        """Get full name"""
        return f'{self.first_name} {self.last_name}'
    
    @property
    def total_spent(self):
        """Calculate total spent by customer"""
        orders = self.orders.filter(payment_status='completed')
        return sum(float(o.total_amount) for o in orders) if orders else 0


class Order(models.Model):
    """
    Order Model for POS transactions
    Tracks sales, payment status, and customer information
    """
    
    class Meta:
        verbose_name = 'Order'
        verbose_name_plural = 'Orders'
        ordering = ['-created_at']
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('refunded', 'Refunded'),
    ]
    
    PAYMENT_STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('initiated', 'Payment Initiated'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
    ]
    
    PAYMENT_METHOD_CHOICES = [
        ('razorpay', 'Razorpay'),
        ('upi', 'UPI'),
        ('cash', 'Cash'),
        ('card', 'Card'),
        ('mobile', 'Mobile Payment'),
        ('check', 'Check'),
        ('mixed', 'Mixed Payment'),
    ]
    
    KITCHEN_STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('ready', 'Ready'),
        ('completed', 'Completed'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_number = models.CharField(max_length=50, unique=True, blank=True, null=True)
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, blank=True, null=True, related_name='orders')
    
    # Floor & Table Info (for hotel/restaurant orders)
    floor = models.ForeignKey('tables.Floor', on_delete=models.SET_NULL, blank=True, null=True, related_name='floor_orders')
    order_table = models.ForeignKey('tables.Table', on_delete=models.SET_NULL, blank=True, null=True, related_name='table_orders')
    
    order_date = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default='pending')
    payment_status = models.CharField(max_length=50, choices=PAYMENT_STATUS_CHOICES, default='pending')
    kitchen_status = models.CharField(max_length=50, choices=KITCHEN_STATUS_CHOICES, default='pending')
    is_qr_order = models.BooleanField(default=False)  # True if ordered via QR code
    
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    
    payment_method = models.CharField(max_length=50, choices=PAYMENT_METHOD_CHOICES, blank=True, null=True)
    razorpay_order_id = models.CharField(max_length=100, blank=True, null=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, null=True)

    # Loyalty program (earn 10% of amount spent as points, 1 point = ₹1 discount)
    points_redeemed = models.IntegerField(default=0)   # points spent as discount on this order
    points_earned = models.IntegerField(default=0)     # points awarded for this order once paid
    loyalty_processed = models.BooleanField(default=False)  # guard so award/redeem runs only once
    stock_deducted = models.BooleanField(default=False)  # guard so stock is reduced only once

    notes = models.TextField(blank=True, null=True)
    receipt_image = models.ImageField(upload_to='orders/', blank=True, null=True, help_text='Order receipt or document image')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f'Order {self.order_number}'
    
    def get_status_display(self):
        """Get readable status"""
        return dict(self.STATUS_CHOICES).get(self.status, self.status)
    
    def get_payment_status_display(self):
        """Get readable payment status"""
        return dict(self.PAYMENT_STATUS_CHOICES).get(self.payment_status, self.payment_status)
    
    def calculate_totals(self):
        """Recalculate order totals with 18% GST (9% CGST + 9% SGST)."""
        items = self.orderitem_set.all()
        self.subtotal = sum(float(item.price) * item.quantity for item in items)
        self.tax = round(float(self.subtotal) * GST_RATE, 2)  # 18% GST
        self.total_amount = float(self.subtotal) + float(self.tax) - float(self.discount)
        return self.total_amount

    @property
    def items(self):
        """Get order items"""
        return self.orderitem_set.all()

    # --- GST / invoice helpers -------------------------------------------
    @property
    def cgst(self):
        """Central GST — half of the total GST (9%)."""
        return round(float(self.tax) / 2, 2)

    @property
    def sgst(self):
        """State GST — half of the total GST (9%)."""
        return round(float(self.tax) / 2, 2)

    @property
    def gst_percent(self):
        return int(GST_RATE * 100)

    @property
    def invoice_number(self):
        """Human-facing invoice reference."""
        return self.order_number or f"INV-{str(self.id)[:8].upper()}"


class OrderItem(models.Model):
    """Individual line items in an order"""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='orderitem_set')
    product = models.ForeignKey('products.Product', on_delete=models.PROTECT)
    quantity = models.IntegerField(validators=[MinValueValidator(1)])
    price = models.DecimalField(max_digits=10, decimal_places=2)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = 'Order Item'
        verbose_name_plural = 'Order Items'
    
    def __str__(self):
        return f'{self.product} x {self.quantity}'
    
    @property
    def total_price(self):
        """Calculate total price for this item"""
        return float(self.price) * self.quantity


class Payment(models.Model):
    """Payment Model for order transactions"""
    
    PAYMENT_STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('initiated', 'Payment Initiated'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
    ]
    
    PAYMENT_METHOD_CHOICES = [
        ('razorpay', 'Razorpay'),
        ('cash', 'Cash'),
        ('card', 'Card'),
        ('mobile', 'Mobile Payment'),
        ('check', 'Check'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='payments')
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0.01)])
    payment_method = models.CharField(
        max_length=50,
        choices=PAYMENT_METHOD_CHOICES,
        default='razorpay'
    )
    status = models.CharField(max_length=50, choices=PAYMENT_STATUS_CHOICES, default='pending')
    transaction_ref = models.CharField(max_length=255, blank=True, null=True)
    
    # Razorpay specific fields
    razorpay_order_id = models.CharField(max_length=100, blank=True, null=True, unique=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, null=True)
    razorpay_signature = models.CharField(max_length=255, blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = 'Payment'
        verbose_name_plural = 'Payments'
    
    def __str__(self):
        return f'Payment {self.transaction_ref or self.id} - {self.status}'
