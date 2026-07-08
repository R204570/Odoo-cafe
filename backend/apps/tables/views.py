from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.views import APIView
from django.db.models import Count
from django.shortcuts import render, get_object_or_404
from django.views import View
from .models import Floor, Table, TableQRCode, TableOrder
from .serializers import FloorSerializer, TableSerializer, TableQRCodeSerializer, TableOrderSerializer
from apps.orders.qrcode_service import QRCodeService


class FloorViewSet(viewsets.ModelViewSet):
    """Floor management viewset"""
    queryset = Floor.objects.all()
    serializer_class = FloorSerializer
    permission_classes = [IsAuthenticated]

    @action(detail=True, methods=['get'])
    def tables(self, request, pk=None):
        """Get all tables for a floor"""
        floor = self.get_object()
        tables = floor.tables.all()
        serializer = TableSerializer(tables, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def generate_qr_codes(self, request, pk=None):
        """Generate QR codes for all tables in floor"""
        floor = self.get_object()
        tables = floor.tables.filter(is_active=True)
        
        qr_codes_created = 0
        for table in tables:
            qr_code_url = f"{request.build_absolute_uri('/')[:request.build_absolute_uri('/').rfind('/')]}/table/{table.unique_token}/menu/"
            
            qr_code_image = QRCodeService.generate_order_qr(
                order_id=str(table.id),
                order_number=f"TABLE-{table.table_number}"
            )
            
            TableQRCode.objects.update_or_create(
                table=table,
                defaults={
                    'qr_data': qr_code_image,
                    'qr_url': qr_code_url,
                    'token': table.unique_token
                }
            )
            qr_codes_created += 1

        return Response({
            'success': True,
            'message': f'{qr_codes_created} QR codes generated',
            'floor': floor.name
        })

    @action(detail=False, methods=['get'])
    def summary(self, request):
        """Get summary of all floors and table status"""
        floors = self.get_queryset()
        summary_data = []
        
        for floor in floors:
            tables = floor.tables.all()
            summary_data.append({
                'floor_id': str(floor.id),
                'floor_name': floor.name,
                'total_tables': tables.count(),
                'available_tables': tables.filter(status='available').count(),
                'occupied_tables': tables.filter(status='occupied').count(),
                'reserved_tables': tables.filter(status='reserved').count(),
            })
        
        return Response(summary_data)


class TableViewSet(viewsets.ModelViewSet):
    """Table management viewset"""
    queryset = Table.objects.all()
    serializer_class = TableSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['floor', 'status', 'is_active']

    @action(detail=True, methods=['patch'])
    def change_status(self, request, pk=None):
        """Change table status"""
        table = self.get_object()
        new_status = request.data.get('status')
        
        if new_status not in dict(Table.TABLE_STATUS_CHOICES):
            return Response(
                {'error': 'Invalid status'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        table.status = new_status
        table.save()
        
        serializer = self.get_serializer(table)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def qr_code(self, request, pk=None):
        """Get QR code for table"""
        table = self.get_object()
        try:
            qr_code = table.qr_code
            serializer = TableQRCodeSerializer(qr_code)
            return Response(serializer.data)
        except TableQRCode.DoesNotExist:
            return Response(
                {'error': 'QR code not generated'},
                status=status.HTTP_404_NOT_FOUND
            )

    @action(detail=False, methods=['get'])
    def by_status(self, request):
        """Get tables grouped by status"""
        floor_id = request.query_params.get('floor_id')
        
        if floor_id:
            tables = Table.objects.filter(floor_id=floor_id)
        else:
            tables = self.get_queryset()
        
        status_groups = {}
        for choice_value, choice_label in Table.TABLE_STATUS_CHOICES:
            status_groups[choice_label] = TableSerializer(
                tables.filter(status=choice_value),
                many=True
            ).data
        
        return Response(status_groups)


class TableQRCodeViewSet(viewsets.ReadOnlyModelViewSet):
    """Table QR code management"""
    queryset = TableQRCode.objects.all()
    serializer_class = TableQRCodeSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = 'token'

    @action(detail=False, methods=['post'])
    def generate_for_table(self, request):
        """Generate QR code for specific table"""
        table_id = request.data.get('table_id')
        
        try:
            table = Table.objects.get(id=table_id)
        except Table.DoesNotExist:
            return Response(
                {'error': 'Table not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        qr_code_url = f"{request.build_absolute_uri('/')[:request.build_absolute_uri('/').rfind('/')]}/table/{table.unique_token}/menu/"
        
        qr_code_image = QRCodeService.generate_order_qr(
            order_id=str(table.id),
            order_number=f"TABLE-{table.table_number}"
        )
        
        qr_code, created = TableQRCode.objects.update_or_create(
            table=table,
            defaults={
                'qr_data': qr_code_image,
                'qr_url': qr_code_url,
                'token': table.unique_token
            }
        )
        
        serializer = self.get_serializer(qr_code)
        return Response(serializer.data)


class TableOrderViewSet(viewsets.ModelViewSet):
    """Table order history management"""
    queryset = TableOrder.objects.all()
    serializer_class = TableOrderSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['table', 'order']

    @action(detail=False, methods=['get'])
    def active_sessions(self, request):
        """Get all active table sessions"""
        active_sessions = TableOrder.objects.filter(session_end__isnull=True)
        serializer = self.get_serializer(active_sessions, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def end_session(self, request, pk=None):
        """End table session"""
        table_order = self.get_object()
        
        from django.utils import timezone
        table_order.session_end = timezone.now()
        table_order.save()
        
        # Update table status
        table = table_order.table
        table.status = 'available'
        table.current_order = None
        table.save()
        
        serializer = self.get_serializer(table_order)
        return Response(serializer.data)


class FloorLayoutView(APIView):
    """Get floor layout with all tables"""
    permission_classes = [IsAuthenticated]

    def get(self, request, floor_id):
        try:
            floor = Floor.objects.get(id=floor_id)
        except Floor.DoesNotExist:
            return Response(
                {'error': 'Floor not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        tables = Table.objects.filter(floor=floor).values(
            'id', 'table_number', 'status', 'seating_capacity',
            'position_x', 'position_y', 'unique_token'
        )
        
        return Response({
            'floor': {
                'id': str(floor.id),
                'name': floor.name,
                'description': floor.description
            },
            'tables': list(tables),
            'layout': {
                'rows': 2,
                'columns': 3,
                'total_capacity': sum(t['seating_capacity'] for t in tables)
            }
        })


class TableMenuView(APIView):
    """Menu view for specific table (accessible by table token)"""
    permission_classes = [AllowAny]

    def get(self, request, token):
        try:
            qr_code = TableQRCode.objects.get(token=token)
            table = qr_code.table
        except TableQRCode.DoesNotExist:
            return Response(
                {'error': 'Invalid table token'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        from apps.products.models import Product, Category
        
        # Get categories and products
        categories = Category.objects.filter(is_active=True).values('id', 'name')
        products = Product.objects.filter(is_active=True).values(
            'id', 'name', 'description', 'price', 'category_id'
        )
        
        return Response({
            'table': {
                'id': str(table.id),
                'number': table.table_number,
                'floor': table.floor.name,
                'seating_capacity': table.seating_capacity,
                'status': table.status
            },
            'categories': list(categories),
            'products': list(products)
        })


class TableStatusView(APIView):
    """Get or update table status"""
    permission_classes = [IsAuthenticated]

    def get(self, request, table_id):
        try:
            table = Table.objects.get(id=table_id)
        except Table.DoesNotExist:
            return Response(
                {'error': 'Table not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        return Response({
            'table_number': table.table_number,
            'floor': table.floor.name,
            'status': table.status,
            'seating_capacity': table.seating_capacity,
            'current_order_id': str(table.current_order.id) if table.current_order else None,
            'current_order_status': table.current_order.status if table.current_order else None
        })

    def patch(self, request, table_id):
        try:
            table = Table.objects.get(id=table_id)
        except Table.DoesNotExist:
            return Response(
                {'error': 'Table not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        new_status = request.data.get('status')
        if new_status:
            table.status = new_status
            table.save()
        
        return Response({
            'success': True,
            'status': table.status
        })


class CheckTableOrderView(APIView):
    """Check if table has active order"""
    permission_classes = [AllowAny]

    def get(self, request, table_id):
        try:
            table = Table.objects.get(id=table_id)
        except Table.DoesNotExist:
            return Response(
                {'error': 'Table not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        has_order = table.current_order is not None
        
        return Response({
            'table_id': str(table.id),
            'table_number': table.table_number,
            'has_active_order': has_order,
            'current_order_id': str(table.current_order.id) if has_order else None,
            'order_status': table.current_order.status if has_order else None
        })


class CustomerOrderView(View):
    """Customer-facing order page for table ordering"""
    
    def get(self, request, token):
        """Display order page for customer"""
        try:
            qr_code = TableQRCode.objects.get(token=token)
            table = qr_code.table
        except TableQRCode.DoesNotExist:
            return render(request, 'tables/error.html', {
                'error': 'Invalid table code',
                'message': 'The table you are trying to access is not available.'
            }, status=404)
        
        from apps.products.models import Product, Category
        
        # Get all active categories and products
        categories = Category.objects.filter(is_active=True)
        products = Product.objects.filter(is_active=True)
        
        context = {
            'table': table,
            'floor': table.floor,
            'categories': categories,
            'products': products,
            'token': token,
        }
        
        return render(request, 'tables/customer_order.html', context)
