from django.contrib import admin
from .models import User, OAuthToken, MFAMethod


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ['username', 'email', 'is_active', 'is_staff', 'created_at']
    list_filter = ['is_active', 'is_staff', 'created_at']
    search_fields = ['username', 'email', 'first_name', 'last_name']
    readonly_fields = ['id', 'created_at', 'updated_at', 'last_login']


@admin.register(OAuthToken)
class OAuthTokenAdmin(admin.ModelAdmin):
    list_display = ['user_id', 'token_type', 'expires_at', 'is_revoked', 'created_at']
    list_filter = ['token_type', 'is_revoked', 'created_at']
    readonly_fields = ['id', 'created_at']


@admin.register(MFAMethod)
class MFAMethodAdmin(admin.ModelAdmin):
    list_display = ['user_id', 'method_type', 'is_verified', 'is_primary', 'created_at']
    list_filter = ['method_type', 'is_verified', 'is_primary']
    readonly_fields = ['id', 'created_at']
