"""
Razorpay Payment Integration Service
Handles payment processing and webhook verification
"""

import razorpay
import hashlib
import hmac
import logging
from decimal import Decimal
from django.conf import settings
from django.db import transaction
import uuid
import qrcode
from io import BytesIO
from base64 import b64encode

logger = logging.getLogger(__name__)


class RazorpayPaymentService:
    """Service for Razorpay payment operations"""
    
    def __init__(self):
        """Initialize Razorpay client"""
        # Check if we're using mock mode (invalid, placeholder, or test keys)
        self.is_mock = (
            settings.RAZORPAY_KEY_ID.startswith('mock_') or 
            settings.RAZORPAY_KEY_ID == 'rzp_test_rKXtZLVQz6pm1L' or
            settings.RAZORPAY_KEY_ID == 'your_razorpay_key_id' or
            not settings.RAZORPAY_KEY_ID or
            len(settings.RAZORPAY_KEY_ID.strip()) == 0
        )
        
        # Use Razorpay test key for mock mode or if placeholder is used
        if self.is_mock:
            self.key_id = 'rzp_test_1DP5Z8NQNa6nz7'  # Razorpay's public test key
            self.key_secret = settings.RAZORPAY_KEY_SECRET
        else:
            self.key_id = settings.RAZORPAY_KEY_ID
            self.key_secret = settings.RAZORPAY_KEY_SECRET
            try:
                self.client = razorpay.Client(
                    auth=(
                        self.key_id,
                        self.key_secret
                    )
                )
            except Exception as e:
                logger.warning(f"Razorpay client initialization failed, using mock mode: {str(e)}")
                self.is_mock = True
                self.key_id = 'rzp_test_1DP5Z8NQNa6nz7'
    
    def create_order(self, amount, customer_id=None, notes=None):
        """
        Create a Razorpay order
        
        Args:
            amount: Amount in paise (1 INR = 100 paise)
            customer_id: Customer identifier
            notes: Additional notes
            
        Returns:
            Order details with order_id
        """
        try:
            # Convert amount to paise (Razorpay uses paise)
            amount_paise = int(Decimal(str(amount)) * 100)
            
            # Generate a short receipt ID (max 40 chars for Razorpay)
            receipt_id = f"RCP-{uuid.uuid4().hex[:8].upper()}"
            
            order_data = {
                'amount': amount_paise,
                'currency': 'INR',
                'receipt': receipt_id,
            }
            
            if notes:
                order_data['notes'] = notes
            
            # Use mock mode if credentials aren't valid
            if self.is_mock:
                # Generate a mock Razorpay order ID
                mock_order_id = f"order_{uuid.uuid4().hex[:12].upper()}"
                logger.info(f"[MOCK MODE] Razorpay order created: {mock_order_id}")
                return {
                    'success': True,
                    'order_id': mock_order_id,
                    'amount': amount,
                    'currency': 'INR',
                    'data': {'id': mock_order_id, 'amount': amount_paise}
                }
            else:
                order = self.client.order.create(data=order_data)
                logger.info(f"Razorpay order created: {order['id']}")
                return {
                    'success': True,
                    'order_id': order['id'],
                    'amount': amount,
                    'currency': 'INR',
                    'data': order
                }
        except Exception as e:
            logger.error(f"Failed to create Razorpay order: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def verify_payment(self, razorpay_payment_id, razorpay_order_id, razorpay_signature):
        """
        Verify Razorpay payment signature
        
        Args:
            razorpay_payment_id: Payment ID from Razorpay
            razorpay_order_id: Order ID
            razorpay_signature: Signature from Razorpay
            
        Returns:
            True if signature is valid, False otherwise
        """
        try:
            message = f'{razorpay_order_id}|{razorpay_payment_id}'
            
            # Generate HMAC SHA256 signature
            generated_signature = hmac.new(
                self.key_secret.encode(),
                message.encode(),
                hashlib.sha256
            ).hexdigest()
            
            # Compare signatures
            is_valid = generated_signature == razorpay_signature
            
            if is_valid:
                logger.info(f"Payment verified: {razorpay_payment_id}")
            else:
                logger.warning(f"Invalid signature for payment: {razorpay_payment_id}")
            
            return is_valid
        except Exception as e:
            logger.error(f"Error verifying payment: {str(e)}")
            return False
    
    def capture_payment(self, razorpay_payment_id, amount):
        """
        Capture authorized payment
        
        Args:
            razorpay_payment_id: Payment ID
            amount: Amount to capture in paise
            
        Returns:
            Capture result
        """
        try:
            amount_paise = int(Decimal(str(amount)) * 100)
            
            payment = self.client.payment.capture(
                razorpay_payment_id,
                amount_paise
            )
            
            logger.info(f"Payment captured: {razorpay_payment_id}")
            return {
                'success': True,
                'data': payment
            }
        except Exception as e:
            logger.error(f"Failed to capture payment: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def refund_payment(self, razorpay_payment_id, amount=None):
        """
        Refund a payment (full or partial)
        
        Args:
            razorpay_payment_id: Payment ID to refund
            amount: Amount to refund (None for full refund)
            
        Returns:
            Refund details
        """
        try:
            refund_data = {
                'notes': {
                    'reason': 'Customer requested refund'
                }
            }
            
            if amount:
                amount_paise = int(Decimal(str(amount)) * 100)
                refund_data['amount'] = amount_paise
            
            refund = self.client.payment.refund(
                razorpay_payment_id,
                refund_data
            )
            
            logger.info(f"Refund initiated: {razorpay_payment_id}")
            return {
                'success': True,
                'refund_id': refund.get('id'),
                'amount': amount,
                'data': refund
            }
        except Exception as e:
            logger.error(f"Failed to refund payment: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def fetch_payment(self, razorpay_payment_id):
        """
        Fetch payment details from Razorpay
        
        Args:
            razorpay_payment_id: Payment ID
            
        Returns:
            Payment details
        """
        try:
            payment = self.client.payment.fetch(razorpay_payment_id)
            return {
                'success': True,
                'data': payment
            }
        except Exception as e:
            logger.error(f"Failed to fetch payment: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def fetch_order(self, razorpay_order_id):
        """
        Fetch order details from Razorpay
        
        Args:
            razorpay_order_id: Order ID
            
        Returns:
            Order details
        """
        try:
            order = self.client.order.fetch(razorpay_order_id)
            return {
                'success': True,
                'data': order
            }
        except Exception as e:
            logger.error(f"Failed to fetch order: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def generate_payment_qr(self, razorpay_order_id, amount, order_number=None):
        """
        Generate QR code for Razorpay payment
        Links to Razorpay payment page for easy mobile scanning
        
        Args:
            razorpay_order_id: Razorpay order ID
            amount: Payment amount in INR
            order_number: Order number for reference
            
        Returns:
            Base64 encoded QR code image
        """
        try:
            # Create payment link data
            # Format: order_id|amount|order_number for tracking
            qr_data = f"RAZORPAY|{razorpay_order_id}|{amount}|{order_number or 'N/A'}"
            
            # Generate QR code with medium error correction (better for small codes)
            qr = qrcode.QRCode(
                version=2,
                error_correction=qrcode.constants.ERROR_CORRECT_M,
                box_size=10,
                border=4,
            )
            qr.add_data(qr_data)
            qr.make(fit=True)
            
            # Create image
            img = qr.make_image(fill_color="black", back_color="white")
            
            # Convert to base64
            buffer = BytesIO()
            img.save(buffer, format='PNG')
            buffer.seek(0)
            
            qr_base64 = b64encode(buffer.getvalue()).decode()
            qr_data_url = f"data:image/png;base64,{qr_base64}"
            
            logger.info(f"Payment QR code generated for order {razorpay_order_id}")
            
            return {
                'success': True,
                'qr_code': qr_data_url,
                'data': qr_data,
                'order_id': razorpay_order_id,
                'amount': amount
            }
        except Exception as e:
            logger.error(f"Failed to generate payment QR code: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }


# Initialize service
razorpay_service = RazorpayPaymentService()
