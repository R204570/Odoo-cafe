from django.urls import path
from django.contrib.auth.views import LogoutView
from . import views

urlpatterns = [
    path('login/', views.LoginFormView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(next_page='login'), name='logout'),
    
    # Dashboard
    path('dashboard/', views.DashboardView.as_view(), name='dashboard'),
    path('', views.DashboardView.as_view(), name='home'),
    
    # Orders
    path('orders/', views.OrdersListView.as_view(), name='orders'),
    path('orders/<uuid:pk>/', views.OrderDetailView.as_view(), name='order_detail'),
    path('orders/<uuid:pk>/invoice/', views.InvoiceView.as_view(), name='order_invoice'),
    path('transactions/', views.TransactionsView.as_view(), name='transactions'),
    path('orders/create/', views.CreateOrderView.as_view(), name='create_order'),
    path('orders/<uuid:pk>/payment/', views.PaymentProcessView.as_view(), name='process_payment'),
    path('orders/<uuid:pk>/refund/', views.RefundOrderView.as_view(), name='refund_order'),
    
    # Payment Processing
    path('payment-success/', views.PaymentSuccessView.as_view(), name='payment_success'),
    
    # Products
    path('products/', views.ProductsListView.as_view(), name='products'),
    path('products/create/', views.CreateProductView.as_view(), name='create_product'),
    path('products/<uuid:pk>/edit/', views.EditProductView.as_view(), name='edit_product'),
    path('products/<uuid:pk>/delete/', views.DeleteProductView.as_view(), name='delete_product'),
    
    # Customers
    path('customers/', views.CustomersListView.as_view(), name='customers'),
    path('customers/<uuid:pk>/', views.CustomerDetailView.as_view(), name='customer_detail'),
    path('customers/create/', views.CreateCustomerView.as_view(), name='create_customer'),
    path('customers/create-ajax/', views.CreateCustomerAjaxView.as_view(), name='create_customer_ajax'),
    path('customers/<uuid:pk>/edit/', views.EditCustomerView.as_view(), name='edit_customer'),
    path('customers/<uuid:pk>/delete/', views.DeleteCustomerView.as_view(), name='delete_customer'),
    
    # Users
    path('users/', views.UsersListView.as_view(), name='users'),
    path('users/create/', views.CreateUserView.as_view(), name='create_user'),
    path('users/<uuid:pk>/edit/', views.EditUserView.as_view(), name='edit_user'),
    path('users/<uuid:pk>/delete/', views.DeleteUserView.as_view(), name='delete_user'),
    
    # Analytics
    path('analytics/', views.AnalyticsView.as_view(), name='analytics'),
    
    # Customer Order Pages (Public)
    path('customer/order/', views.CustomerOrderPageView.as_view(), name='customer_order'),
    path('table/<str:token>/order/', views.QRCodeRedirectView.as_view(), name='qr_order_redirect'),
    path('customer/checkout/', views.CustomerCheckoutView.as_view(), name='customer_checkout'),
    path('customer/loyalty-lookup/', views.LoyaltyLookupView.as_view(), name='loyalty_lookup'),
    path('customer/payment/confirm/', views.CustomerPaymentConfirmView.as_view(), name='customer_payment_confirm'),
    path('customer/payment/cancel/', views.CustomerPaymentCancelView.as_view(), name='customer_payment_cancel'),
    path('customer/wait/<uuid:order_id>/', views.CustomerWaitScreenView.as_view(), name='customer_wait_screen'),
    path('customer/order-tracking/<uuid:order_id>/', views.OrderTrackingView.as_view(), name='order_tracking'),
    
    # Staff Order Management
    path('staff/orders/', views.OrderManagementView.as_view(), name='order_management'),
    path('staff/kitchen-display/', views.KitchenDisplayView.as_view(), name='kitchen_display'),
    path('api/kitchen-display/orders/', views.KitchenDisplayAPIView.as_view(), name='kitchen_display_api'),
    path('api/order-management/orders/', views.OrderManagementAPIView.as_view(), name='order_management_api'),
    path('api/kitchen-status/update/', views.UpdateKitchenStatusAPIView.as_view(), name='update_kitchen_status'),
    
    # Floor Management
    path('floors/', views.FloorsListView.as_view(), name='floors'),
    path('floors/create/', views.CreateFloorView.as_view(), name='create_floor'),
    path('floors/<uuid:pk>/', views.FloorDetailView.as_view(), name='floor_detail'),
    path('floors/<uuid:pk>/delete/', views.DeleteFloorView.as_view(), name='delete_floor'),
    path('floors/<uuid:pk>/tables/create/', views.CreateTableView.as_view(), name='create_table'),
    path('tables/<uuid:pk>/update/', views.UpdateTableView.as_view(), name='update_table'),
    path('tables/<uuid:pk>/delete/', views.DeleteTableView.as_view(), name='delete_table'),
    
    # Table Order Creation (From Customer QR Code Scan)
    path('table/order/create/', views.CreateTableOrderView.as_view(), name='create_table_order'),
    
    # QR Codes Management
    path('qr-codes/', views.QRCodesListView.as_view(), name='qr_codes_list'),
    path('qr-codes/generate/', views.GenerateQRCodesView.as_view(), name='generate_qr_codes'),
    path('qr-codes/<uuid:pk>/rotate/', views.RotateTableTokenView.as_view(), name='rotate_table_token'),
]
