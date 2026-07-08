from django.contrib import admin
from .models import Category, Product, InventoryLog


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'is_active', 'created_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['name']


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['sku', 'name', 'price', 'quantity_available', 'category_id', 'is_active']
    list_filter = ['category_id', 'is_active', 'created_at']
    search_fields = ['sku', 'name']
    readonly_fields = ['id', 'created_at', 'updated_at']


@admin.register(InventoryLog)
class InventoryLogAdmin(admin.ModelAdmin):
    list_display = ['product_id', 'quantity_change', 'reason', 'created_at', 'created_by']
    list_filter = ['reason', 'created_at']
    readonly_fields = ['id', 'created_at']
