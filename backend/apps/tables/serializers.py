from rest_framework import serializers
from .models import Floor, Table, TableQRCode, TableOrder


class FloorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Floor
        fields = ['id', 'name', 'description', 'is_active', 'created_at', 'updated_at']


class TableSerializer(serializers.ModelSerializer):
    floor_name = serializers.CharField(source='floor.name', read_only=True)
    qr_code_url = serializers.SerializerMethodField()

    class Meta:
        model = Table
        fields = [
            'id', 'floor', 'floor_name', 'table_number', 'unique_token',
            'seating_capacity', 'status', 'position_x', 'position_y',
            'is_active', 'current_order', 'qr_code_url', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'unique_token', 'created_at', 'updated_at']

    def get_qr_code_url(self, obj):
        try:
            if hasattr(obj, 'qr_code'):
                return obj.qr_code.qr_url
        except TableQRCode.DoesNotExist:
            pass
        return None


class TableQRCodeSerializer(serializers.ModelSerializer):
    table_info = TableSerializer(source='table', read_only=True)

    class Meta:
        model = TableQRCode
        fields = ['id', 'table', 'table_info', 'qr_data', 'qr_url', 'token', 'created_at']
        read_only_fields = ['id', 'qr_data', 'created_at']


class TableOrderSerializer(serializers.ModelSerializer):
    table_number = serializers.CharField(source='table.table_number', read_only=True)
    floor_name = serializers.CharField(source='table.floor.name', read_only=True)
    order_number = serializers.CharField(source='order.order_number', read_only=True)

    class Meta:
        model = TableOrder
        fields = [
            'id', 'table', 'table_number', 'floor_name', 'order',
            'order_number', 'customer_name', 'guest_count',
            'session_start', 'session_end'
        ]
        read_only_fields = ['id', 'session_start']
