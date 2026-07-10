from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, BasePermission, SAFE_METHODS
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter
from .models import Category, Product, InventoryLog
from .serializers import CategorySerializer, ProductSerializer, InventoryLogSerializer


class IsAdminOrReadOnly(BasePermission):
    """Read for any authenticated user; create/update/delete for admins only.

    Matches the UI: only admins (is_staff) manage the catalogue & prices, so the
    API must not let a lower-privilege staff/kitchen account mutate products.
    """

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return bool(request.user.is_staff)


class CategoryViewSet(viewsets.ModelViewSet):
    """ViewSet for Product Categories"""

    queryset = Category.objects.filter(is_active=True)
    serializer_class = CategorySerializer
    permission_classes = [IsAdminOrReadOnly]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ['name', 'description']
    ordering_fields = ['name', 'created_at']
    ordering = ['name']


class ProductViewSet(viewsets.ModelViewSet):
    """
    ViewSet for Products
    Includes inventory management and filtering by category
    """

    queryset = Product.objects.filter(is_active=True)
    serializer_class = ProductSerializer
    permission_classes = [IsAdminOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['category_id', 'is_active']
    search_fields = ['name', 'sku', 'description']
    ordering_fields = ['name', 'price', 'quantity_available', 'created_at']
    ordering = ['name']
    
    @action(detail=True, methods=['POST'])
    def adjust_inventory(self, request, pk=None):
        """Adjust product inventory with reason"""
        product = self.get_object()
        quantity = request.data.get('quantity', 0)
        reason = request.data.get('reason', 'adjustment')
        
        if not quantity:
            return Response(
                {'detail': 'Quantity is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Update inventory
        product.quantity_available += quantity
        product.save()
        
        # Create inventory log
        InventoryLog.objects.create(
            product_id=product.id,
            quantity_change=quantity,
            reason=reason,
            created_by=request.user.id
        )
        
        return Response({
            'detail': 'Inventory adjusted',
            'quantity_available': product.quantity_available
        })
    
    @action(detail=False, methods=['GET'])
    def low_stock(self, request):
        """Get products with low stock"""
        threshold = request.query_params.get('threshold', 10)
        products = self.get_queryset().filter(quantity_available__lt=threshold)
        serializer = self.get_serializer(products, many=True)
        return Response(serializer.data)


class InventoryLogViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for viewing inventory logs (read-only)"""
    
    queryset = InventoryLog.objects.all()
    serializer_class = InventoryLogSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ['product_id', 'reason']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
