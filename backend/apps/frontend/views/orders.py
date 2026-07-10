"""Staff order management, POS order creation, payment processing, invoices, refunds, transactions."""
from apps.frontend.views.common import *  # noqa: F401,F403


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
