from django.contrib import admin
from .models import Order, OrderItem, Payment, Customer


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ['first_name', 'last_name', 'email', 'phone', 'loyalty_points', 'is_active']
    list_filter = ['is_active', 'created_at']
    search_fields = ['first_name', 'last_name', 'email', 'phone']


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['order_number', 'customer', 'floor', 'order_table', 'total_amount', 'payment_status', 'status', 'created_at']
    list_filter = ['status', 'payment_status', 'floor', 'order_table', 'created_at']
    search_fields = ['order_number', 'customer__first_name', 'customer__last_name']
    readonly_fields = ['id', 'created_at', 'updated_at']
    fieldsets = (
        ('Order Info', {
            'fields': ('id', 'order_number', 'customer', 'created_at', 'updated_at')
        }),
        ('Hotel/Table Info', {
            'fields': ('floor', 'order_table'),
            'description': 'Floor and table information for dine-in orders'
        }),
        ('Items & Pricing', {
            'fields': ('subtotal', 'tax', 'discount', 'total_amount')
        }),
        ('Payment', {
            'fields': ('payment_method', 'payment_status', 'razorpay_order_id', 'razorpay_payment_id')
        }),
        ('Status & Notes', {
            'fields': ('status', 'notes')
        }),
    )


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ['order', 'product', 'quantity', 'price']
    list_filter = ['order']
    readonly_fields = ['id']


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['order', 'amount', 'payment_method', 'status', 'created_at']
    list_filter = ['status', 'payment_method', 'created_at']
    readonly_fields = ['id', 'created_at', 'updated_at']
