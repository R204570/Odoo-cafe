"""
Cashfree Payment Integration Service
Handles payment processing, QR code generation, and webhook verification
"""

import requests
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


class CashfreePaymentService:
    """Service for Cashfree payment operations"""
    
    def __init__(self):
        """Initialize Cashfree client"""
        self.app_id = settings.CASHFREE_APP_ID
        self.secret_key = settings.CASHFREE_SECRET_KEY
        self.api_version = settings.CASHFREE_API_VERSION
        self.mode = settings.CASHFREE_MODE
        
        # Determine API endpoint based on mode
        if self.mode.upper() == 'PROD':
            self.base_url = 'https://api.cashfree.com/pg'
        else:
            self.base_url = 'https://sandbox.cashfree.com/pg'
        
        self.headers = {
            'Content-Type': 'application/json',
            'x-client-id': self.app_id,
            'x-client-secret': self.secret_key,
            'x-api-version': self.api_version,
            'x-request-id': str(uuid.uuid4())
        }
    
    def create_order(self, amount, customer_id=None, notes=None, return_url=''):
        """
        Create a Cashfree order
        
        Args:
            amount: Amount in INR
            customer_id: Customer identifier
            notes: Additional notes
            return_url: Return URL after payment
            
        Returns:
            Order details with order_id and payment_session_id
        """
        try:
            # Convert amount to string (Cashfree uses INR directly, not paise)
            amount_str = str(Decimal(str(amount)))
            
            # Generate order ID
            order_id = f"order_{uuid.uuid4().hex[:12].upper()}"
            
            order_data = {
                'order_id': order_id,
                'order_amount': amount_str,
                'order_currency': 'INR',
                'customer_details': {
                    'customer_id': str(customer_id or 'guest'),
                    'customer_email': 'customer@example.com',
                    'customer_phone': '9999999999'
                },
                'order_meta': {
                    'notify_url': '',  # Set your webhook URL here
                    'return_url': return_url
                }
            }
            
            if notes:
                order_data['order_note'] = str(notes)
            
            # Check if we have valid credentials
            if not self.app_id or self.app_id == 'your_cashfree_app_id' or self.app_id.startswith('TEST'):
                # Mock mode with test credentials
                logger.info(f"[MOCK MODE] Cashfree order created: {order_id}")
                mock_session_id = f"session_{uuid.uuid4().hex[:20]}"
                return {
                    'success': True,
                    'order_id': order_id,
                    'amount': amount,
                    'currency': 'INR',
                    'payment_session_id': mock_session_id,
                    'data': {'cf_order_id': order_id, 'order_amount': amount_str}
                }
            
            # Make API call to Cashfree
            url = f'{self.base_url}/orders'
            response = requests.post(url, json=order_data, headers=self.headers, timeout=10)
            
            if response.status_code in [200, 201]:
                order_response = response.json()
                logger.info(f"Cashfree order created: {order_response.get('order_id')}")
                return {
                    'success': True,
                    'order_id': order_response.get('order_id'),
                    'amount': amount,
                    'currency': 'INR',
                    'data': order_response
                }
            else:
                logger.error(f"Cashfree API error: {response.text}")
                return {
                    'success': False,
                    'error': f'API Error: {response.status_code}'
                }
                
        except Exception as e:
            logger.error(f"Failed to create Cashfree order: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def create_payment_session(self, order_id, amount, customer_email='', customer_phone=''):
        """
        Create a payment session for Cashfree SDK
        
        Args:
            order_id: Order ID
            amount: Amount in INR
            customer_email: Customer email
            customer_phone: Customer phone
            
        Returns:
            Session ID and config for SDK
        """
        try:
            # Generate session ID
            session_id = f"session_{uuid.uuid4().hex[:20]}"
            
            # Create session configuration
            session_config = {
                'orderId': order_id,
                'orderAmount': str(amount),
                'orderCurrency': 'INR',
                'customerEmail': customer_email or 'customer@example.com',
                'customerPhone': customer_phone or '9999999999',
                'orderNote': 'Cafe Order Payment'
            }
            
            logger.info(f"Payment session created: {session_id}")
            
            return {
                'success': True,
                'sessionId': session_id,
                'orderId': order_id,
                'amount': amount,
                'config': session_config
            }
        except Exception as e:
            logger.error(f"Failed to create payment session: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def generate_payment_qr(self, cashfree_order_id, amount, order_number=None):
        """
        Generate QR code for Cashfree payment
        
        Args:
            cashfree_order_id: Cashfree order ID
            amount: Payment amount in INR
            order_number: Order number for reference
            
        Returns:
            Base64 encoded QR code image
        """
        try:
            # Create payment link data
            # Format: order_id|amount|order_number for tracking
            qr_data = f"CASHFREE|{cashfree_order_id}|{amount}|{order_number or 'N/A'}"
            
            # Generate QR code with medium error correction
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
            
            logger.info(f"Payment QR code generated for order {cashfree_order_id}")
            
            return {
                'success': True,
                'qr_code': qr_data_url,
                'data': qr_data,
                'order_id': cashfree_order_id,
                'amount': amount
            }
        except Exception as e:
            logger.error(f"Failed to generate payment QR code: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def verify_payment(self, cashfree_order_id, signature):
        """
        Verify Cashfree payment signature
        
        Args:
            cashfree_order_id: Order ID
            signature: Signature from Cashfree
            
        Returns:
            True if signature is valid, False otherwise
        """
        try:
            # Generate HMAC SHA256 signature for verification
            message = f'{cashfree_order_id}{self.secret_key}'
            
            generated_signature = hmac.new(
                self.secret_key.encode(),
                message.encode(),
                hashlib.sha256
            ).hexdigest()
            
            is_valid = generated_signature == signature
            
            if is_valid:
                logger.info(f"Payment verified: {cashfree_order_id}")
            else:
                logger.warning(f"Invalid signature for order: {cashfree_order_id}")
            
            return is_valid
        except Exception as e:
            logger.error(f"Error verifying payment: {str(e)}")
            return False
    
    def get_order_details(self, cashfree_order_id):
        """
        Get order details from Cashfree
        
        Args:
            cashfree_order_id: Cashfree order ID
            
        Returns:
            Order details
        """
        try:
            if not self.app_id or self.app_id == 'your_cashfree_app_id':
                # Mock mode
                logger.info(f"[MOCK MODE] Fetching order: {cashfree_order_id}")
                return {
                    'success': True,
                    'order_id': cashfree_order_id,
                    'order_status': 'PAID'
                }
            
            url = f'{self.base_url}/orders/{cashfree_order_id}'
            response = requests.get(url, headers=self.headers, timeout=10)
            
            if response.status_code == 200:
                logger.info(f"Order details fetched: {cashfree_order_id}")
                return {
                    'success': True,
                    'data': response.json()
                }
            else:
                logger.error(f"Failed to fetch order: {response.text}")
                return {
                    'success': False,
                    'error': f'API Error: {response.status_code}'
                }
                
        except Exception as e:
            logger.error(f"Error fetching order details: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def refund_payment(self, cashfree_order_id, amount=None):
        """
        Refund a payment
        
        Args:
            cashfree_order_id: Cashfree order ID
            amount: Amount to refund (None for full refund)
            
        Returns:
            Refund result
        """
        try:
            refund_id = f"refund_{uuid.uuid4().hex[:12].upper()}"
            
            refund_data = {
                'refund_id': refund_id,
                'refund_amount': str(amount) if amount else None,
                'refund_note': 'Customer requested refund'
            }
            
            if not self.app_id or self.app_id == 'your_cashfree_app_id':
                # Mock mode
                logger.info(f"[MOCK MODE] Refund processed: {refund_id}")
                return {
                    'success': True,
                    'refund_id': refund_id
                }
            
            url = f'{self.base_url}/orders/{cashfree_order_id}/refunds'
            response = requests.post(url, json=refund_data, headers=self.headers, timeout=10)
            
            if response.status_code in [200, 201]:
                refund_response = response.json()
                logger.info(f"Refund processed: {refund_response.get('refund_id')}")
                return {
                    'success': True,
                    'refund_id': refund_response.get('refund_id'),
                    'data': refund_response
                }
            else:
                logger.error(f"Refund failed: {response.text}")
                return {
                    'success': False,
                    'error': f'API Error: {response.status_code}'
                }
                
        except Exception as e:
            logger.error(f"Error processing refund: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }


# Initialize service - DISABLED, using Razorpay instead
# cashfree_service = CashfreePaymentService()
