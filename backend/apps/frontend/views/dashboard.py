"""Dashboard / home."""
from apps.frontend.views.common import *  # noqa: F401,F403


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
