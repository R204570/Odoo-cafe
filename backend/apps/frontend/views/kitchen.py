"""Kitchen display + staff order-management boards and their polling APIs."""
from apps.frontend.views.common import *  # noqa: F401,F403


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
