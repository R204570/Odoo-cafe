from rest_framework import serializers
from .models import User, MFAMethod


class UserSerializer(serializers.ModelSerializer):
    """Serializer for User model"""
    
    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'first_name', 'last_name',
            'is_active', 'is_staff', 'last_login', 'created_at', 'updated_at'
        ]
        # SECURITY: privilege/status fields must never be settable through the
        # API (would allow a normal user to grant themselves is_staff). Only the
        # Django admin / management commands change these.
        read_only_fields = [
            'id', 'is_active', 'is_staff', 'last_login', 'created_at', 'updated_at'
        ]


class UserCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating new users"""
    
    password = serializers.CharField(write_only=True, min_length=12)
    password_confirm = serializers.CharField(write_only=True, min_length=12)
    
    class Meta:
        model = User
        fields = [
            'username', 'email', 'password', 'password_confirm',
            'first_name', 'last_name'
        ]
    
    def validate(self, data):
        if data['password'] != data['password_confirm']:
            raise serializers.ValidationError({'password': 'Passwords do not match'})
        return data
    
    def create(self, validated_data):
        validated_data.pop('password_confirm')
        password = validated_data.pop('password')
        user = User.objects.create_user(password=password, **validated_data)
        return user


class MFAMethodSerializer(serializers.ModelSerializer):
    """Serializer for MFA Methods"""
    
    class Meta:
        model = MFAMethod
        fields = ['id', 'method_type', 'is_verified', 'is_primary', 'created_at']
        read_only_fields = ['id', 'created_at']
