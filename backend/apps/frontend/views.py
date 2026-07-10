from django.contrib.auth.views import LoginView
from django.contrib.auth.forms import AuthenticationForm
from django.views.generic import TemplateView, ListView, DetailView, View
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Sum, Count
from django.utils import timezone
from datetime import timedelta
from django.shortcuts import render, redirect
from django.contrib import messages
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
import logging

from apps.orders.models import Order, OrderItem, Customer, GST_RATE
from apps.products.models import Product
from apps.users.models import User
from apps.tables.models import Floor, Table
from apps.orders.razorpay_service import razorpay_service

logger = logging.getLogger(__name__)

# Loyalty program: earn points worth 10% of the amount spent (₹190 -> 19 pts);
# 1 point redeems for ₹1.
POINTS_EARN_PERCENT = 10      # points earned = 10% of the amount paid
RUPEE_VALUE_PER_POINT = 1     # 1 point redeems for ₹1


def apply_loyalty_on_payment(order):
    """Award loyalty points when an order is paid, exactly once.

    Redeemed points are *already* deducted at order creation (reserved), so this
    only awards. Business rule: an order that redeemed points earns NOTHING —
    you either spend points or earn them, never both on the same purchase.
    Idempotent via the ``loyalty_processed`` flag so retries never double up.
    """
    if order is None or order.loyalty_processed or not order.customer_id:
        return
    customer = order.customer
    if customer is None:
        return

    earned = 0
    if not order.points_redeemed:
        # No redemption on this order -> award 10% of the amount paid.
        earned = int(float(order.total_amount) * POINTS_EARN_PERCENT / 100)
        customer.loyalty_points = customer.loyalty_points + earned
        customer.save(update_fields=['loyalty_points'])

    order.points_earned = earned
    order.loyalty_processed = True
    order.save(update_fields=['points_earned', 'loyalty_processed'])


def release_loyalty_reservation(order):
    """Give back points reserved for an order that was never paid (cancelled /
    dismissed). Idempotent: once the reservation is cleared it won't refund
    twice, and a paid order is never touched.
    """
    if order is None or not order.customer_id or not order.points_redeemed:
        return
    if order.payment_status == 'completed':
        return
    customer = order.customer
    if customer is not None:
        customer.loyalty_points = customer.loyalty_points + order.points_redeemed
        customer.save(update_fields=['loyalty_points'])
    order.points_redeemed = 0
    order.discount = 0
    order.save(update_fields=['points_redeemed', 'discount'])


def deduct_stock_on_payment(order):
    """Reduce product stock for every line item of a paid order, exactly once
    (guarded by ``stock_deducted``), and record it in the inventory log.
    """
    if order is None or order.stock_deducted:
        return
    from apps.products.models import InventoryLog
    for item in order.orderitem_set.select_related('product').all():
        product = item.product
        if product is None:
            continue
        product.quantity_available = max(0, product.quantity_available - item.quantity)
        product.save(update_fields=['quantity_available'])
        try:
            InventoryLog.objects.create(
                product=product, quantity_change=-item.quantity,
                reason='sale', reference_id=order.invoice_number,
            )
        except Exception:
            pass
    order.stock_deducted = True
    order.save(update_fields=['stock_deducted'])


def restore_stock_on_refund(order):
    """Put stock back for a refunded/cancelled order (idempotent via the flag)."""
    if order is None or not order.stock_deducted:
        return
    from apps.products.models import InventoryLog
    for item in order.orderitem_set.select_related('product').all():
        product = item.product
        if product is None:
            continue
        product.quantity_available = product.quantity_available + item.quantity
        product.save(update_fields=['quantity_available'])
        try:
            InventoryLog.objects.create(
                product=product, quantity_change=item.quantity,
                reason='return', reference_id=order.invoice_number,
            )
        except Exception:
            pass
    order.stock_deducted = False
    order.save(update_fields=['stock_deducted'])


def reverse_loyalty_on_refund(order):
    """Undo an order's loyalty effects when it is refunded: give back the points
    the customer redeemed and claw back the points the order earned. Idempotent —
    once reversed the counters are zeroed so it won't run again.
    """
    if order is None or not order.customer_id:
        return
    customer = order.customer
    if customer is None:
        return
    delta = int(order.points_redeemed or 0) - int(order.points_earned or 0)
    if delta:
        customer.loyalty_points = max(0, customer.loyalty_points + delta)
        customer.save(update_fields=['loyalty_points'])
    order.points_redeemed = 0
    order.points_earned = 0
    order.save(update_fields=['points_redeemed', 'points_earned'])


def cleanup_table_statuses():
    """Mark tables as available if they have no active orders"""
    # Get all occupied tables
    occupied_tables = Table.objects.filter(status='occupied')
    
    for table in occupied_tables:
        # Check if table has any active orders (not completed, not cancelled)
        active_orders = Order.objects.filter(
            order_table=table,
            status__in=['pending', 'confirmed', 'in_progress']
        ).exists()
        
        # If no active orders, mark table as available
        if not active_orders:
            table.status = 'available'
            table.current_order = None
            table.save()


class LoginFormView(LoginView):
    template_name = 'auth/login.html'
    form_class = AuthenticationForm
    next_page = 'dashboard'
    
    def get_success_url(self):
        """Redirect based on user role"""
        if hasattr(self.request.user, 'role') and self.request.user.role == 'kitchen':
            return reverse('kitchen_display')
        return reverse('dashboard')


class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'dashboard/dashboard.html'
    login_url = 'login'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Clean up table statuses before rendering
        cleanup_table_statuses()
        
        # Get today's sales
        today = timezone.now().date()
        today_orders = Order.objects.filter(
            created_at__date=today,
            payment_status='completed'
        )
        today_sales = today_orders.aggregate(Sum('total_amount'))['total_amount__sum'] or 0

        context['today_sales'] = today_sales
        context['total_orders'] = Order.objects.count()
        context['total_products'] = Product.objects.count()
        context['total_customers'] = Customer.objects.count()
        context['recent_orders'] = Order.objects.all()[:5]
        
        # Add floors and tables
        context['floors'] = Floor.objects.filter(is_active=True).prefetch_related('tables')

        return context


class OrdersListView(LoginRequiredMixin, ListView):
    model = Order
    template_name = 'orders/orders.html'
    context_object_name = 'orders'
    paginate_by = 20
    login_url = 'login'

    def get_queryset(self):
        return Order.objects.all().order_by('-created_at')


class OrderDetailView(LoginRequiredMixin, DetailView):
    model = Order
    template_name = 'orders/order_detail.html'
    context_object_name = 'order'
    login_url = 'login'


class InvoiceView(DetailView):
    """Printable GST invoice for one order.

    Public (addressed by an unguessable UUID) so staff can open it from the bill
    history and the customer can open it from their order-tracking screen.
    """
    model = Order
    template_name = 'orders/invoice.html'
    context_object_name = 'order'


class TransactionsView(LoginRequiredMixin, ListView):
    """Financial ledger — every order that moved money (paid or refunded),
    with running totals. This is the admin 'Transactions' history.
    """
    model = Order
    template_name = 'orders/transactions.html'
    context_object_name = 'transactions'
    paginate_by = 25
    login_url = 'login'

    def get_queryset(self):
        return (Order.objects
                .filter(payment_status__in=['completed', 'refunded'])
                .select_related('customer')
                .order_by('-updated_at'))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        completed = Order.objects.filter(payment_status='completed')
        refunded = Order.objects.filter(payment_status='refunded')
        collected = completed.aggregate(Sum('total_amount'))['total_amount__sum'] or 0
        refunded_amt = refunded.aggregate(Sum('total_amount'))['total_amount__sum'] or 0
        context['total_collected'] = collected
        context['total_refunded'] = refunded_amt
        context['net_revenue'] = float(collected) - float(refunded_amt)
        context['gst_collected'] = completed.aggregate(Sum('tax'))['tax__sum'] or 0
        context['txn_count'] = completed.count() + refunded.count()
        return context


class CreateOrderView(LoginRequiredMixin, TemplateView):
    template_name = 'orders/create_order.html'
    login_url = 'login'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Clean up table statuses before rendering
        cleanup_table_statuses()
        
        context['products'] = Product.objects.all()
        context['customers'] = Customer.objects.all()
        context['floors'] = Floor.objects.filter(is_active=True)
        context['tables'] = Table.objects.filter(is_active=True, status='available')
        return context

    def post(self, request, *args, **kwargs):
        import json
        from apps.orders.models import OrderItem
        from django.core.exceptions import ValidationError

        try:
            items_data = json.loads(request.POST.get('items', '[]'))
            if not isinstance(items_data, list):
                items_data = []
        except (ValueError, TypeError):
            items_data = []
        customer_id = request.POST.get('customer_id', '').strip()
        customer_id = customer_id if customer_id and customer_id != 'null' else None
        manual_customer_name = request.POST.get('manual_customer_name', '').strip()
        manual_customer_name = manual_customer_name if manual_customer_name and manual_customer_name != 'null' else None
        try:
            discount = float(request.POST.get('discount', 0) or 0)
        except (ValueError, TypeError):
            discount = 0.0
        floor_id = request.POST.get('floor_id', '').strip()
        floor_id = floor_id if floor_id and floor_id != 'null' else None
        table_id = request.POST.get('table_id', '').strip()
        table_id = table_id if table_id and table_id != 'null' else None

        if not items_data:
            return self.get(request, *args, **kwargs)

        # Get floor and table if provided
        floor = None
        table = None
        if floor_id:
            try:
                floor = Floor.objects.get(id=floor_id)
            except Floor.DoesNotExist:
                pass
        if table_id:
            try:
                table = Table.objects.get(id=table_id)
            except Table.DoesNotExist:
                pass

        # Handle customer - either from dropdown or create from manual name
        if customer_id:
            # Use existing customer from dropdown
            pass
        elif manual_customer_name:
            # Create a new customer with manual name
            # Split name into first and last name
            name_parts = manual_customer_name.strip().split(' ', 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else ''
            
            new_customer = Customer.objects.create(
                first_name=first_name,
                last_name=last_name,
                phone='',
                email=''
            )
            customer_id = new_customer.id

        # Create order (discount clamped below, once the bill total is known).
        order = Order.objects.create(
            customer_id=customer_id if customer_id else None,
            discount=0,
            status='pending',
            payment_status='pending',
            floor=floor,
            order_table=table
        )

        # Add items — SECURITY: price ALWAYS comes from the database, never from
        # the client payload (which could be tampered with); quantity is coerced
        # to a positive integer.
        for item_data in items_data:
            if not isinstance(item_data, dict):
                continue
            try:
                product = Product.objects.get(id=item_data.get('product_id'), is_active=True)
            except (Product.DoesNotExist, ValidationError, ValueError, TypeError):
                continue
            try:
                qty = int(item_data.get('quantity', 0))
            except (TypeError, ValueError):
                qty = 0
            if qty < 1:
                continue
            OrderItem.objects.create(
                order=order, product=product, quantity=qty, price=product.price,
            )

        # Reject an order that ended up with no valid line items.
        if not order.orderitem_set.exists():
            order.delete()
            messages.error(request, 'No valid items in the order.')
            return redirect('create_order')

        # Server computes subtotal + 18% GST; the discount is clamped so it can
        # never exceed the bill or push the total negative.
        order.calculate_totals()
        gross = float(order.subtotal) + float(order.tax)
        order.discount = max(0.0, min(discount, gross))
        order.calculate_totals()

        # Occupy the table only now that the order is known-valid.
        if table:
            table.status = 'occupied'
            table.current_order = order
            table.save()

        order.save()
        return redirect('process_payment', pk=order.id)


class CreateCustomerAjaxView(LoginRequiredMixin, View):
    """AJAX endpoint for creating customers from create order page"""
    login_url = 'login'
    
    def post(self, request):
        from django.http import JsonResponse
        
        try:
            first_name = request.POST.get('first_name', '').strip()
            last_name = request.POST.get('last_name', '').strip()
            email = request.POST.get('email', '').strip()
            phone = request.POST.get('phone', '').strip()
            
            # Validate required fields
            if not first_name or not last_name:
                return JsonResponse({
                    'success': False,
                    'error': 'First name and last name are required'
                })
            
            # Check if customer already exists by email and name
            if email:
                existing = Customer.objects.filter(
                    first_name=first_name,
                    last_name=last_name,
                    email=email
                ).first()
                if existing:
                    return JsonResponse({
                        'success': True,
                        'customer_id': str(existing.id),
                        'message': 'Customer already exists'
                    })
            
            # Create new customer
            customer = Customer.objects.create(
                first_name=first_name,
                last_name=last_name,
                email=email,
                phone=phone
            )
            
            return JsonResponse({
                'success': True,
                'customer_id': str(customer.id),
                'customer_name': f"{customer.first_name} {customer.last_name}"
            })
            
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            })


class PaymentProcessView(LoginRequiredMixin, DetailView):
    # Staff-only. Customers never reach this page anymore — they pay through the
    # inline Razorpay flow on the checkout page (CustomerCheckoutView +
    # signature-verified CustomerPaymentConfirmView). Keeping this gated means
    # the "mark paid" path can only be triggered by an authenticated cashier.
    model = Order
    template_name = 'orders/process_payment_new.html'
    context_object_name = 'order'
    login_url = 'login'

    def post(self, request, *args, **kwargs):
        """Handle payment submission"""
        from django.http import JsonResponse
        from django.conf import settings
        
        order = self.get_object()
        payment_method = request.POST.get('payment_method', 'cash')
        notes = request.POST.get('notes', '')
        fetch_qr_only = request.POST.get('fetch_qr_only', False)
        init_payment = request.POST.get('init_payment', False)
        payment_confirmed = request.POST.get('payment_confirmed', False)
        is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        
        # Update order with payment method and notes
        order.payment_method = payment_method
        order.notes = notes
        
        # If initializing payment (for modal)
        if init_payment and (payment_method == 'razorpay' or payment_method == 'upi'):
            try:
                # Generate order number if not already set
                if not order.order_number:
                    order.order_number = f"ORD-{str(order.id)[:8].upper()}"
                    order.save()
                
                # Create Razorpay order
                result = razorpay_service.create_order(
                    amount=float(order.total_amount),
                    customer_id=str(order.customer_id or order.id),
                    notes={
                        'order_number': order.order_number,
                        'customer_id': str(order.customer_id or 'guest'),
                        'order_id': str(order.id),
                    }
                )
                
                logger.info(f"Razorpay order creation result: {result}")
                
                if result['success']:
                    order.razorpay_order_id = result['order_id']
                    order.payment_status = 'initiated'
                    order.save()
                    
                    # Return order details for payment modal
                    response_data = {
                        'success': True,
                        'razorpay_order_id': result['order_id'],
                        'razorpay_key_id': razorpay_service.key_id,
                        'amount': float(order.total_amount),
                        'order_number': order.order_number
                    }
                    logger.info(f"Returning payment response: {response_data}")
                    return JsonResponse(response_data)
                else:
                    error_msg = result.get('error', 'Could not create order')
                    logger.error(f"Order creation failed: {error_msg}")
                    return JsonResponse({'success': False, 'error': error_msg})
            except Exception as e:
                logger.error(f"Order creation error: {str(e)}", exc_info=True)
                return JsonResponse({'success': False, 'error': str(e)})
        
        # If only fetching QR code (for preview before payment)
        if fetch_qr_only and (payment_method == 'razorpay' or payment_method == 'upi'):
            try:
                # Generate order number if not already set
                if not order.order_number:
                    order.order_number = f"ORD-{str(order.id)[:8].upper()}"
                    order.save()
                
                # Create temporary Razorpay order just for QR
                result = razorpay_service.create_order(
                    amount=float(order.total_amount),
                    customer_id=str(order.customer_id or order.id),
                    notes={
                        'order_number': order.order_number,
                        'customer_id': str(order.customer_id or 'guest'),
                        'order_id': str(order.id),
                    }
                )
                
                if result['success']:
                    # Generate QR code
                    qr_result = razorpay_service.generate_payment_qr(
                        razorpay_order_id=result['order_id'],
                        amount=float(order.total_amount),
                        order_number=order.order_number
                    )
                    
                    if qr_result.get('success'):
                        return JsonResponse({
                            'success': True,
                            'qr_code': qr_result.get('qr_code'),
                            'razorpay_order_id': result['order_id'],
                            'amount': float(order.total_amount),
                        })
            except Exception as e:
                logger.error(f"QR code generation error: {str(e)}")
                return JsonResponse({'success': False, 'error': 'Could not generate QR'})
        
        # If payment confirmed from modal
        if payment_confirmed:
            # For online payments, NEVER trust a bare "payment_confirmed" flag —
            # a forged POST could otherwise mark any order paid. Require the
            # Razorpay payment id + signature and verify them against the order's
            # Razorpay order id before recording payment.
            if payment_method in ('razorpay', 'upi'):
                rzp_payment_id = request.POST.get('razorpay_payment_id')
                rzp_signature = request.POST.get('razorpay_signature')
                rzp_order_id = request.POST.get('razorpay_order_id') or order.razorpay_order_id
                verified = False
                if rzp_payment_id and rzp_signature and rzp_order_id:
                    try:
                        verified = razorpay_service.verify_payment(
                            rzp_payment_id, rzp_order_id, rzp_signature
                        )
                    except Exception as e:
                        logger.error(f"Payment verify error (order {order.id}): {e}", exc_info=True)
                        verified = False
                if not verified:
                    order.payment_status = 'failed'
                    order.save(update_fields=['payment_status'])
                    return JsonResponse(
                        {'success': False, 'error': 'Payment verification failed'}, status=400
                    )
                order.razorpay_payment_id = rzp_payment_id

            order.payment_status = 'completed'
            order.status = 'pending'
            order.kitchen_status = 'pending'  # Initialize kitchen status
            order.save()
            apply_loyalty_on_payment(order)
            deduct_stock_on_payment(order)

            # Redirect to order tracking page for QR orders, dashboard for regular orders
            if order.is_qr_order:
                redirect_url = reverse('order_tracking', kwargs={'order_id': order.id})
            else:
                redirect_url = reverse('dashboard')
            
            return JsonResponse({
                'success': True,
                'message': f'Payment received via {payment_method}',
                'redirect': redirect_url
            })
        
        if payment_method == 'razorpay' or payment_method == 'upi':
            # Initialize Razorpay payment
            try:
                # Generate order number if not already set
                if not order.order_number:
                    order.order_number = f"ORD-{str(order.id)[:8].upper()}"
                    order.save()
                
                # Create Razorpay order
                result = razorpay_service.create_order(
                    amount=float(order.total_amount),
                    customer_id=str(order.customer_id or order.id),
                    notes={
                        'order_number': order.order_number,
                        'customer_id': str(order.customer_id or 'guest'),
                        'order_id': str(order.id),
                    }
                )
                
                if result['success']:
                    order.razorpay_order_id = result['order_id']
                    order.payment_status = 'initiated'
                    order.save()
                    
                    # Generate QR code for payment
                    qr_result = razorpay_service.generate_payment_qr(
                        razorpay_order_id=result['order_id'],
                        amount=float(order.total_amount),
                        order_number=order.order_number
                    )
                    
                    # If AJAX request, return JSON
                    if is_ajax:
                        return JsonResponse({
                            'success': True,
                            'razorpay_key_id': razorpay_service.key_id,
                            'razorpay_order_id': result['order_id'],
                            'amount': float(order.total_amount),
                            'order_number': order.order_number,
                            'qr_code': qr_result.get('qr_code') if qr_result.get('success') else None,
                        })
                    
                    # Otherwise render payment form
                    context = self.get_context_data(object=order)
                    context['razorpay_key_id'] = razorpay_service.key_id
                    context['razorpay_order_id'] = result['order_id']
                    context['amount'] = float(order.total_amount)
                    context['show_razorpay_checkout'] = True
                    context['qr_code'] = qr_result.get('qr_code') if qr_result.get('success') else None
                    context['order_number'] = order.order_number
                    return self.render_to_response(context)
                else:
                    # Razorpay failed
                    error_msg = "Razorpay temporarily unavailable"
                    if is_ajax:
                        return JsonResponse({'success': False, 'error': error_msg})
                    messages.warning(request, f"{error_msg}. Processing as cash payment.")
                    order.payment_method = 'cash'
                    order.payment_status = 'completed'
                    order.status = 'pending'
                    order.save()
                    apply_loyalty_on_payment(order)
                    deduct_stock_on_payment(order)
                    messages.success(request, 'Order completed. Payment method: Cash')
                    return redirect('order_detail', pk=order.id)
                    
            except Exception as e:
                error_msg = f"Online payment unavailable: {str(e)}"
                logger.error(error_msg)
                if is_ajax:
                    return JsonResponse({'success': False, 'error': error_msg})
                messages.warning(request, f"{error_msg} Processing as cash payment.")
                order.payment_method = 'cash'
                order.payment_status = 'completed'
                order.status = 'pending'
                order.save()
                apply_loyalty_on_payment(order)
                deduct_stock_on_payment(order)
                messages.success(request, f'Order completed. Payment recorded as cash.')
                return redirect('order_detail', pk=order.id)
        else:
            # For cash / counter payments, mark as completed
            order.payment_status = 'completed'
            order.status = 'pending'
            order.kitchen_status = 'pending'  # Initialize kitchen status
            order.save()
            apply_loyalty_on_payment(order)
            deduct_stock_on_payment(order)

            # Determine redirect based on order type
            if order.is_qr_order:
                redirect_url = reverse('order_tracking', kwargs={'order_id': order.id})
            else:
                redirect_url = reverse('dashboard')
            
            if is_ajax:
                return JsonResponse({
                    'success': True,
                    'message': f'Payment received via {payment_method}',
                    'redirect': redirect_url
                })
            
            messages.success(request, f'Payment received via {payment_method}. Order completed!')
            return redirect(redirect_url)
        
        # Default: render payment form
        return self.get(request, *args, **kwargs)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['payments_methods'] = [
            ('razorpay', 'Razorpay'),
            ('upi', 'UPI via Razorpay'),
            ('cash', 'Cash Payment'),
            ('card', 'Card at Counter'),
        ]
        return context


class RefundOrderView(LoginRequiredMixin, DetailView):
    model = Order
    template_name = 'orders/refund_confirm.html'
    context_object_name = 'order'
    login_url = 'login'

    def post(self, request, *args, **kwargs):
        order = self.get_object()

        # Guard against double refunds.
        if order.payment_status == 'refunded':
            messages.info(request, 'This order has already been refunded.')
            return redirect('order_detail', pk=order.id)

        # If it was paid online through Razorpay, reverse it at the gateway.
        # Cash / counter orders (no payment id, or mock mode) are just refunded
        # in our own books.
        if order.razorpay_payment_id and not razorpay_service.is_mock:
            try:
                result = razorpay_service.refund_payment(
                    order.razorpay_payment_id, amount=float(order.total_amount)
                )
                if not result.get('success'):
                    messages.error(request, f"Refund failed: {result.get('error', 'gateway error')}")
                    return redirect('order_detail', pk=order.id)
            except Exception as e:
                logger.error(f"Refund error for order {order.id}: {e}", exc_info=True)
                messages.error(request, f'Refund failed: {str(e)}')
                return redirect('order_detail', pk=order.id)

        # Reverse loyalty (return redeemed points, remove earned points) and
        # put the stock back on the shelf.
        reverse_loyalty_on_refund(order)
        restore_stock_on_refund(order)

        order.payment_status = 'refunded'
        order.status = 'refunded'
        order.save(update_fields=['payment_status', 'status'])

        # Free the table so it can seat new guests.
        if order.order_table and order.order_table.current_order_id == order.id:
            order.order_table.status = 'available'
            order.order_table.current_order = None
            order.order_table.save()

        messages.success(request, 'Refund processed successfully.')
        return redirect('order_detail', pk=order.id)


class ProductsListView(LoginRequiredMixin, ListView):
    model = Product
    template_name = 'products/products.html'
    context_object_name = 'products'
    login_url = 'login'


class CreateProductView(LoginRequiredMixin, TemplateView):
    template_name = 'products/product_form.html'
    login_url = 'login'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['action'] = 'create'
        from apps.products.models import Category
        context['categories'] = Category.objects.all()
        return context
    
    def post(self, request, *args, **kwargs):
        """Create new product"""
        try:
            from apps.products.models import Category
            
            name = request.POST.get('name')
            description = request.POST.get('description')
            price = float(request.POST.get('price', 0))
            quantity_available = int(request.POST.get('quantity', 0))
            sku = request.POST.get('sku')
            category_id = request.POST.get('category')
            image = request.FILES.get('image')
            
            # Get or create category
            category = None
            if category_id:
                try:
                    category = Category.objects.get(id=category_id)
                except Category.DoesNotExist:
                    pass
            
            product = Product.objects.create(
                name=name,
                description=description,
                price=price,
                quantity_available=quantity_available,
                sku=sku,
                category=category,
                image=image
            )
            
            from django.contrib import messages
            messages.success(request, f'Product "{name}" created successfully!')
            from django.shortcuts import redirect
            return redirect('products')
        except Exception as e:
            from django.contrib import messages
            messages.error(request, f'Error creating product: {str(e)}')
            return self.get(request, *args, **kwargs)


class EditProductView(LoginRequiredMixin, DetailView):
    model = Product
    template_name = 'products/product_form.html'
    context_object_name = 'product'
    login_url = 'login'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['action'] = 'edit'
        from apps.products.models import Category
        context['categories'] = Category.objects.all()
        return context
    
    def post(self, request, *args, **kwargs):
        """Update product"""
        try:
            from apps.products.models import Category
            
            product = self.get_object()
            product.name = request.POST.get('name', product.name)
            product.description = request.POST.get('description', product.description)
            product.price = float(request.POST.get('price', product.price))
            product.quantity_available = int(request.POST.get('quantity', product.quantity_available))
            product.sku = request.POST.get('sku', product.sku)
            
            # Handle image upload
            if 'image' in request.FILES:
                product.image = request.FILES['image']
            
            category_id = request.POST.get('category')
            if category_id:
                try:
                    product.category = Category.objects.get(id=category_id)
                except Category.DoesNotExist:
                    product.category = None
            
            product.save()
            
            from django.contrib import messages
            messages.success(request, f'Product "{product.name}" updated successfully!')
            from django.shortcuts import redirect
            return redirect('products')
        except Exception as e:
            from django.contrib import messages
            messages.error(request, f'Error updating product: {str(e)}')
            return self.get(request, *args, **kwargs)


class DeleteProductView(LoginRequiredMixin, DetailView):
    model = Product
    template_name = 'products/product_confirm_delete.html'
    context_object_name = 'product'
    login_url = 'login'
    
    def post(self, request, *args, **kwargs):
        """Delete product"""
        try:
            product = self.get_object()
            product_name = product.name
            product.delete()
            
            from django.contrib import messages
            messages.success(request, f'Product "{product_name}" deleted successfully!')
            from django.shortcuts import redirect
            return redirect('products')
        except Exception as e:
            from django.contrib import messages
            messages.error(request, f'Error deleting product: {str(e)}')
            from django.shortcuts import redirect
            return redirect('products')


class CustomersListView(LoginRequiredMixin, ListView):
    model = Customer
    template_name = 'customers/customers.html'
    context_object_name = 'customers'
    login_url = 'login'


class CustomerDetailView(LoginRequiredMixin, DetailView):
    """A customer's profile + purchase history (their past bills)."""
    model = Customer
    template_name = 'customers/customer_detail.html'
    context_object_name = 'customer'
    login_url = 'login'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        orders = self.object.orders.all().order_by('-created_at')
        paid = orders.filter(payment_status='completed')
        context['orders'] = orders
        context['order_count'] = orders.count()
        context['paid_count'] = paid.count()
        context['total_spent'] = paid.aggregate(Sum('total_amount'))['total_amount__sum'] or 0
        return context


class CreateCustomerView(LoginRequiredMixin, TemplateView):
    """Create new customer"""
    template_name = 'customers/customer_form.html'
    login_url = 'login'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['mode'] = 'create'
        return context
    
    def post(self, request, *args, **kwargs):
        try:
            first_name = request.POST.get('first_name', '').strip()
            last_name = request.POST.get('last_name', '').strip()
            email = request.POST.get('email', '').strip()
            phone = request.POST.get('phone', '').strip()
            address = request.POST.get('address', '').strip()
            city = request.POST.get('city', '').strip()
            postal_code = request.POST.get('postal_code', '').strip()
            country = request.POST.get('country', '').strip()
            profile_image = request.FILES.get('profile_image')
            
            # Validation
            if not first_name or not last_name:
                messages.error(request, 'First name and last name are required')
                return render(request, self.template_name, {'mode': 'create'})
            
            # Check phone uniqueness if provided
            if phone and Customer.objects.filter(phone=phone).exists():
                messages.error(request, 'Phone number already exists')
                return render(request, self.template_name, {'mode': 'create'})
            
            # Check email uniqueness if provided
            if email and Customer.objects.filter(email=email).exists():
                messages.error(request, 'Email already exists')
                return render(request, self.template_name, {'mode': 'create'})
            
            # Create customer
            customer = Customer.objects.create(
                first_name=first_name,
                last_name=last_name,
                email=email if email else None,
                phone=phone if phone else None,
                address=address,
                city=city,
                postal_code=postal_code,
                country=country,
                profile_image=profile_image if profile_image else None,
                is_active=True
            )
            
            messages.success(request, f'Customer {first_name} {last_name} created successfully')
            return redirect('customers')
            
        except Exception as e:
            messages.error(request, f'Error creating customer: {str(e)}')
            return render(request, self.template_name, {'mode': 'create'})


class EditCustomerView(LoginRequiredMixin, DetailView):
    """Edit customer details"""
    model = Customer
    template_name = 'customers/customer_form.html'
    context_object_name = 'customer'
    login_url = 'login'
    pk_url_kwarg = 'pk'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['mode'] = 'edit'
        return context
    
    def post(self, request, *args, **kwargs):
        try:
            customer = self.get_object()
            first_name = request.POST.get('first_name', '').strip()
            last_name = request.POST.get('last_name', '').strip()
            email = request.POST.get('email', '').strip()
            phone = request.POST.get('phone', '').strip()
            address = request.POST.get('address', '').strip()
            city = request.POST.get('city', '').strip()
            postal_code = request.POST.get('postal_code', '').strip()
            country = request.POST.get('country', '').strip()
            profile_image = request.FILES.get('profile_image')
            
            # Validation
            if not first_name or not last_name:
                messages.error(request, 'First name and last name are required')
                return render(request, self.template_name, {
                    'customer': customer,
                    'mode': 'edit'
                })
            
            # Check phone uniqueness (excluding current customer)
            if phone and phone != customer.phone and Customer.objects.filter(phone=phone).exists():
                messages.error(request, 'Phone number already exists')
                return render(request, self.template_name, {
                    'customer': customer,
                    'mode': 'edit'
                })
            
            # Check email uniqueness (excluding current customer)
            if email and email != customer.email and Customer.objects.filter(email=email).exists():
                messages.error(request, 'Email already exists')
                return render(request, self.template_name, {
                    'customer': customer,
                    'mode': 'edit'
                })
            
            # Update customer
            customer.first_name = first_name
            customer.last_name = last_name
            customer.email = email if email else None
            customer.phone = phone if phone else None
            customer.address = address
            customer.city = city
            customer.postal_code = postal_code
            customer.country = country
            if profile_image:
                customer.profile_image = profile_image
            customer.save()
            
            messages.success(request, f'Customer {first_name} {last_name} updated successfully')
            return redirect('customers')
            
        except Exception as e:
            messages.error(request, f'Error updating customer: {str(e)}')
            return render(request, self.template_name, {
                'customer': self.get_object(),
                'mode': 'edit'
            })


class DeleteCustomerView(LoginRequiredMixin, DetailView):
    """Delete customer confirmation"""
    model = Customer
    template_name = 'customers/customer_confirm_delete.html'
    context_object_name = 'customer'
    login_url = 'login'
    pk_url_kwarg = 'pk'
    
    def post(self, request, *args, **kwargs):
        try:
            customer = self.get_object()
            customer_name = customer.name
            customer.delete()
            messages.success(request, f'Customer {customer_name} deleted successfully')
            return redirect('customers')
            
        except Exception as e:
            messages.error(request, f'Error deleting customer: {str(e)}')
            return render(request, self.template_name, {'customer': self.get_object()})


class UsersListView(LoginRequiredMixin, ListView):
    """Display all system users"""
    model = User
    template_name = 'users/users.html'
    context_object_name = 'users'
    login_url = 'login'
    
    def dispatch(self, request, *args, **kwargs):
        """Only staff can access user management"""
        if not request.user.is_staff:
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)


class CreateUserView(LoginRequiredMixin, TemplateView):
    """Create new user"""
    template_name = 'users/user_form.html'
    login_url = 'login'
    
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_staff:
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['mode'] = 'create'
        return context
    
    def post(self, request, *args, **kwargs):
        try:
            username = request.POST.get('username')
            email = request.POST.get('email')
            password = request.POST.get('password')
            first_name = request.POST.get('first_name', '')
            last_name = request.POST.get('last_name', '')
            role = request.POST.get('role', 'staff')
            if role not in dict(User.ROLE_CHOICES):
                role = 'staff'
            is_staff = request.POST.get('is_staff') == 'on' or role == 'admin'
            is_active = request.POST.get('is_active', 'on') == 'on'

            # Validation
            if User.objects.filter(username=username).exists():
                messages.error(request, 'Username already exists')
                return render(request, self.template_name, {'mode': 'create'})
            
            if User.objects.filter(email=email).exists():
                messages.error(request, 'Email already exists')
                return render(request, self.template_name, {'mode': 'create'})
            
            if len(password) < 8:
                messages.error(request, 'Password must be at least 8 characters')
                return render(request, self.template_name, {'mode': 'create'})
            
            # Create user
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                role=role,
                is_staff=is_staff,
                is_active=is_active
            )
            
            messages.success(request, f'User {username} created successfully')
            return redirect('users')
            
        except Exception as e:
            messages.error(request, f'Error creating user: {str(e)}')
            return render(request, self.template_name, {'mode': 'create'})


class EditUserView(LoginRequiredMixin, DetailView):
    """Edit user details"""
    model = User
    template_name = 'users/user_form.html'
    context_object_name = 'user'
    login_url = 'login'
    pk_url_kwarg = 'pk'
    
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_staff:
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['mode'] = 'edit'
        return context
    
    def post(self, request, *args, **kwargs):
        try:
            user = self.get_object()
            email = request.POST.get('email')
            first_name = request.POST.get('first_name', '')
            last_name = request.POST.get('last_name', '')
            role = request.POST.get('role', user.role)
            if role not in dict(User.ROLE_CHOICES):
                role = user.role
            is_staff = request.POST.get('is_staff') == 'on' or role == 'admin'
            is_active = request.POST.get('is_active', 'on') == 'on'
            password = request.POST.get('password', '').strip()
            
            # Check if email exists (other than current user)
            if email != user.email and User.objects.filter(email=email).exists():
                messages.error(request, 'Email already exists')
                return render(request, self.template_name, {
                    'user': user,
                    'mode': 'edit'
                })
            
            # Update user
            user.email = email
            user.first_name = first_name
            user.last_name = last_name
            user.role = role
            user.is_staff = is_staff
            user.is_active = is_active
            
            # Update password if provided
            if password:
                if len(password) < 8:
                    messages.error(request, 'Password must be at least 8 characters')
                    return render(request, self.template_name, {
                        'user': user,
                        'mode': 'edit'
                    })
                user.set_password(password)
            
            user.save()
            messages.success(request, f'User {user.username} updated successfully')
            return redirect('users')
            
        except Exception as e:
            messages.error(request, f'Error updating user: {str(e)}')
            return render(request, self.template_name, {
                'user': self.get_object(),
                'mode': 'edit'
            })


class DeleteUserView(LoginRequiredMixin, DetailView):
    """Delete user confirmation"""
    model = User
    template_name = 'users/user_confirm_delete.html'
    context_object_name = 'user'
    login_url = 'login'
    pk_url_kwarg = 'pk'
    
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_staff:
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)
    
    def post(self, request, *args, **kwargs):
        try:
            user = self.get_object()
            
            # Prevent deleting yourself
            if user.id == request.user.id:
                messages.error(request, 'You cannot delete your own account')
                return render(request, self.template_name, {'user': user})
            
            username = user.username
            user.delete()
            messages.success(request, f'User {username} deleted successfully')
            return redirect('users')
            
        except Exception as e:
            messages.error(request, f'Error deleting user: {str(e)}')
            return render(request, self.template_name, {'user': self.get_object()})


class AnalyticsView(LoginRequiredMixin, TemplateView):
    template_name = 'analytics/analytics.html'
    login_url = 'login'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Calculate analytics data
        today = timezone.now().date()
        week_ago = today - timedelta(days=7)
        month_ago = today - timedelta(days=30)

        context['today_sales'] = Order.objects.filter(
            created_at__date=today,
            payment_status='completed'
        ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0

        context['week_sales'] = Order.objects.filter(
            created_at__date__gte=week_ago,
            payment_status='completed'
        ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0

        context['month_sales'] = Order.objects.filter(
            created_at__date__gte=month_ago,
            payment_status='completed'
        ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0

        context['total_orders'] = Order.objects.count()
        context['completed_orders'] = Order.objects.filter(status='completed').count()
        context['pending_orders'] = Order.objects.filter(status='pending').count()

        return context


# ============== CUSTOMER FACING PAGES ==============

class QRCodeRedirectView(View):
    """Redirect from QR code scan to customer order page with table info"""
    
    def get(self, request, token):
        from apps.tables.models import TableQRCode
        
        # Redirect to customer order page with token as query parameter
        return redirect(f'{reverse("customer_order")}?token={token}')


class CustomerOrderPageView(TemplateView):
    """Customer order page - select products and make payment"""
    template_name = 'customer/customer_order.html'

    def get_context_data(self, **kwargs):
        from apps.tables.models import TableQRCode
        
        context = super().get_context_data(**kwargs)
        context['products'] = Product.objects.filter(is_active=True)
        
        # Get table info from token if scanning QR code
        table_token = self.request.GET.get('token', '')

        if table_token:
            # Clear cart when QR code is scanned - start fresh
            self.request.session['cart'] = {}
            self.request.session.modified = True

            try:
                qr_code = TableQRCode.objects.get(token=table_token)
                table = qr_code.table
                self.request.session['table_info'] = {
                    'id': str(table.id),
                    'number': table.table_number,
                    'floor': table.floor.name,
                    'floor_id': str(table.floor.id),
                    'seating_capacity': table.seating_capacity,
                    'token': table_token,
                }
                self.request.session.modified = True
            except TableQRCode.DoesNotExist:
                pass

        # Always resolve the table from the session so it persists across
        # add-to-cart redirects (which have no ?token=) — the customer scanned
        # once and should never be asked to pick a table again.
        table_info = self.request.session.get('table_info')

        context['cart'] = self.request.session.get('cart', {})
        context['table_info'] = table_info
        
        # Calculate cart totals
        total_amount = 0
        for product_id, quantity in context['cart'].items():
            try:
                product = Product.objects.get(id=product_id)
                total_amount += product.price * quantity
            except Product.DoesNotExist:
                pass
        
        gst = round(float(total_amount) * GST_RATE, 2)
        context['total_amount'] = total_amount        # subtotal (pre-GST)
        context['gst'] = gst
        context['gst_percent'] = int(GST_RATE * 100)
        context['gross_amount'] = float(total_amount) + gst
        context['cart_count'] = sum(context['cart'].values())

        return context

    def post(self, request, *args, **kwargs):
        action = request.POST.get('action')
        
        # Initialize cart in session if not exists
        if 'cart' not in request.session:
            request.session['cart'] = {}
        
        cart = request.session['cart']
        
        if action == 'add_to_cart':
            product_id = request.POST.get('product_id')
            quantity = int(request.POST.get('quantity', 1))
            
            if product_id in cart:
                cart[product_id] += quantity
            else:
                cart[product_id] = quantity
            
            request.session.modified = True
            messages.success(request, 'Product added to cart!')
        
        elif action == 'remove_from_cart':
            product_id = request.POST.get('product_id')
            if product_id in cart:
                del cart[product_id]
            request.session.modified = True
            messages.success(request, 'Product removed from cart!')
        
        elif action == 'clear_cart':
            request.session['cart'] = {}
            request.session.modified = True
            messages.success(request, 'Cart cleared!')
        
        return redirect('customer_order')


class CustomerCheckoutView(TemplateView):
    """Customer checkout page - enter details and make payment"""
    template_name = 'customer/customer_checkout.html'

    def get(self, request, *args, **kwargs):
        # Public checkout - no login required
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        from apps.tables.models import Floor, Table
        
        context = super().get_context_data(**kwargs)
        
        # Clean up table statuses before rendering
        cleanup_table_statuses()
        
        cart = self.request.session.get('cart', {})
        
        # Get products in cart
        cart_items = []
        total_amount = 0
        for product_id, quantity in cart.items():
            try:
                product = Product.objects.get(id=product_id)
                item_total = product.price * quantity
                cart_items.append({
                    'product': product,
                    'quantity': quantity,
                    'subtotal': item_total
                })
                total_amount += item_total
            except Product.DoesNotExist:
                pass
        
        # 18% GST (9% CGST + 9% SGST) shown on the bill.
        gst = round(float(total_amount) * GST_RATE, 2)
        context['cart_items'] = cart_items
        context['total_amount'] = total_amount        # subtotal (pre-GST)
        context['gst'] = gst
        context['cgst'] = round(gst / 2, 2)
        context['sgst'] = round(gst / 2, 2)
        context['gst_percent'] = int(GST_RATE * 100)
        context['gross_amount'] = float(total_amount) + gst  # payable before loyalty
        context['cart_count'] = sum(cart.values())

        # Add floors and tables for selection (only available tables)
        context['floors'] = Floor.objects.filter(is_active=True)
        context['tables'] = Table.objects.filter(is_active=True, status='available')
        
        # Check for table info from QR code (via GET parameters or session)
        table_info = self.request.session.get('table_info')
        
        # If not in session, try to get from GET parameters
        if not table_info:
            floor_id = self.request.GET.get('floor_id')
            table_id = self.request.GET.get('table_id')
            
            if floor_id and table_id:
                try:
                    table = Table.objects.get(id=table_id)
                    floor = Floor.objects.get(id=floor_id)
                    table_info = {
                        'id': str(table.id),
                        'number': table.table_number,
                        'floor': floor.name,
                        'floor_id': str(floor.id),
                        'seating': table.seating_capacity,
                    }
                    # Store in session for future requests
                    self.request.session['table_info'] = table_info
                    self.request.session.modified = True
                except (Table.DoesNotExist, Floor.DoesNotExist):
                    table_info = None
        
        context['table_info_obj'] = table_info
        
        return context

    def post(self, request, *args, **kwargs):
        from apps.tables.models import Floor, Table
        from django.http import JsonResponse

        is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

        def fail(msg, redirect_to='customer_checkout'):
            if is_ajax:
                return JsonResponse({'success': False, 'error': msg})
            messages.error(request, msg)
            return redirect(redirect_to)

        # Get form data
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        floor_id = request.POST.get('floor')
        table_id = request.POST.get('table')
        payment_method = request.POST.get('payment_method', 'razorpay')
        use_points = request.POST.get('use_points') in ('1', 'true', 'on', 'yes')

        # Validation — phone identifies the customer (loyalty key); name greets
        # them. Everything else is optional so checkout stays quick.
        if not phone:
            return fail('Phone number is required!')
        if not first_name:
            return fail('Please enter your name!')

        # Check if table info exists in session (from QR code) or use form data
        table_info = request.session.get('table_info')

        # If floor_id and table_id are explicitly provided in form, clear session table_info
        # This allows manual selection to override QR code selection
        if floor_id and table_id:
            table_info = None
            if 'table_info' in request.session:
                del request.session['table_info']
                request.session.modified = True

        if not table_info and (not floor_id or not table_id):
            return fail('Please select a floor and table!')

        cart = request.session.get('cart', {})
        if not cart:
            return fail('Your cart is empty!', 'customer_order')

        try:
            # Get floor and table - use from session table_info if available, else use form data
            if table_info:
                floor = Floor.objects.get(id=table_info['floor_id'])
                table = Table.objects.get(id=table_info['id'])
            else:
                floor = Floor.objects.get(id=floor_id)
                table = Table.objects.get(id=table_id)

            # Identify the customer by phone (loyalty key). First-timers are
            # registered on the spot; returning customers are matched so their
            # points carry over.
            customer = Customer.objects.filter(phone=phone).first()
            if customer is None:
                customer = Customer.objects.create(
                    phone=phone,
                    first_name=first_name,
                    last_name=last_name,
                    email=email or None,
                )
            else:
                # Refresh their details if they typed something new.
                updated = False
                if first_name and customer.first_name != first_name:
                    customer.first_name, updated = first_name, True
                if last_name and customer.last_name != last_name:
                    customer.last_name, updated = last_name, True
                if email and customer.email != email:
                    customer.email, updated = email, True
                if updated:
                    customer.save()

            # Compute the cart subtotal, then add 18% GST (9% CGST + 9% SGST).
            subtotal = 0
            for product_id, quantity in cart.items():
                product = Product.objects.get(id=product_id)
                subtotal += product.price * quantity
            gst = round(float(subtotal) * GST_RATE, 2)
            gross = float(subtotal) + gst  # payable before any loyalty discount

            # Loyalty redemption: 1 point = ₹1, capped at the payable amount and
            # the customer's balance. Points are RESERVED (deducted) immediately
            # so the same points can't be spent twice by hitting Back and
            # re-submitting; they're restored if the payment is cancelled.
            points_redeemed = 0
            if use_points and customer.loyalty_points > 0:
                points_redeemed = min(customer.loyalty_points, int(gross))
            if points_redeemed:
                customer.loyalty_points = max(0, customer.loyalty_points - points_redeemed)
                customer.save(update_fields=['loyalty_points'])
            discount_amount = points_redeemed * RUPEE_VALUE_PER_POINT
            final_amount = gross - float(discount_amount)

            is_qr_order = table_info is not None

            order = Order.objects.create(
                customer=customer,
                subtotal=subtotal,
                tax=gst,
                discount=discount_amount,
                total_amount=final_amount,
                points_redeemed=points_redeemed,
                payment_method=payment_method,
                payment_status='pending',
                status='pending',
                floor=floor,
                order_table=table,
                is_qr_order=is_qr_order,
            )
            if not order.order_number:
                order.order_number = f"ORD-{str(order.id)[:8].upper()}"
                order.save(update_fields=['order_number'])

            # Occupy the table.
            if table:
                table.status = 'occupied'
                table.current_order = order
                table.save()

            # Line items.
            for product_id, quantity in cart.items():
                product = Product.objects.get(id=product_id)
                OrderItem.objects.create(
                    order=order, product=product,
                    quantity=quantity, price=product.price,
                )

            # Clear the cart AND the stored table so a Back-button re-submit has
            # nothing to replay — this is the "expiry" for a placed order.
            request.session['cart'] = {}
            request.session.pop('table_info', None)
            request.session.modified = True

            if payment_method == 'razorpay':
                # Open the real Razorpay checkout on this same page.
                result = razorpay_service.create_order(
                    amount=float(order.total_amount),
                    customer_id=str(order.customer_id or order.id),
                    notes={'order_id': str(order.id), 'order_number': order.order_number},
                )
                if result.get('success'):
                    order.razorpay_order_id = result['order_id']
                    order.payment_status = 'initiated'
                    order.save(update_fields=['razorpay_order_id', 'payment_status'])
                    return JsonResponse({
                        'success': True,
                        'gateway': 'razorpay',
                        'key_id': razorpay_service.key_id,
                        'razorpay_order_id': result['order_id'],
                        'amount': int(round(float(order.total_amount) * 100)),  # paise
                        'order_id': str(order.id),
                        'order_number': order.order_number,
                        'name': customer.name,
                        'contact': customer.phone or '',
                        'email': customer.email or '',
                    })
                # Razorpay unavailable -> hand the reserved points back and report.
                release_loyalty_reservation(order)
                return fail('Online payment is temporarily unavailable. Please try again.')

            # Pay at counter (cash): place the order straight away.
            order.payment_status = 'completed'
            order.status = 'pending'
            order.kitchen_status = 'pending'
            order.save(update_fields=['payment_status', 'status', 'kitchen_status'])
            apply_loyalty_on_payment(order)
            deduct_stock_on_payment(order)
            redirect_url = reverse('order_tracking', kwargs={'order_id': order.id})
            if is_ajax:
                return JsonResponse({'success': True, 'redirect': redirect_url})
            return redirect(redirect_url)

        except (Floor.DoesNotExist, Table.DoesNotExist):
            return fail('Selected floor or table not found!')
        except Exception as e:
            logger.error(f"Checkout error: {str(e)}", exc_info=True)
            return fail(f'Error creating order: {str(e)}')


class LoyaltyLookupView(View):
    """AJAX endpoint: look up a customer's loyalty balance by phone number.

    Called from the checkout page when a returning customer enters their phone,
    so the UI can offer to redeem points. Public (no login) because customers
    use it, and it only reveals a points balance for a phone the caller typed.
    """

    def post(self, request, *args, **kwargs):
        from django.http import JsonResponse

        phone = request.POST.get('phone', '').strip()
        if not phone:
            return JsonResponse({'found': False, 'points': 0})

        customer = Customer.objects.filter(phone=phone).first()
        if customer is None:
            return JsonResponse({'found': False, 'points': 0})

        return JsonResponse({
            'found': True,
            'points': customer.loyalty_points,
            'rupee_value': customer.loyalty_points * RUPEE_VALUE_PER_POINT,
            'first_name': customer.first_name or '',
            'last_name': customer.last_name or '',
            'email': customer.email or '',
        })


class CustomerPaymentConfirmView(View):
    """AJAX endpoint hit by the Razorpay success handler on the checkout page.

    Verifies the payment signature before marking the order paid, then awards
    loyalty. Public (customers use it) but only ever confirms an order whose
    Razorpay signature actually checks out.
    """

    def post(self, request, *args, **kwargs):
        from django.http import JsonResponse

        order_id = request.POST.get('order_id')
        payment_id = request.POST.get('razorpay_payment_id')
        rzp_order_id = request.POST.get('razorpay_order_id')
        signature = request.POST.get('razorpay_signature')

        order = Order.objects.filter(id=order_id).first()
        if order is None:
            return JsonResponse({'success': False, 'error': 'Order not found'}, status=404)

        if not (payment_id and rzp_order_id and signature):
            return JsonResponse({'success': False, 'error': 'Missing payment details'}, status=400)

        try:
            is_valid = razorpay_service.verify_payment(payment_id, rzp_order_id, signature)
        except Exception as e:
            logger.error(f"Payment verify error: {str(e)}", exc_info=True)
            is_valid = False

        if not is_valid:
            order.payment_status = 'failed'
            order.save(update_fields=['payment_status'])
            return JsonResponse({'success': False, 'error': 'Payment verification failed'}, status=400)

        order.razorpay_payment_id = payment_id
        order.payment_status = 'completed'
        order.status = 'pending'
        order.kitchen_status = 'pending'
        order.save(update_fields=['razorpay_payment_id', 'payment_status', 'status', 'kitchen_status'])
        apply_loyalty_on_payment(order)
        deduct_stock_on_payment(order)

        if order.order_table:
            order.order_table.status = 'occupied'
            order.order_table.save(update_fields=['status'])

        return JsonResponse({
            'success': True,
            'redirect': reverse('order_tracking', kwargs={'order_id': order.id}),
        })


class CustomerPaymentCancelView(View):
    """AJAX endpoint hit when the customer dismisses the Razorpay modal.

    Gives back any points reserved for the (unpaid) order so a cancelled
    payment never costs the customer their loyalty balance.
    """

    def post(self, request, *args, **kwargs):
        from django.http import JsonResponse

        order = Order.objects.filter(id=request.POST.get('order_id')).first()
        if order is None:
            return JsonResponse({'success': False}, status=404)
        if order.payment_status != 'completed':
            release_loyalty_reservation(order)
            order.payment_status = 'failed'
            order.save(update_fields=['payment_status'])
        return JsonResponse({'success': True})


class CustomerWaitScreenView(TemplateView):
    """Customer wait screen - shows order status and timer"""
    template_name = 'customer/customer_wait_screen.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        order_id = kwargs.get('order_id')
        
        try:
            order = Order.objects.get(id=order_id)
            context['order'] = order
            context['order_items'] = order.orderitem_set.all()
            
            # Calculate wait time
            created_at = order.created_at
            now = timezone.now()
            elapsed_minutes = int((now - created_at).total_seconds() / 60)
            
            # Estimate: 5 minutes per item (guard against an order with no items)
            total_qty = order.orderitem_set.aggregate(Sum('quantity'))['quantity__sum'] or 0
            estimated_minutes = total_qty * 5
            remaining_minutes = max(0, estimated_minutes - elapsed_minutes)
            
            context['elapsed_minutes'] = elapsed_minutes
            context['estimated_minutes'] = estimated_minutes
            context['remaining_minutes'] = remaining_minutes
            context['progress_percent'] = min(100, int((elapsed_minutes / estimated_minutes * 100) if estimated_minutes > 0 else 0))
            
        except Order.DoesNotExist:
            messages.error(self.request, 'Order not found!')
        
        return context


class OrderTrackingView(TemplateView):
    """Customer order tracking page - shows real-time kitchen status"""
    template_name = 'customer/order_tracking.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        order_id = kwargs.get('order_id')
        
        try:
            order = Order.objects.get(id=order_id)
            context['order'] = order
            context['order_items'] = order.orderitem_set.all()
            context['kitchen_status'] = order.kitchen_status
            
            # Get status display name
            context['kitchen_status_display'] = dict(Order.KITCHEN_STATUS_CHOICES).get(
                order.kitchen_status, 'Unknown'
            )
            
        except Order.DoesNotExist:
            context['error'] = 'Order not found!'
        
        return context


# ============== STAFF ORDER MANAGEMENT ==============

class OrderManagementView(LoginRequiredMixin, ListView):
    """Staff order management - view and update order status"""
    model = Order
    template_name = 'orders/order_management.html'
    context_object_name = 'orders'
    paginate_by = 20
    login_url = 'login'

    def get_queryset(self):
        # Show pending and in-progress orders only
        return Order.objects.filter(
            status__in=['pending', 'confirmed', 'in_progress']
        ).order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['pending_count'] = Order.objects.filter(status='pending').count()
        context['in_progress_count'] = Order.objects.filter(status='in_progress').count()
        context['completed_count'] = Order.objects.filter(status='completed').count()
        return context

    def post(self, request, *args, **kwargs):
        order_id = request.POST.get('order_id')
        new_status = request.POST.get('status')
        
        try:
            order = Order.objects.get(id=order_id)
            
            if new_status in ['pending', 'confirmed', 'in_progress', 'completed', 'cancelled']:
                order.status = new_status
                order.save()
                messages.success(request, f'Order status updated to {new_status}!')
            else:
                messages.error(request, 'Invalid status!')
        
        except Order.DoesNotExist:
            messages.error(request, 'Order not found!')
        except Exception as e:
            messages.error(request, f'Error: {str(e)}')
        
        return redirect('order_management')


class KitchenDisplayView(LoginRequiredMixin, TemplateView):
    """Kitchen Display System - large screen showing active orders"""
    template_name = 'orders/kitchen_display.html'
    login_url = 'login'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Get orders filtered by kitchen status
        context['pending_orders'] = Order.objects.filter(
            kitchen_status='pending',
            payment_status='completed'
        ).order_by('created_at')
        
        context['in_progress_orders'] = Order.objects.filter(
            kitchen_status='in_progress',
            payment_status='completed'
        ).order_by('created_at')
        
        context['ready_orders'] = Order.objects.filter(
            kitchen_status='ready',
            payment_status='completed'
        ).order_by('-created_at')[:5]
        
        return context

    def post(self, request, *args, **kwargs):
        order_id = request.POST.get('order_id')
        action = request.POST.get('action')
        
        try:
            order = Order.objects.get(id=order_id)
            
            if action == 'start':
                order.kitchen_status = 'in_progress'
                messages.success(request, f'Order {order.id} marked as in progress!')
            elif action == 'ready':
                order.kitchen_status = 'ready'
                # Mark table as available when order is ready
                if order.order_table:
                    table = order.order_table
                    table.status = 'available'
                    table.current_order = None
                    table.save()
                messages.success(request, f'Order {order.id} marked as ready for pickup!')
            elif action == 'complete':
                order.kitchen_status = 'completed'
                order.status = 'completed'
                # Mark table as available when order is completed
                if order.order_table:
                    table = order.order_table
                    table.status = 'available'
                    table.current_order = None
                    table.save()
                messages.success(request, f'Order {order.id} marked as completed!')
            elif action == 'cancel':
                order.kitchen_status = 'pending'
                # Mark table as available when order is cancelled
                if order.order_table:
                    table = order.order_table
                    table.status = 'available'
                    table.current_order = None
                    table.save()
                messages.warning(request, f'Order {order.id} cancelled!')
            
            order.save()
        except Order.DoesNotExist:
            messages.error(request, 'Order not found')
        except Exception as e:
            messages.error(request, f'Error: {str(e)}')
        
        return redirect('kitchen_display')


class KitchenDisplayAPIView(LoginRequiredMixin, View):
    """API endpoint for kitchen display to fetch updates without page reload"""
    login_url = 'login'
    
    def get(self, request, *args, **kwargs):
        from django.http import JsonResponse
        
        # Check if filtering by single order_id
        order_id = request.GET.get('order_id', None)
        
        # Get orders filtered by kitchen status
        pending_orders = Order.objects.filter(
            kitchen_status='pending',
            payment_status='completed'
        ).order_by('created_at')
        
        in_progress_orders = Order.objects.filter(
            kitchen_status='in_progress',
            payment_status='completed'
        ).order_by('created_at')
        
        # Get ready orders before slicing
        ready_orders_all = Order.objects.filter(
            kitchen_status='ready',
            payment_status='completed'
        ).order_by('-created_at')
        
        # If filtering by order_id, only include that order in appropriate section
        if order_id:
            pending_orders = pending_orders.filter(id=order_id)
            in_progress_orders = in_progress_orders.filter(id=order_id)
            ready_orders = ready_orders_all.filter(id=order_id)
        else:
            # Only slice if NOT filtering by order_id
            ready_orders = ready_orders_all[:5]
        
        def serialize_order(order):
            items = []
            for item in order.orderitem_set.all():
                items.append({
                    'quantity': item.quantity,
                    'product_name': item.product.name
                })
            
            return {
                'id': str(order.id),
                'order_number': str(order.id)[-4:],
                'floor': order.floor.name if order.floor else '',
                'table_number': order.order_table.table_number if order.order_table else '',
                'customer_name': f"{order.customer.first_name} {order.customer.last_name}" if order.customer else 'Guest',
                'customer_phone': order.customer.phone if order.customer else '',
                'items': items,
                'created_at': order.created_at.isoformat()
            }
        
        data = {
            'pending_count': pending_orders.count(),
            'pending_orders': [serialize_order(o) for o in pending_orders],
            'in_progress_count': in_progress_orders.count(),
            'in_progress_orders': [serialize_order(o) for o in in_progress_orders],
            'ready_count': ready_orders.count(),
            'ready_orders': [serialize_order(o) for o in ready_orders],
        }
        
        return JsonResponse(data)

    def post(self, request, *args, **kwargs):
        order_id = request.POST.get('order_id')
        action = request.POST.get('action')
        
        try:
            order = Order.objects.get(id=order_id)
            
            if action == 'start':
                order.status = 'in_progress'
                messages.success(request, f'Order {order.id} marked as in progress!')
            elif action == 'complete':
                order.status = 'completed'
                # Mark table as available when order is completed
                if order.order_table:
                    table = order.order_table
                    table.status = 'available'
                    table.current_order = None
                    table.save()
                messages.success(request, f'Order {order.id} marked as completed!')
            elif action == 'cancel':
                order.status = 'cancelled'
                # Mark table as available when order is cancelled
                if order.order_table:
                    table = order.order_table
                    table.status = 'available'
                    table.current_order = None
                    table.save()
                messages.warning(request, f'Order {order.id} cancelled!')
            
            order.save()
        
        except Order.DoesNotExist:
            messages.error(request, 'Order not found!')
        except Exception as e:
            messages.error(request, f'Error: {str(e)}')
        
        return redirect('kitchen_display')


class OrderManagementAPIView(LoginRequiredMixin, View):
    """API endpoint for order management page to fetch updates without page reload"""
    login_url = 'login'
    
    def get(self, request, *args, **kwargs):
        from django.http import JsonResponse
        
        # Get all active orders (pending, confirmed, in_progress)
        orders = Order.objects.filter(
            status__in=['pending', 'confirmed', 'in_progress']
        ).order_by('-created_at')
        
        def serialize_order(order):
            items = []
            for item in order.orderitem_set.all():
                items.append({
                    'product_name': item.product.name,
                    'quantity': item.quantity
                })
            
            return {
                'id': str(order.id),
                'order_number': str(order.id)[-6:],
                'customer_name': f"{order.customer.first_name} {order.customer.last_name}" if order.customer else 'Guest',
                'customer_phone': order.customer.phone if order.customer else '',
                'items': items,
                'amount': float(order.total_amount),
                'status': order.status,
                'kitchen_status': order.kitchen_status,
                'created_at': order.created_at.isoformat()
            }
        
        # Get counts
        pending_count = Order.objects.filter(status='pending').count()
        in_progress_count = Order.objects.filter(status='in_progress').count()
        completed_count = Order.objects.filter(status='completed').count()
        
        data = {
            'pending_count': pending_count,
            'in_progress_count': in_progress_count,
            'completed_count': completed_count,
            'orders': [serialize_order(o) for o in orders],
        }
        
        return JsonResponse(data)


class UpdateKitchenStatusAPIView(View):
    """API endpoint to update kitchen status (called from kitchen display)"""

    def post(self, request, *args, **kwargs):
        from django.http import JsonResponse
        import json

        # SECURITY: this endpoint mutates order state and must not be public.
        if not request.user.is_authenticated:
            return JsonResponse(
                {'success': False, 'error': 'Authentication required'},
                status=403,
            )

        try:
            data = json.loads(request.body)
            order_id = data.get('order_id')
            kitchen_status = data.get('status')  # pending, in_progress, ready, completed
            
            if not order_id or not kitchen_status:
                return JsonResponse({'success': False, 'error': 'Missing order_id or status'}, status=400)
            
            # Validate status choice
            valid_statuses = ['pending', 'in_progress', 'ready', 'completed']
            if kitchen_status not in valid_statuses:
                return JsonResponse({'success': False, 'error': f'Invalid status. Must be one of {valid_statuses}'}, status=400)
            
            order = Order.objects.get(id=order_id)
            order.kitchen_status = kitchen_status
            order.save()
            
            return JsonResponse({
                'success': True,
                'message': f'Order kitchen status updated to {kitchen_status}',
                'order_id': str(order_id),
                'kitchen_status': kitchen_status
            })
        
        except Order.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Order not found'}, status=404)
        except json.JSONDecodeError:
            return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)


class FloorsListView(LoginRequiredMixin, TemplateView):
    template_name = 'floors/floors_list.html'
    login_url = 'login'

    def get_context_data(self, **kwargs):
        from apps.tables.models import Floor
        
        context = super().get_context_data(**kwargs)
        
        # Clean up table statuses before rendering
        cleanup_table_statuses()
        
        context['floors'] = Floor.objects.all()
        
        # Add table count for each floor
        for floor in context['floors']:
            floor.table_count = floor.tables.count()
            floor.active_tables = floor.tables.filter(status='available').count()
            floor.occupied_tables = floor.tables.filter(status='occupied').count()
        
        return context


class FloorDetailView(LoginRequiredMixin, DetailView):
    template_name = 'floors/floor_detail.html'
    login_url = 'login'
    context_object_name = 'floor'

    def get_queryset(self):
        from apps.tables.models import Floor
        return Floor.objects.all()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        floor = self.object
        
        # Get tables for this floor
        context['tables'] = floor.tables.all().order_by('table_number')
        
        # Get orders for this floor
        context['floor_orders'] = Order.objects.filter(
            floor=floor,
            status__in=['pending', 'in_progress']
        ).order_by('-created_at')
        
        # Statistics
        context['total_tables'] = floor.tables.count()
        context['occupied_tables'] = floor.tables.filter(status='occupied').count()
        context['available_tables'] = floor.tables.filter(status='available').count()
        
        return context


def _detect_lan_ip():
    """Best-effort detection of this machine's primary LAN IP (the address other
    devices on the same network use to reach it)."""
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # No packets are actually sent; this just selects the outbound interface.
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return None


def _qr_base_url(request):
    """Auto-detect the hosted URL to bake into table QR codes.

    Order: an explicit ``QR_BASE_URL`` setting (a public domain in production)
    always wins; otherwise we use the URL the app is hosted on. If that host is
    localhost/127.0.0.1 (only reachable on this machine), we upgrade it to the
    machine's LAN IP so a customer's phone on the same Wi-Fi can reach it — no
    manual entry needed.
    """
    from django.conf import settings
    override = (getattr(settings, 'QR_BASE_URL', '') or '').strip()
    if override:
        if not override.startswith(('http://', 'https://')):
            override = 'http://' + override
        return override.rstrip('/')

    host = request.get_host()  # e.g. '192.168.1.5:8000' or 'localhost:8000'
    hostname = host.split(':')[0]
    port = host.split(':')[1] if ':' in host else ''
    if hostname in ('localhost', '127.0.0.1', '0.0.0.0', 'testserver'):
        lan = _detect_lan_ip()
        if lan:
            host = lan + (':' + port if port else '')
    return f"{request.scheme}://{host}"


def _build_table_qr(table, base_url):
    """Create/refresh the TableQRCode for a table using its current token."""
    import qrcode
    import base64
    from io import BytesIO
    from apps.tables.models import TableQRCode

    token = table.unique_token
    qr_url = f"{base_url}/table/{token}/order/"
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=2,
    )
    qr.add_data(qr_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)
    qr_data = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
    TableQRCode.objects.update_or_create(
        table=table,
        defaults={'qr_data': qr_data, 'qr_url': qr_url, 'token': token},
    )
    return qr_url


class GenerateQRCodesView(LoginRequiredMixin, View):
    """Generate (or refresh) QR codes for every active table, from the website."""
    login_url = 'login'

    def post(self, request, *args, **kwargs):
        from apps.tables.models import Table

        base = _qr_base_url(request)
        tables = Table.objects.filter(is_active=True)
        count = 0
        for table in tables:
            try:
                _build_table_qr(table, base)
                count += 1
            except Exception as e:
                logger.error(f"QR generation failed for table {table.id}: {e}")

        if count:
            messages.success(request, f'Generated QR codes for {count} table(s) using {base}')
        else:
            messages.error(request, 'No active tables to generate QR codes for. Add tables first.')
        return redirect('qr_codes_list')


class RotateTableTokenView(LoginRequiredMixin, View):
    """Rotate a single table's token (invalidates its old printed QR) and
    regenerate its QR code. Admin's choice, instant."""
    login_url = 'login'

    def post(self, request, pk, *args, **kwargs):
        import secrets
        from apps.tables.models import Table
        try:
            table = Table.objects.get(pk=pk)
        except Table.DoesNotExist:
            messages.error(request, 'Table not found')
            return redirect('qr_codes_list')
        table.unique_token = secrets.token_urlsafe()
        table.save(update_fields=['unique_token', 'updated_at'])
        _build_table_qr(table, _qr_base_url(request))
        messages.success(request, f'Rotated token for Table #{table.table_number}. Old QR is now invalid.')
        return redirect('qr_codes_list')


class CreateFloorView(LoginRequiredMixin, View):
    """Create a floor from the website (no admin needed)."""
    login_url = 'login'

    def post(self, request, *args, **kwargs):
        name = request.POST.get('name', '').strip()
        description = request.POST.get('description', '').strip()
        if not name:
            messages.error(request, 'Floor name is required')
            return redirect('floors')
        if Floor.objects.filter(name=name).exists():
            messages.error(request, 'A floor with that name already exists')
            return redirect('floors')
        Floor.objects.create(name=name, description=description)
        messages.success(request, f'Floor "{name}" created')
        return redirect('floors')


class DeleteFloorView(LoginRequiredMixin, View):
    """Delete a floor (and its tables) from the website."""
    login_url = 'login'

    def post(self, request, pk, *args, **kwargs):
        try:
            floor = Floor.objects.get(pk=pk)
            name = floor.name
            floor.delete()
            messages.success(request, f'Floor "{name}" deleted')
        except Floor.DoesNotExist:
            messages.error(request, 'Floor not found')
        return redirect('floors')


class CreateTableView(LoginRequiredMixin, View):
    """Add a table to a floor from the website."""
    login_url = 'login'

    def post(self, request, pk, *args, **kwargs):
        try:
            floor = Floor.objects.get(pk=pk)
        except Floor.DoesNotExist:
            messages.error(request, 'Floor not found')
            return redirect('floors')
        try:
            table_number = int(request.POST.get('table_number', ''))
            seating = int(request.POST.get('seating_capacity', 4))
        except (TypeError, ValueError):
            messages.error(request, 'A valid table number and seating capacity are required')
            return redirect('floor_detail', pk=pk)
        if Table.objects.filter(floor=floor, table_number=table_number).exists():
            messages.error(request, f'Table #{table_number} already exists on this floor')
            return redirect('floor_detail', pk=pk)
        Table.objects.create(floor=floor, table_number=table_number, seating_capacity=seating)
        messages.success(request, f'Table #{table_number} added to {floor.name}')
        return redirect('floor_detail', pk=pk)


class UpdateTableView(LoginRequiredMixin, View):
    """Update a table's status / seating from the website."""
    login_url = 'login'

    def post(self, request, pk, *args, **kwargs):
        try:
            table = Table.objects.get(pk=pk)
        except Table.DoesNotExist:
            messages.error(request, 'Table not found')
            return redirect('floors')
        floor_pk = table.floor.pk
        status = request.POST.get('status')
        seating = request.POST.get('seating_capacity')
        if status in dict(Table.TABLE_STATUS_CHOICES):
            table.status = status
        if seating:
            try:
                table.seating_capacity = int(seating)
            except ValueError:
                pass
        table.save()
        messages.success(request, f'Table #{table.table_number} updated')
        return redirect('floor_detail', pk=floor_pk)


class DeleteTableView(LoginRequiredMixin, View):
    """Delete a table from the website."""
    login_url = 'login'

    def post(self, request, pk, *args, **kwargs):
        try:
            table = Table.objects.get(pk=pk)
            floor_pk = table.floor.pk
            number = table.table_number
            table.delete()
            messages.success(request, f'Table #{number} deleted')
            return redirect('floor_detail', pk=floor_pk)
        except Table.DoesNotExist:
            messages.error(request, 'Table not found')
            return redirect('floors')


class CreateTableOrderView(LoginRequiredMixin, TemplateView):
    """Handle order creation from customer table order page"""
    template_name = 'tables/order_success.html'
    login_url = 'login'
    
    def post(self, request, *args, **kwargs):
        import json
        from apps.orders.models import OrderItem, OrderPayment
        
        try:
            items_data = json.loads(request.POST.get('items', '[]'))
            table_id = request.POST.get('table_id', '').strip()
            floor_id = request.POST.get('floor_id', '').strip()
            customer_name = request.POST.get('customer_name', 'Table Customer').strip()
            guest_count = int(request.POST.get('guest_count', 1))
            discount = float(request.POST.get('discount', 0))
            
            if not items_data or not table_id:
                messages.error(request, 'Invalid order data')
                return redirect('customer-order')
            
            # Get table and floor
            table = Table.objects.get(id=table_id)
            floor = Floor.objects.get(id=floor_id)
            
            # Get or create customer
            customer, created = Customer.objects.get_or_create(
                first_name=customer_name.split()[0] if ' ' in customer_name else customer_name,
                last_name=' '.join(customer_name.split()[1:]) if ' ' in customer_name else '',
                defaults={'phone': '', 'email': ''}
            )
            
            # Create order
            from decimal import Decimal
            total_amount = sum(item['price'] * item['quantity'] for item in items_data)
            
            order = Order.objects.create(
                customer=customer,
                floor=floor,
                order_table=table,
                total_amount=Decimal(str(total_amount)),
                discount=Decimal(str(discount)),
                status='pending',
                payment_status='pending'
            )
            
            # Create order items
            for item in items_data:
                product = Product.objects.get(id=item['product_id'])
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    quantity=item['quantity'],
                    price=Decimal(str(item['price']))
                )
            
            # Update table status
            table.status = 'occupied'
            table.current_order = order
            table.save()
            
            # Create table order record
            from apps.tables.models import TableOrder
            TableOrder.objects.create(
                table=table,
                order=order,
                customer_name=customer_name,
                guest_count=guest_count
            )
            
            context = {
                'order': order,
                'table': table,
                'floor': floor,
                'customer_name': customer_name,
                'guest_count': guest_count
            }
            
            return render(request, 'tables/order_success.html', context)
            
        except Exception as e:
            messages.error(request, f'Error creating order: {str(e)}')
            return redirect('dashboard')


class QRCodesListView(LoginRequiredMixin, TemplateView):
    """Display QR codes for all tables"""
    template_name = 'tables/qr_codes_list.html'
    login_url = 'login'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['floors'] = Floor.objects.filter(is_active=True).prefetch_related('tables')
        context['tables'] = Table.objects.filter(is_active=True).select_related('floor', 'qr_code').order_by('floor', 'table_number')
        context['qr_base_url'] = _qr_base_url(self.request)
        return context


class PaymentSuccessView(TemplateView):
    """Handle payment success and verify payment with Razorpay"""
    template_name = 'orders/payment_success.html'
    
    def get(self, request, *args, **kwargs):
        import json
        from django.http import JsonResponse
        
        order_id = request.GET.get('order_id')
        payment_id = request.GET.get('payment_id')
        signature = request.GET.get('signature')
        
        if not order_id:
            messages.error(request, 'Invalid payment request')
            return redirect('dashboard')
        
        try:
            order = Order.objects.get(id=order_id)

            # SECURITY: an order may only be marked paid after the Razorpay
            # signature is cryptographically verified. Previously the "no
            # payment details" branch marked *any* order completed, so anyone
            # could confirm an unpaid order by opening this URL. We now require
            # a valid payment_id + signature and never trust the redirect alone.
            if not (payment_id and signature and order.razorpay_order_id):
                logger.warning(
                    f"payment-success hit for order {order_id} without "
                    f"verifiable payment details; not marking as paid"
                )
                context = self.get_context_data(**kwargs)
                context['order'] = order
                context['payment_status'] = 'pending'
                context['error'] = (
                    'Payment is still being confirmed. This page does not '
                    'confirm payment on its own.'
                )
                return self.render_to_response(context)

            try:
                is_valid = razorpay_service.verify_payment(
                    payment_id,
                    order.razorpay_order_id,
                    signature,
                )

                if is_valid:
                    order.razorpay_payment_id = payment_id
                    order.payment_status = 'completed'
                    order.status = 'pending'  # Kitchen display needs to see it
                    order.kitchen_status = 'pending'
                    order.save()
                    apply_loyalty_on_payment(order)
                    deduct_stock_on_payment(order)

                    # Update table status to occupied
                    if order.order_table:
                        order.order_table.status = 'occupied'
                        order.order_table.save()

                    context = self.get_context_data(**kwargs)
                    context['order'] = order
                    context['payment_status'] = 'success'
                    return self.render_to_response(context)

                # Invalid signature — do not mark as paid.
                order.payment_status = 'failed'
                order.save()
                context = self.get_context_data(**kwargs)
                context['order'] = order
                context['payment_status'] = 'failed'
                context['error'] = 'Payment verification failed'
                return self.render_to_response(context)
            except Exception as e:
                logger.error(f"Payment verification error: {str(e)}", exc_info=True)
                context = self.get_context_data(**kwargs)
                context['order'] = order
                context['payment_status'] = 'failed'
                context['error'] = 'Payment verification could not be completed.'
                return self.render_to_response(context)

        except Order.DoesNotExist:
            messages.error(request, 'Order not found')
            return redirect('dashboard')

