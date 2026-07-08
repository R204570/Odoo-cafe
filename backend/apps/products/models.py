"""
Product Models for CAFE POS System
Inventory management with audit trail
"""

import uuid
from django.db import models
from django.core.validators import MinValueValidator


class Category(models.Model):
    """Product Category Model"""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, unique=True)
    description = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name_plural = 'Categories'
    
    def __str__(self):
        return self.name


class Product(models.Model):
    """
    Product Model with inventory tracking
    Includes SKU, pricing, and availability management
    """
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sku = models.CharField(
        max_length=100,
        unique=True,
        help_text='Stock Keeping Unit - unique identifier for inventory'
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    image = models.ImageField(upload_to='products/', blank=True, null=True, help_text='Product image')
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, blank=True, null=True, related_name='products')
    
    # Pricing
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )
    cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        blank=True,
        null=True,
        help_text='Cost price for profit calculation'
    )
    
    # Inventory
    quantity_available = models.IntegerField(
        default=0,
        validators=[MinValueValidator(0)]
    )
    quantity_reserved = models.IntegerField(
        default=0,
        validators=[MinValueValidator(0)]
    )
    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        indexes = [
            models.Index(fields=['sku']),
            models.Index(fields=['is_active']),
        ]
    
    def __str__(self):
        return f'{self.name} ({self.sku})'
    
    @property
    def quantity_sold(self):
        """Get total quantity sold"""
        return self.quantity_available - self.quantity_reserved
    
    @property
    def profit_margin(self):
        """Calculate profit margin percentage"""
        if not self.cost or self.price <= 0:
            return 0
        return ((self.price - self.cost) / self.price) * 100


class InventoryLog(models.Model):
    """
    Inventory transaction log for audit trail
    Tracks all inventory movements
    """
    
    REASON_CHOICES = [
        ('sale', 'Sale'),
        ('purchase', 'Purchase'),
        ('adjustment', 'Inventory Adjustment'),
        ('waste', 'Waste/Damage'),
        ('return', 'Customer Return'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='inventory_logs')
    quantity_change = models.IntegerField()
    reason = models.CharField(max_length=100, choices=REASON_CHOICES)
    reference_id = models.CharField(max_length=100, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.UUIDField(blank=True, null=True)
    
    class Meta:
        indexes = [
            models.Index(fields=['created_at']),
        ]
    
    def __str__(self):
        return f'{self.reason} - {self.quantity_change} units on {self.created_at}'
