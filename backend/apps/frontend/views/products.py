"""Product catalogue management (admin-gated)."""
from apps.frontend.views.common import *  # noqa: F401,F403


class ProductsListView(LoginRequiredMixin, ListView):
    model = Product
    template_name = 'products/products.html'
    context_object_name = 'products'
    login_url = 'login'


class CreateProductView(StaffRequiredMixin, TemplateView):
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


class EditProductView(StaffRequiredMixin, DetailView):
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


class DeleteProductView(StaffRequiredMixin, DetailView):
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
