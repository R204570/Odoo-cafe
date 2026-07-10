"""Customer-facing QR ordering: menu, checkout, loyalty, payment confirm/cancel, tracking."""
from apps.frontend.views.common import *  # noqa: F401,F403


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
        from django.core.cache import cache

        # Anti-enumeration throttle: cap lookups per client IP so an attacker
        # can't sweep phone numbers to harvest customers.
        ip = request.META.get('REMOTE_ADDR', 'unknown')
        rl_key = f'loyalty_lookup_rl:{ip}'
        attempts = cache.get(rl_key, 0)
        if attempts >= 30:
            return JsonResponse(
                {'found': False, 'points': 0, 'error': 'Too many requests'}, status=429
            )
        cache.set(rl_key, attempts + 1, 300)  # 30 lookups / 5 min / IP

        phone = request.POST.get('phone', '').strip()
        if not phone:
            return JsonResponse({'found': False, 'points': 0})

        customer = Customer.objects.filter(phone=phone).first()
        if customer is None:
            return JsonResponse({'found': False, 'points': 0})

        # Expose ONLY what the checkout needs (points + first name for the
        # greeting). Never leak email / full name to whoever guesses a phone.
        return JsonResponse({
            'found': True,
            'points': customer.loyalty_points,
            'rupee_value': customer.loyalty_points * RUPEE_VALUE_PER_POINT,
            'first_name': customer.first_name or '',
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
