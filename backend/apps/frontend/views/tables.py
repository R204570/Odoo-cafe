"""Floors & tables management and table QR-code generation."""
from apps.frontend.views.common import *  # noqa: F401,F403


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
