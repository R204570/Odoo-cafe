from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'floors', views.FloorViewSet, basename='floor')
router.register(r'tables', views.TableViewSet, basename='table')
router.register(r'qr-codes', views.TableQRCodeViewSet, basename='qrcode')
router.register(r'table-orders', views.TableOrderViewSet, basename='table-order')

urlpatterns = [
    path('', include(router.urls)),
    path('floor-layout/<uuid:floor_id>/', views.FloorLayoutView.as_view(), name='floor-layout'),
    path('table/<str:token>/menu/', views.TableMenuView.as_view(), name='table-menu'),
    path('table/<str:token>/order/', views.CustomerOrderView.as_view(), name='customer-order'),
    path('table-status/<uuid:table_id>/', views.TableStatusView.as_view(), name='table-status'),
    path('check-table-order/<uuid:table_id>/', views.CheckTableOrderView.as_view(), name='check-table-order'),
]
