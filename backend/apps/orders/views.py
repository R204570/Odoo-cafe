from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter
from django.utils import timezone
import uuid
from .models import Order, OrderItem, Payment, Customer
from .serializers import OrderSerializer, OrderItemSerializer, PaymentSerializer, CustomerSerializer
from .razorpay_service import razorpay_service


class CustomerViewSet(viewsets.ModelViewSet):
    """ViewSet for Customer management"""
    
    queryset = Customer.objects.filter(is_active=True)
    serializer_class = CustomerSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ['first_name', 'last_name', 'email', 'phone']
    ordering_fields = ['created_at', 'loyalty_points']
    ordering = ['-created_at']


class OrderViewSet(viewsets.ModelViewSet):
    """ViewSet for Order management"""
    
    queryset = Order.objects.all()
    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['status', 'payment_method', 'customer_id']
    search_fields = ['order_number']
    ordering_fields = ['order_date', 'total']
    ordering = ['-order_date']
    
    def perform_create(self, serializer):
        """Generate order number on creation"""
        order_number = f"ORD-{timezone.now().strftime('%Y%m%d%H%M%S')}-{str(uuid.uuid4())[:8].upper()}"
        serializer.save(order_number=order_number, user_id=self.request.user.id)
    
    @action(detail=True, methods=['POST'])
    def complete_order(self, request, pk=None):
        """Mark order as completed"""
        order = self.get_object()
        order.status = 'completed'
        order.save()
        return Response({'status': 'Order completed'})
    
    @action(detail=True, methods=['POST'])
    def cancel_order(self, request, pk=None):
        """Cancel an order"""
        order = self.get_object()
        order.status = 'cancelled'
        order.save()
        return Response({'status': 'Order cancelled'})
    
    @action(detail=True, methods=['POST'])
    def apply_discount(self, request, pk=None):
        """Apply a discount to an order (server-clamped)."""
        order = self.get_object()
        try:
            discount_amount = float(request.data.get('discount_amount', 0) or 0)
        except (TypeError, ValueError):
            discount_amount = 0.0
        # Recompute subtotal + GST from line items, then clamp the discount so it
        # can never be negative or exceed the bill (prevents free/negative orders).
        order.calculate_totals()
        gross = float(order.subtotal) + float(order.tax)
        order.discount = max(0.0, min(discount_amount, gross))
        order.calculate_totals()
        order.save()
        return Response({
            'discount': order.discount,
            'total': order.total_amount,
        })


class PaymentViewSet(viewsets.ModelViewSet):
    """ViewSet for Payment management with Razorpay integration"""
    
    queryset = Payment.objects.all()
    serializer_class = PaymentSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ['order_id', 'status', 'payment_method']
    ordering_fields = ['created_at', 'amount']
    ordering = ['-created_at']
    
    @action(detail=False, methods=['POST'])
    def create_razorpay_order(self, request):
        """Create a Razorpay order for payment"""
        try:
            order_id = request.data.get('order_id')
            
            if not order_id:
                return Response(
                    {'error': 'order_id is required'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Get the order
            order = Order.objects.get(id=order_id)
            amount = float(order.total)
            
            # Create Razorpay order
            result = razorpay_service.create_order(
                amount=amount,
                customer_id=str(order.customer_id or order.id),
                notes={
                    'order_number': order.order_number,
                    'customer_id': str(order.customer_id or 'guest'),
                }
            )
            
            if not result['success']:
                return Response(
                    {'error': result['error']},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Generate payment QR code
            qr_result = razorpay_service.generate_payment_qr(
                razorpay_order_id=result['order_id'],
                amount=amount,
                order_number=order.order_number
            )
            
            # Create payment record
            payment = Payment.objects.create(
                order_id=order.id,
                amount=order.total,
                payment_method='razorpay',
                status='initiated',
                razorpay_order_id=result['order_id'],
                transaction_ref=result['order_id']
            )
            
            return Response({
                'success': True,
                'payment_id': str(payment.id),
                'razorpay_order_id': result['order_id'],
                'amount': amount,
                'key_id': razorpay_service.key_id,
                'order_number': order.order_number,
                'qr_code': qr_result.get('qr_code') if qr_result.get('success') else None,
                'qr_data': qr_result.get('data') if qr_result.get('success') else None
            }, status=status.HTTP_201_CREATED)
        
        except Order.DoesNotExist:
            return Response(
                {'error': 'Order not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    @action(detail=False, methods=['POST'])
    def verify_razorpay_payment(self, request):
        """Verify Razorpay payment signature"""
        try:
            razorpay_payment_id = request.data.get('razorpay_payment_id')
            razorpay_order_id = request.data.get('razorpay_order_id')
            razorpay_signature = request.data.get('razorpay_signature')
            payment_id = request.data.get('payment_id')
            
            if not all([razorpay_payment_id, razorpay_order_id, razorpay_signature, payment_id]):
                return Response(
                    {'error': 'Missing required fields'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Verify signature
            is_valid = razorpay_service.verify_payment(
                razorpay_payment_id,
                razorpay_order_id,
                razorpay_signature
            )
            
            if not is_valid:
                return Response(
                    {'error': 'Invalid payment signature'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Update payment record
            payment = Payment.objects.get(id=payment_id)
            payment.razorpay_payment_id = razorpay_payment_id
            payment.razorpay_signature = razorpay_signature
            payment.status = 'completed'
            payment.save()
            
            # Update order status
            order = Order.objects.get(id=payment.order_id)
            order.status = 'completed'
            order.save()
            
            return Response({
                'success': True,
                'message': 'Payment verified successfully',
                'payment_id': str(payment.id),
                'order_id': str(order.id)
            })
        
        except Payment.DoesNotExist:
            return Response(
                {'error': 'Payment record not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        except Order.DoesNotExist:
            return Response(
                {'error': 'Order not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    @action(detail=True, methods=['POST'])
    def refund_payment(self, request, pk=None):
        """Process payment refund"""
        try:
            payment = self.get_object()
            
            if not payment.razorpay_payment_id:
                return Response(
                    {'error': 'No Razorpay payment to refund'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Process refund
            refund_result = razorpay_service.refund_payment(
                payment.razorpay_payment_id,
                float(payment.amount)
            )
            
            if not refund_result['success']:
                return Response(
                    {'error': refund_result['error']},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Update payment status
            payment.status = 'refunded'
            payment.save()
            
            # Update order status
            order = Order.objects.get(id=payment.order_id)
            order.status = 'refunded'
            order.save()
            
            return Response({
                'success': True,
                'refund_id': refund_result['refund_id'],
                'amount': float(payment.amount),
                'message': 'Payment refunded successfully'
            })
        
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
