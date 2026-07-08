from django.contrib import admin
from .models import Floor, Table, TableQRCode, TableOrder


@admin.register(Floor)
class FloorAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active', 'created_at', 'get_table_count')
    search_fields = ('name',)
    list_filter = ('is_active', 'created_at')
    
    def get_table_count(self, obj):
        return obj.tables.count()
    get_table_count.short_description = 'Total Tables'


@admin.register(Table)
class TableAdmin(admin.ModelAdmin):
    list_display = ('table_number', 'floor', 'status', 'seating_capacity', 'is_active')
    list_filter = ('floor', 'status', 'is_active')
    search_fields = ('table_number', 'unique_token')
    readonly_fields = ('unique_token', 'id', 'created_at', 'updated_at')
    fieldsets = (
        ('Basic Information', {
            'fields': ('id', 'floor', 'table_number', 'seating_capacity')
        }),
        ('Status', {
            'fields': ('status', 'current_order', 'is_active')
        }),
        ('Positioning', {
            'fields': ('position_x', 'position_y')
        }),
        ('Token', {
            'fields': ('unique_token',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(TableQRCode)
class TableQRCodeAdmin(admin.ModelAdmin):
    list_display = ('table', 'token', 'created_at')
    search_fields = ('token', 'table__table_number')
    readonly_fields = ('id', 'qr_data', 'created_at', 'updated_at')


@admin.register(TableOrder)
class TableOrderAdmin(admin.ModelAdmin):
    list_display = ('table', 'order', 'guest_count', 'session_start', 'session_end')
    list_filter = ('table__floor', 'session_start')
    search_fields = ('customer_name', 'order__order_number')
    readonly_fields = ('id', 'session_start')
