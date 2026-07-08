from rest_framework import serializers
from .models import Category, Product, InventoryLog


class CategorySerializer(serializers.ModelSerializer):
    """Serializer for Category model"""
    
    class Meta:
        model = Category
        fields = ['id', 'name', 'description', 'is_active', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class ProductSerializer(serializers.ModelSerializer):
    """Serializer for Product model with read-only calculated fields"""
    
    profit_margin = serializers.ReadOnlyField()
    quantity_sold = serializers.ReadOnlyField()
    
    class Meta:
        model = Product
        fields = [
            'id', 'sku', 'name', 'description', 'category_id',
            'price', 'cost', 'quantity_available', 'quantity_reserved',
            'quantity_sold', 'profit_margin', 'is_active', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class InventoryLogSerializer(serializers.ModelSerializer):
    """Serializer for Inventory Log"""
    
    class Meta:
        model = InventoryLog
        fields = ['id', 'product_id', 'quantity_change', 'reason', 'reference_id', 'created_at', 'created_by']
        read_only_fields = ['id', 'created_at']
