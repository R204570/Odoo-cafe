"""
User Models for CAFE POS System
Security-focused implementation with encryption and MFA support
"""

import uuid
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.validators import EmailValidator
from django.utils.translation import gettext_lazy as _


class CustomUserManager(BaseUserManager):
    """Custom user manager for UUID primary keys"""
    
    def create_user(self, username, email, password=None, **extra_fields):
        """Create and save a regular user"""
        if not username:
            raise ValueError(_('Username is required'))
        if not email:
            raise ValueError(_('Email is required'))
        
        email = self.normalize_email(email)
        user = self.model(username=username, email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user
    
    def create_superuser(self, username, email, password=None, **extra_fields):
        """Create and save a superuser"""
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        
        if not extra_fields.get('is_staff'):
            raise ValueError(_('Superuser must have is_staff=True'))
        if not extra_fields.get('is_superuser'):
            raise ValueError(_('Superuser must have is_superuser=True'))
        
        return self.create_user(username, email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """
    Custom User Model with enhanced security features
    - UUID primary key
    - Email validation
    - MFA support
    - Activity tracking
    """
    
    class Meta:
        db_table = 'cafe_schema.users'
        managed = True
        indexes = [
            models.Index(fields=['username']),
            models.Index(fields=['email']),
            models.Index(fields=['is_active']),
        ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = models.CharField(
        _('Username'),
        max_length=150,
        unique=True,
        help_text=_('Required. 150 characters or fewer.')
    )
    email = models.EmailField(
        _('Email Address'),
        max_length=255,
        unique=True,
        validators=[EmailValidator()]
    )
    first_name = models.CharField(_('First Name'), max_length=150, blank=True)
    last_name = models.CharField(_('Last Name'), max_length=150, blank=True)
    
    is_active = models.BooleanField(
        _('Active'),
        default=True,
        help_text=_('Designates whether this user should be treated as active.')
    )
    is_staff = models.BooleanField(
        _('Staff Status'),
        default=False,
        help_text=_('Designates whether the user can log into this admin site.')
    )
    
    # User role/type
    ROLE_CHOICES = [
        ('admin', 'Administrator'),
        ('staff', 'Staff Member'),
        ('kitchen', 'Kitchen Staff'),
    ]
    role = models.CharField(
        _('User Role'),
        max_length=20,
        choices=ROLE_CHOICES,
        default='staff',
        help_text=_('Designates the user role/type.')
    )
    
    last_login = models.DateTimeField(_('Last Login'), null=True, blank=True)
    created_at = models.DateTimeField(_('Created At'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated At'), auto_now=True)
    
    objects = CustomUserManager()
    
    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = ['email']
    
    def __str__(self):
        return f'{self.username} ({self.email})'
    
    def get_full_name(self):
        """Return the user's full name"""
        return f'{self.first_name} {self.last_name}'.strip() or self.username
    
    @property
    def mfa_enabled(self):
        """Check if MFA is enabled for this user"""
        return self.mfa_methods.filter(is_verified=True).exists()


class OAuthToken(models.Model):
    """
    OAuth 2.0 Token Model
    Stores access and refresh tokens with expiration tracking
    """
    
    class Meta:
        db_table = 'cafe_schema.oauth_tokens'
        managed = False
        indexes = [
            models.Index(fields=['user_id']),
            models.Index(fields=['access_token']),
            models.Index(fields=['created_at']),
        ]
    
    TOKEN_TYPE_CHOICES = [
        ('Bearer', 'Bearer Token'),
        ('Basic', 'Basic Auth'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user_id = models.UUIDField()
    access_token = models.CharField(max_length=500, unique=True)
    refresh_token = models.CharField(max_length=500, unique=True)
    token_type = models.CharField(
        max_length=50,
        choices=TOKEN_TYPE_CHOICES,
        default='Bearer'
    )
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    is_revoked = models.BooleanField(default=False)
    
    def __str__(self):
        return f'Token for user {self.user_id}'
    
    @property
    def is_expired(self):
        """Check if token is expired"""
        from django.utils import timezone
        return self.expires_at <= timezone.now()


class MFAMethod(models.Model):
    """
    Multi-Factor Authentication Methods
    Supports TOTP (Google Authenticator), SMS, and Email verification
    """
    
    class Meta:
        db_table = 'cafe_schema.mfa_methods'
        managed = False
        unique_together = ('user_id', 'method_type', 'is_primary')
        indexes = [
            models.Index(fields=['user_id']),
            models.Index(fields=['method_type']),
        ]
    
    MFA_METHOD_CHOICES = [
        ('totp', 'Time-based One-Time Password (TOTP)'),
        ('sms', 'SMS Code'),
        ('email', 'Email Code'),
        ('backup', 'Backup Codes'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user_id = models.UUIDField()
    method_type = models.CharField(max_length=50, choices=MFA_METHOD_CHOICES)
    secret_key = models.CharField(max_length=255)  # Encrypted
    is_verified = models.BooleanField(default=False)
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f'{self.method_type} MFA for user {self.user_id}'
