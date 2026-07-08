"""
CAFE POS Django Project - Main URLs Configuration
API versioning and endpoint organization
"""

from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView

# API URLs
api_urlpatterns = [
    # Authentication & Users
    path('auth/', include('apps.users.urls')),
    
    # Products
    path('products/', include('apps.products.urls')),
    
    # Orders
    path('orders/', include('apps.orders.urls')),
    
    # Customers
    path('customers/', include('apps.customers.urls')),
    
    # Tables & Floor Management
    path('tables/', include('apps.tables.urls')),
    
    # Analytics
    path('analytics/', include('apps.analytics.urls')),
    
    # Audit Logs
    path('audit/', include('apps.audit.urls')),
]

urlpatterns = [
    # Admin
    path('admin/', admin.site.urls),
    
    # Frontend Views (Django Templates)
    path('', include('apps.frontend.urls')),
    
    # API v1
    path('api/v1/', include(api_urlpatterns)),
    
    # API Schema Documentation
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
]

# Serve static and media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
