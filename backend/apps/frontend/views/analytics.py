"""Reports / analytics (admin-gated)."""
from apps.frontend.views.common import *  # noqa: F401,F403


class AnalyticsView(StaffRequiredMixin, TemplateView):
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
