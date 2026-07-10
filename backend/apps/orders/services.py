"""Order domain services — loyalty & stock business rules.

Kept out of the view layer so the rules live in one place, are unit-testable
without HTTP, and can be reused by any caller (web views, API, management
commands). Views import these; they never re-implement the logic.

Money/tax note: GST is 18% (``GST_RATE`` on the Order model, split 9% CGST +
9% SGST). Loyalty: earn 10% of the amount paid, 1 point redeems for ₹1, and an
order that redeems points earns nothing (spend OR earn, never both).
"""

# Loyalty program parameters.
POINTS_EARN_PERCENT = 10      # points earned = 10% of the amount paid
RUPEE_VALUE_PER_POINT = 1     # 1 point redeems for ₹1


def apply_loyalty_on_payment(order):
    """Award loyalty points when an order is paid, exactly once.

    Redeemed points are *already* deducted at order creation (reserved), so this
    only awards. Business rule: an order that redeemed points earns NOTHING —
    you either spend points or earn them, never both on the same purchase.
    Idempotent via the ``loyalty_processed`` flag so retries never double up.
    """
    if order is None or order.loyalty_processed or not order.customer_id:
        return
    customer = order.customer
    if customer is None:
        return

    earned = 0
    if not order.points_redeemed:
        # No redemption on this order -> award 10% of the amount paid.
        earned = int(float(order.total_amount) * POINTS_EARN_PERCENT / 100)
        customer.loyalty_points = customer.loyalty_points + earned
        customer.save(update_fields=['loyalty_points'])

    order.points_earned = earned
    order.loyalty_processed = True
    order.save(update_fields=['points_earned', 'loyalty_processed'])


def release_loyalty_reservation(order):
    """Give back points reserved for an order that was never paid (cancelled /
    dismissed). Idempotent: once the reservation is cleared it won't refund
    twice, and a paid order is never touched.
    """
    if order is None or not order.customer_id or not order.points_redeemed:
        return
    if order.payment_status == 'completed':
        return
    customer = order.customer
    if customer is not None:
        customer.loyalty_points = customer.loyalty_points + order.points_redeemed
        customer.save(update_fields=['loyalty_points'])
    order.points_redeemed = 0
    order.discount = 0
    order.save(update_fields=['points_redeemed', 'discount'])


def reverse_loyalty_on_refund(order):
    """Undo an order's loyalty effects when it is refunded: give back the points
    the customer redeemed and claw back the points the order earned. Idempotent —
    once reversed the counters are zeroed so it won't run again.
    """
    if order is None or not order.customer_id:
        return
    customer = order.customer
    if customer is None:
        return
    delta = int(order.points_redeemed or 0) - int(order.points_earned or 0)
    if delta:
        customer.loyalty_points = max(0, customer.loyalty_points + delta)
        customer.save(update_fields=['loyalty_points'])
    order.points_redeemed = 0
    order.points_earned = 0
    order.save(update_fields=['points_redeemed', 'points_earned'])


def deduct_stock_on_payment(order):
    """Reduce product stock for every line item of a paid order, exactly once
    (guarded by ``stock_deducted``), and record it in the inventory log.
    """
    if order is None or order.stock_deducted:
        return
    from apps.products.models import InventoryLog
    for item in order.orderitem_set.select_related('product').all():
        product = item.product
        if product is None:
            continue
        product.quantity_available = max(0, product.quantity_available - item.quantity)
        product.save(update_fields=['quantity_available'])
        try:
            InventoryLog.objects.create(
                product=product, quantity_change=-item.quantity,
                reason='sale', reference_id=order.invoice_number,
            )
        except Exception:
            pass
    order.stock_deducted = True
    order.save(update_fields=['stock_deducted'])


def restore_stock_on_refund(order):
    """Put stock back for a refunded/cancelled order (idempotent via the flag)."""
    if order is None or not order.stock_deducted:
        return
    from apps.products.models import InventoryLog
    for item in order.orderitem_set.select_related('product').all():
        product = item.product
        if product is None:
            continue
        product.quantity_available = product.quantity_available + item.quantity
        product.save(update_fields=['quantity_available'])
        try:
            InventoryLog.objects.create(
                product=product, quantity_change=item.quantity,
                reason='return', reference_id=order.invoice_number,
            )
        except Exception:
            pass
    order.stock_deducted = False
    order.save(update_fields=['stock_deducted'])
