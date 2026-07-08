from django.db import models
from django.contrib.auth.models import User
import uuid
import secrets

class Floor(models.Model):
    """Restaurant floor/section management"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, unique=True)
    description = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Floors"
        ordering = ['name']

    def __str__(self):
        return self.name


class Table(models.Model):
    """Restaurant table management"""
    TABLE_STATUS_CHOICES = (
        ('available', 'Available'),
        ('occupied', 'Occupied'),
        ('reserved', 'Reserved'),
        ('closed', 'Closed'),
    )
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    floor = models.ForeignKey(Floor, on_delete=models.CASCADE, related_name='tables')
    table_number = models.IntegerField()
    unique_token = models.CharField(max_length=50, unique=True, default=secrets.token_urlsafe)
    seating_capacity = models.IntegerField(default=4)
    status = models.CharField(max_length=20, choices=TABLE_STATUS_CHOICES, default='available')
    position_x = models.FloatField(default=0)  # For floor layout positioning
    position_y = models.FloatField(default=0)
    is_active = models.BooleanField(default=True)
    current_order = models.OneToOneField(
        'orders.Order',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='table'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('floor', 'table_number')
        ordering = ['floor', 'table_number']

    def __str__(self):
        return f"{self.floor.name} - Table {self.table_number}"


class TableQRCode(models.Model):
    """QR codes for table ordering"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    table = models.OneToOneField(Table, on_delete=models.CASCADE, related_name='qr_code')
    qr_data = models.TextField()  # Base64 encoded QR code image
    qr_url = models.CharField(max_length=500)  # URL that QR code points to
    token = models.CharField(max_length=50, unique=True)  # Unique token for URL
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Table QR Codes"

    def __str__(self):
        return f"QR Code for {self.table}"


class TableOrder(models.Model):
    """Link between tables and orders"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    table = models.ForeignKey(Table, on_delete=models.CASCADE, related_name='orders_history')
    order = models.ForeignKey('orders.Order', on_delete=models.CASCADE, related_name='table_records')
    customer_name = models.CharField(max_length=255, blank=True, null=True)
    guest_count = models.IntegerField(default=1)
    session_start = models.DateTimeField(auto_now_add=True)
    session_end = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-session_start']

    def __str__(self):
        return f"{self.table} - Order {self.order.order_number}"
