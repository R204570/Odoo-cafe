"""Customer records and per-customer purchase history."""
from apps.frontend.views.common import *  # noqa: F401,F403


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
