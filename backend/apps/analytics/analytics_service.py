"""
Analytics Service for CAFE POS System
Provides sales metrics, inventory tracking, and business intelligence
"""

from django.db.models import Sum, Count, Avg
from django.utils import timezone
from datetime import timedelta, datetime
from decimal import Decimal


class AnalyticsService:
    """Service for generating analytics and reports"""
    
    @staticmethod
    def get_sales_summary(days: int = 30):
        """
        Get sales summary for specified days
        
        Args:
            days: Number of days to look back
            
        Returns:
            Dictionary with sales metrics
        """
        from apps.orders.models import Order
        
        start_date = timezone.now() - timedelta(days=days)
        
        orders = Order.objects.filter(
            created_at__gte=start_date,
            payment_status='completed'
        )
        
        total_sales = orders.aggregate(
            total=Sum('total_amount'),
            count=Count('id'),
            avg=Avg('total_amount')
        )
        
        return {
            'total_revenue': float(total_sales['total'] or 0),
            'total_orders': total_sales['count'] or 0,
            'average_order_value': float(total_sales['avg'] or 0),
            'period_days': days
        }
    
    @staticmethod
    def get_daily_sales(days: int = 30):
        """
        Get daily sales breakdown
        
        Args:
            days: Number of days to include
            
        Returns:
            List of daily sales data
        """
        from apps.orders.models import Order
        
        start_date = timezone.now() - timedelta(days=days)
        
        orders = Order.objects.filter(
            created_at__gte=start_date,
            payment_status='completed'
        ).extra(
            select={'date': 'DATE(created_at)'}
        ).values('date').annotate(
            sales=Sum('total_amount'),
            orders=Count('id')
        ).order_by('date')
        
        return [
            {
                'date': str(order['date']),
                'sales': float(order['sales'] or 0),
                'orders': order['orders']
            }
            for order in orders
        ]
    
    @staticmethod
    def get_top_products(limit: int = 10):
        """
        Get top selling products
        
        Args:
            limit: Number of products to return
            
        Returns:
            List of top products with sales data
        """
        from apps.orders.models import OrderItem
        
        items = OrderItem.objects.values(
            'product__id',
            'product__name',
            'product__sku'
        ).annotate(
            total_sold=Sum('quantity'),
            total_revenue=Sum('price')
        ).order_by('-total_sold')[:limit]
        
        return [
            {
                'product_id': str(item['product__id']),
                'name': item['product__name'],
                'sku': item['product__sku'],
                'quantity_sold': item['total_sold'],
                'revenue': float(item['total_revenue'] or 0)
            }
            for item in items
        ]
    
    @staticmethod
    def get_inventory_status():
        """
        Get current inventory status
        
        Returns:
            Dictionary with inventory metrics
        """
        from apps.products.models import Product
        
        products = Product.objects.all()
        
        total_value = sum(
            float(p.quantity_available) * float(p.price)
            for p in products
        )
        
        low_stock = products.filter(quantity_available__lt=10).count()
        
        return {
            'total_products': products.count(),
            'total_units': sum(p.quantity_available for p in products),
            'inventory_value': total_value,
            'low_stock_items': low_stock,
            'active_products': products.filter(is_active=True).count()
        }
    
    @staticmethod
    def get_customer_analytics():
        """
        Get customer analytics
        
        Returns:
            Dictionary with customer metrics
        """
        from apps.orders.models import Customer, Order
        
        customers = Customer.objects.all()
        
        total_customers = customers.count()
        customers_with_orders = customers.filter(orders__isnull=False).distinct().count()
        
        # Average customer lifetime value
        orders = Order.objects.filter(payment_status='completed')
        total_revenue = orders.aggregate(Sum('total_amount'))['total_amount__sum'] or 0
        avg_clv = float(total_revenue) / total_customers if total_customers > 0 else 0
        
        return {
            'total_customers': total_customers,
            'active_customers': customers_with_orders,
            'average_customer_lifetime_value': avg_clv,
            'total_loyalty_points': customers.aggregate(Sum('loyalty_points'))['loyalty_points__sum'] or 0
        }
    
    @staticmethod
    def get_payment_summary():
        """
        Get payment method summary
        
        Returns:
            Dictionary with payment statistics by method
        """
        from apps.orders.models import Order
        
        payment_methods = Order.objects.filter(
            payment_status='completed'
        ).values('payment_method').annotate(
            count=Count('id'),
            total=Sum('total_amount')
        )
        
        return [
            {
                'method': item['payment_method'] or 'Unknown',
                'transactions': item['count'],
                'revenue': float(item['total'] or 0)
            }
            for item in payment_methods
        ]
    
    @staticmethod
    def get_order_status_breakdown():
        """
        Get breakdown of orders by status
        
        Returns:
            Dictionary with order status distribution
        """
        from apps.orders.models import Order
        
        statuses = Order.objects.values('status').annotate(
            count=Count('id')
        )
        
        return [
            {
                'status': item['status'],
                'count': item['count']
            }
            for item in statuses
        ]
    
    @staticmethod
    def generate_daily_report(date: datetime = None):
        """
        Generate comprehensive daily report
        
        Args:
            date: Date to generate report for (defaults to today)
            
        Returns:
            Dictionary with complete daily report
        """
        if date is None:
            date = timezone.now().date()
        
        from apps.orders.models import Order
        
        # Start and end of day
        start = timezone.make_aware(datetime.combine(date, datetime.min.time()))
        end = timezone.make_aware(datetime.combine(date, datetime.max.time()))
        
        orders = Order.objects.filter(
            created_at__range=[start, end],
            payment_status='completed'
        )
        
        return {
            'date': str(date),
            'total_sales': float(orders.aggregate(Sum('total_amount'))['total_amount__sum'] or 0),
            'total_orders': orders.count(),
            'average_order_value': float(
                orders.aggregate(Avg('total_amount'))['total_amount__avg'] or 0
            ),
            'payment_methods': AnalyticsService.get_payment_summary(),
            'top_products': AnalyticsService.get_top_products(limit=5)
        }
