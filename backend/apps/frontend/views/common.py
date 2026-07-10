"""Shared imports, mixins and helpers for the frontend view package.

Every view submodule does ``from .common import *`` so the shared
imports and helpers (StaffRequiredMixin, cleanup_table_statuses,
service functions) live in exactly one place.
"""
from django.contrib.auth.views import LoginView
from django.contrib.auth.forms import AuthenticationForm
from django.views.generic import TemplateView, ListView, DetailView, View
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Sum, Count
from django.utils import timezone
from datetime import timedelta
from django.shortcuts import render, redirect
from django.contrib import messages
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
import logging

from apps.orders.models import Order, OrderItem, Customer, GST_RATE
from apps.products.models import Product
from apps.users.models import User
from apps.tables.models import Floor, Table
from apps.orders.razorpay_service import razorpay_service
# Domain logic (loyalty + stock rules) lives in the service layer, not here.
from apps.orders.services import (
    POINTS_EARN_PERCENT,
    RUPEE_VALUE_PER_POINT,
    apply_loyalty_on_payment,
    release_loyalty_reservation,
    reverse_loyalty_on_refund,
    deduct_stock_on_payment,
    restore_stock_on_refund,
)

logger = logging.getLogger(__name__)


class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Require an authenticated **admin** (is_staff) user.

    Function-level authorization for admin-only pages (product/user/analytics
    management). Hiding a nav link is not access control — the view itself must
    reject non-admins who navigate straight to the URL.
    """
    login_url = 'login'
    raise_exception = True  # authenticated non-admins get 403, not a login loop

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_staff


def cleanup_table_statuses():
    """Mark tables as available if they have no active orders"""
    # Get all occupied tables
    occupied_tables = Table.objects.filter(status='occupied')
    
    for table in occupied_tables:
        # Check if table has any active orders (not completed, not cancelled)
        active_orders = Order.objects.filter(
            order_table=table,
            status__in=['pending', 'confirmed', 'in_progress']
        ).exists()
        
        # If no active orders, mark table as available
        if not active_orders:
            table.status = 'available'
            table.current_order = None
            table.save()
