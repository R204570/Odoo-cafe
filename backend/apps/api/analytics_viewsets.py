"""
API endpoints for QR codes and analytics
"""

from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from apps.orders.qrcode_service import QRCodeService
from apps.analytics.analytics_service import AnalyticsService


class QRCodeViewSet(viewsets.ViewSet):
    """API endpoints for QR code generation"""
    permission_classes = [IsAuthenticated]
    
    @action(detail=False, methods=['post'])
    def generate_order_qr(self, request):
        """Generate QR code for order"""
        order_id = request.data.get('order_id')
        order_number = request.data.get('order_number')
        
        if not order_id or not order_number:
            return Response(
                {'error': 'order_id and order_number are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            qr_code = QRCodeService.generate_order_qr(order_id, order_number)
            return Response({
                'qr_code': qr_code,
                'order_id': order_id,
                'order_number': order_number
            })
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['post'])
    def generate_product_qr(self, request):
        """Generate QR code for product"""
        product_id = request.data.get('product_id')
        sku = request.data.get('sku')
        
        if not product_id or not sku:
            return Response(
                {'error': 'product_id and sku are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            qr_code = QRCodeService.generate_product_qr(product_id, sku)
            return Response({
                'qr_code': qr_code,
                'product_id': product_id,
                'sku': sku
            })
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['post'])
    def generate_payment_qr(self, request):
        """Generate QR code for payment"""
        payment_id = request.data.get('payment_id')
        amount = request.data.get('amount')
        currency = request.data.get('currency', 'INR')
        
        if not payment_id or not amount:
            return Response(
                {'error': 'payment_id and amount are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            qr_code = QRCodeService.generate_payment_qr(payment_id, amount, currency)
            return Response({
                'qr_code': qr_code,
                'payment_id': payment_id,
                'amount': amount,
                'currency': currency
            })
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AnalyticsViewSet(viewsets.ViewSet):
    """API endpoints for analytics and reporting"""
    permission_classes = [IsAuthenticated]
    
    @action(detail=False, methods=['get'])
    def sales_summary(self, request):
        """Get sales summary"""
        days = request.query_params.get('days', 30)
        
        try:
            data = AnalyticsService.get_sales_summary(int(days))
            return Response(data)
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['get'])
    def daily_sales(self, request):
        """Get daily sales breakdown"""
        days = request.query_params.get('days', 30)
        
        try:
            data = AnalyticsService.get_daily_sales(int(days))
            return Response({'daily_sales': data})
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['get'])
    def top_products(self, request):
        """Get top selling products"""
        limit = request.query_params.get('limit', 10)
        
        try:
            data = AnalyticsService.get_top_products(int(limit))
            return Response({'top_products': data})
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['get'])
    def inventory_status(self, request):
        """Get inventory status"""
        try:
            data = AnalyticsService.get_inventory_status()
            return Response(data)
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['get'])
    def customer_analytics(self, request):
        """Get customer analytics"""
        try:
            data = AnalyticsService.get_customer_analytics()
            return Response(data)
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['get'])
    def payment_summary(self, request):
        """Get payment method summary"""
        try:
            data = AnalyticsService.get_payment_summary()
            return Response({'payment_summary': data})
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['get'])
    def order_status_breakdown(self, request):
        """Get order status breakdown"""
        try:
            data = AnalyticsService.get_order_status_breakdown()
            return Response({'order_status': data})
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['get'])
    def daily_report(self, request):
        """Get comprehensive daily report"""
        try:
            data = AnalyticsService.generate_daily_report()
            return Response(data)
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
