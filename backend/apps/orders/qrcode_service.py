"""
QR Code Service for CAFE POS System
Generates QR codes for orders, products, and tracking
"""

import qrcode
from io import BytesIO
from base64 import b64encode
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage


class QRCodeService:
    """Service for generating and managing QR codes"""
    
    @staticmethod
    def generate_order_qr(order_id: str, order_number: str) -> str:
        """
        Generate QR code for order tracking
        
        Args:
            order_id: UUID of the order
            order_number: Order number for display
            
        Returns:
            Base64 encoded QR code image
        """
        # QR code data format: order_id|order_number
        qr_data = f"ORDER|{order_id}|{order_number}"
        
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        
        # Convert to base64
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        buffer.seek(0)
        
        qr_base64 = b64encode(buffer.getvalue()).decode()
        return f"data:image/png;base64,{qr_base64}"
    
    @staticmethod
    def generate_product_qr(product_id: str, sku: str) -> str:
        """
        Generate QR code for product
        
        Args:
            product_id: UUID of the product
            sku: Product SKU
            
        Returns:
            Base64 encoded QR code image
        """
        qr_data = f"PRODUCT|{product_id}|{sku}"
        
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        buffer.seek(0)
        
        qr_base64 = b64encode(buffer.getvalue()).decode()
        return f"data:image/png;base64,{qr_base64}"
    
    @staticmethod
    def generate_payment_qr(payment_id: str, amount: float, currency: str = "INR") -> str:
        """
        Generate QR code for payment reference
        
        Args:
            payment_id: Razorpay payment ID
            amount: Payment amount
            currency: Currency code
            
        Returns:
            Base64 encoded QR code image
        """
        qr_data = f"PAY|{payment_id}|{amount}|{currency}"
        
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        buffer.seek(0)
        
        qr_base64 = b64encode(buffer.getvalue()).decode()
        return f"data:image/png;base64,{qr_base64}"
    
    @staticmethod
    def save_qr_code(qr_base64: str, filename: str) -> str:
        """
        Save QR code to storage
        
        Args:
            qr_base64: Base64 encoded QR code
            filename: Filename to save as
            
        Returns:
            Path to saved file
        """
        # Remove data URL prefix
        if qr_base64.startswith('data:image/png;base64,'):
            qr_base64 = qr_base64.replace('data:image/png;base64,', '')
        
        # Decode base64
        qr_data = bytes(qr_base64, 'utf-8')
        qr_image = ContentFile(qr_data, name=f"{filename}.png")
        
        # Save to storage
        path = default_storage.save(f"qrcodes/{filename}.png", qr_image)
        return path
