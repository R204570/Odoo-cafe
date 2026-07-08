"""
Razorpay Webhook Handler

This module handles Razorpay webhook events for asynchronous payment notifications.
Webhooks ensure payment status updates even if the frontend doesn't complete the verification flow.

Webhook events can be received for:
- payment.authorized
- payment.captured
- payment.failed
- payment.disputed
- refund.created
- refund.processed
"""

import hmac
import hashlib
import json
import logging
from typing import Dict, Any
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import csrf_exempt
from django.views.decorators.csrf import require_http_methods

logger = logging.getLogger(__name__)


class RazorpayWebhookHandler:
    """
    Handles Razorpay webhook events
    """

    def __init__(self):
        self.webhook_secret = getattr(settings, 'RAZORPAY_WEBHOOK_SECRET', '')

    def verify_webhook_signature(self, body: str, signature: str) -> bool:
        """
        Verify Razorpay webhook signature

        Args:
            body: Raw webhook body
            signature: X-Razorpay-Signature header value

        Returns:
            bool: True if signature is valid
        """
        if not self.webhook_secret:
            logger.warning("RAZORPAY_WEBHOOK_SECRET not configured")
            return False

        generated_signature = hmac.new(
            self.webhook_secret.encode(),
            body.encode(),
            hashlib.sha256,
        ).hexdigest()

        return generated_signature == signature

    def handle_payment_authorized(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handle payment.authorized event

        Args:
            data: Webhook event data

        Returns:
            dict: Event handling result
        """
        from .models import Payment, Order

        try:
            payment_id = data.get("payment", {}).get("id")
            razorpay_order_id = data.get("payment", {}).get("order_id")

            if not payment_id or not razorpay_order_id:
                return {"success": False, "error": "Missing payment or order ID"}

            # Find payment by Razorpay order ID
            payment = Payment.objects.filter(
                razorpay_order_id=razorpay_order_id
            ).first()

            if not payment:
                logger.warning(
                    f"Payment not found for Razorpay order: {razorpay_order_id}"
                )
                return {"success": False, "error": "Payment not found"}

            # Update payment status
            payment.razorpay_payment_id = payment_id
            payment.status = "initiated"
            payment.save()

            logger.info(f"Payment authorized: {payment_id}")
            return {"success": True, "message": "Payment authorized"}

        except Exception as e:
            logger.error(f"Error handling payment authorized: {str(e)}")
            return {"success": False, "error": str(e)}

    def handle_payment_captured(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handle payment.captured event

        Args:
            data: Webhook event data

        Returns:
            dict: Event handling result
        """
        from .models import Payment, Order

        try:
            payment_id = data.get("payment", {}).get("id")
            razorpay_order_id = data.get("payment", {}).get("order_id")

            if not payment_id or not razorpay_order_id:
                return {"success": False, "error": "Missing payment or order ID"}

            # Find payment
            payment = Payment.objects.filter(
                razorpay_order_id=razorpay_order_id
            ).first()

            if not payment:
                logger.warning(
                    f"Payment not found for Razorpay order: {razorpay_order_id}"
                )
                return {"success": False, "error": "Payment not found"}

            # Update payment and order status
            payment.razorpay_payment_id = payment_id
            payment.status = "completed"
            payment.save()

            order = payment.order
            order.payment_status = "completed"
            order.status = "pending"  # Kitchen needs to see it for preparation
            order.save()

            logger.info(f"Payment captured: {payment_id}, Order: {order.id}")
            return {"success": True, "message": "Payment captured"}

        except Exception as e:
            logger.error(f"Error handling payment captured: {str(e)}")
            return {"success": False, "error": str(e)}

    def handle_payment_failed(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handle payment.failed event

        Args:
            data: Webhook event data

        Returns:
            dict: Event handling result
        """
        from .models import Payment

        try:
            payment_id = data.get("payment", {}).get("id")
            razorpay_order_id = data.get("payment", {}).get("order_id")
            error_code = data.get("payment", {}).get("error_code")
            error_description = data.get("payment", {}).get("error_description")

            if not payment_id or not razorpay_order_id:
                return {"success": False, "error": "Missing payment or order ID"}

            # Find payment
            payment = Payment.objects.filter(
                razorpay_order_id=razorpay_order_id
            ).first()

            if not payment:
                logger.warning(
                    f"Payment not found for Razorpay order: {razorpay_order_id}"
                )
                return {"success": False, "error": "Payment not found"}

            # Update payment status
            payment.razorpay_payment_id = payment_id
            payment.status = "failed"
            payment.save()

            logger.warning(
                f"Payment failed: {payment_id}, Error: {error_code} - {error_description}"
            )
            return {
                "success": True,
                "message": "Payment failure recorded",
                "error_code": error_code,
                "error_description": error_description,
            }

        except Exception as e:
            logger.error(f"Error handling payment failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def handle_refund_created(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handle refund.created event

        Args:
            data: Webhook event data

        Returns:
            dict: Event handling result
        """
        from .models import Payment, Refund

        try:
            payment_id = data.get("refund", {}).get("payment_id")
            refund_id = data.get("refund", {}).get("id")
            amount = data.get("refund", {}).get("amount")

            if not payment_id or not refund_id:
                return {"success": False, "error": "Missing payment or refund ID"}

            # Find payment
            payment = Payment.objects.filter(
                razorpay_payment_id=payment_id
            ).first()

            if not payment:
                logger.warning(f"Payment not found for ID: {payment_id}")
                return {"success": False, "error": "Payment not found"}

            # Create or update refund record (if you have a Refund model)
            # For now, just update payment status
            payment.status = "refunded"
            payment.save()

            logger.info(f"Refund created: {refund_id}, Amount: {amount}")
            return {"success": True, "message": "Refund recorded"}

        except Exception as e:
            logger.error(f"Error handling refund created: {str(e)}")
            return {"success": False, "error": str(e)}

    def process_webhook(self, event_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process webhook event based on type

        Args:
            event_type: Type of webhook event
            data: Event data

        Returns:
            dict: Processing result
        """
        event_handlers = {
            "payment.authorized": self.handle_payment_authorized,
            "payment.captured": self.handle_payment_captured,
            "payment.failed": self.handle_payment_failed,
            "refund.created": self.handle_refund_created,
        }

        handler = event_handlers.get(event_type)
        if handler:
            return handler(data)
        else:
            logger.warning(f"Unhandled webhook event type: {event_type}")
            return {"success": False, "error": f"Unhandled event type: {event_type}"}


# Django view for webhook endpoint
@csrf_exempt
@require_http_methods(["POST"])
def razorpay_webhook(request):
    """
    Django view to handle Razorpay webhooks

    Expected endpoint: POST /api/v1/payments/razorpay-webhook/

    Headers should include:
    - X-Razorpay-Signature: HMAC SHA256 signature

    Body: JSON event data
    """
    try:
        # Get webhook body
        body = request.body.decode("utf-8")
        signature = request.META.get("HTTP_X_RAZORPAY_SIGNATURE")

        if not signature:
            logger.warning("Razorpay webhook received without signature")
            return JsonResponse(
                {"success": False, "error": "Missing signature"},
                status=400,
            )

        # Initialize webhook handler
        handler = RazorpayWebhookHandler()

        # Verify signature
        if not handler.verify_webhook_signature(body, signature):
            logger.warning("Razorpay webhook signature verification failed")
            return JsonResponse(
                {"success": False, "error": "Signature verification failed"},
                status=401,
            )

        # Parse event data
        event_data = json.loads(body)
        event_type = event_data.get("event")
        event_payload = event_data.get("payload")

        if not event_type or not event_payload:
            return JsonResponse(
                {"success": False, "error": "Invalid event data"},
                status=400,
            )

        logger.info(f"Processing Razorpay webhook: {event_type}")

        # Process webhook
        result = handler.process_webhook(event_type, event_payload)

        status_code = 200 if result.get("success") else 400
        return JsonResponse(result, status=status_code)

    except json.JSONDecodeError:
        logger.error("Invalid JSON in webhook body")
        return JsonResponse(
            {"success": False, "error": "Invalid JSON"},
            status=400,
        )
    except Exception as e:
        logger.error(f"Webhook processing error: {str(e)}")
        return JsonResponse(
            {"success": False, "error": str(e)},
            status=500,
        )


# Example usage in views.py:
"""
from .webhook import razorpay_webhook

# In your urls.py:
from django.urls import path
from . import views

urlpatterns = [
    # ... other URLs ...
    path('api/v1/payments/razorpay-webhook/', razorpay_webhook, name='razorpay_webhook'),
]

# Then in Razorpay Dashboard:
# Settings → Webhooks → Add webhook
# URL: https://yourdomain.com/api/v1/payments/razorpay-webhook/
# Events: payment.authorized, payment.captured, payment.failed, refund.created
"""
