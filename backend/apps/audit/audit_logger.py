"""
Audit Logging Service for CAFE POS System
Tracks all significant actions for compliance and security
"""

from django.db import models
import json
from datetime import datetime
from django.utils import timezone


class AuditLogger:
    """Service for logging audit events"""
    
    # Action types
    ACTION_CREATE = 'CREATE'
    ACTION_UPDATE = 'UPDATE'
    ACTION_DELETE = 'DELETE'
    ACTION_PAYMENT = 'PAYMENT'
    ACTION_REFUND = 'REFUND'
    ACTION_LOGIN = 'LOGIN'
    ACTION_LOGOUT = 'LOGOUT'
    ACTION_ORDER_CREATED = 'ORDER_CREATED'
    ACTION_ORDER_COMPLETED = 'ORDER_COMPLETED'
    ACTION_INVENTORY_ADJUSTED = 'INVENTORY_ADJUSTED'
    
    # Severity levels
    SEVERITY_INFO = 'INFO'
    SEVERITY_WARNING = 'WARNING'
    SEVERITY_CRITICAL = 'CRITICAL'
    
    @staticmethod
    def log_action(
        user_id: str = None,
        action: str = None,
        entity_type: str = None,
        entity_id: str = None,
        changes: dict = None,
        severity: str = SEVERITY_INFO,
        ip_address: str = None,
        details: str = None
    ):
        """
        Log an action to audit trail
        
        Args:
            user_id: ID of user performing action
            action: Type of action (CREATE, UPDATE, etc)
            entity_type: Type of entity affected (Order, Product, etc)
            entity_id: ID of affected entity
            changes: Dictionary of changes made
            severity: Severity level of action
            ip_address: IP address of user
            details: Additional details
        """
        from apps.audit.models import AuditLog
        
        try:
            audit_log = AuditLog(
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id else None,
                changes=json.dumps(changes) if changes else None,
                severity=severity,
                ip_address=ip_address,
                details=details,
                timestamp=timezone.now()
            )
            audit_log.save()
            return audit_log
        except Exception as e:
            print(f"Audit logging error: {str(e)}")
            return None
    
    @staticmethod
    def log_payment(
        user_id: str = None,
        order_id: str = None,
        payment_id: str = None,
        amount: float = None,
        status: str = None,
        ip_address: str = None
    ):
        """
        Log payment action
        
        Args:
            user_id: User ID
            order_id: Order ID
            payment_id: Payment/Razorpay ID
            amount: Payment amount
            status: Payment status
            ip_address: IP address
        """
        changes = {
            'order_id': str(order_id),
            'payment_id': payment_id,
            'amount': amount,
            'status': status
        }
        
        return AuditLogger.log_action(
            user_id=user_id,
            action=AuditLogger.ACTION_PAYMENT,
            entity_type='Payment',
            entity_id=payment_id,
            changes=changes,
            severity=AuditLogger.SEVERITY_INFO,
            ip_address=ip_address,
            details=f"Payment processed: {payment_id}"
        )
    
    @staticmethod
    def log_order_creation(
        user_id: str = None,
        order_id: str = None,
        customer_id: str = None,
        total_amount: float = None,
        ip_address: str = None
    ):
        """
        Log order creation
        
        Args:
            user_id: User ID
            order_id: Order ID
            customer_id: Customer ID
            total_amount: Order total
            ip_address: IP address
        """
        changes = {
            'customer_id': str(customer_id),
            'total_amount': total_amount,
            'status': 'pending'
        }
        
        return AuditLogger.log_action(
            user_id=user_id,
            action=AuditLogger.ACTION_ORDER_CREATED,
            entity_type='Order',
            entity_id=order_id,
            changes=changes,
            severity=AuditLogger.SEVERITY_INFO,
            ip_address=ip_address,
            details=f"Order created: {order_id}"
        )
    
    @staticmethod
    def log_order_completion(
        user_id: str = None,
        order_id: str = None,
        payment_id: str = None,
        ip_address: str = None
    ):
        """
        Log order completion
        
        Args:
            user_id: User ID
            order_id: Order ID
            payment_id: Payment ID
            ip_address: IP address
        """
        changes = {
            'status': 'completed',
            'payment_id': payment_id
        }
        
        return AuditLogger.log_action(
            user_id=user_id,
            action=AuditLogger.ACTION_ORDER_COMPLETED,
            entity_type='Order',
            entity_id=order_id,
            changes=changes,
            severity=AuditLogger.SEVERITY_INFO,
            ip_address=ip_address,
            details=f"Order completed: {order_id}"
        )
    
    @staticmethod
    def log_refund(
        user_id: str = None,
        order_id: str = None,
        refund_amount: float = None,
        reason: str = None,
        ip_address: str = None
    ):
        """
        Log refund action
        
        Args:
            user_id: User ID
            order_id: Order ID
            refund_amount: Amount refunded
            reason: Refund reason
            ip_address: IP address
        """
        changes = {
            'refund_amount': refund_amount,
            'reason': reason,
            'status': 'refunded'
        }
        
        return AuditLogger.log_action(
            user_id=user_id,
            action=AuditLogger.ACTION_REFUND,
            entity_type='Order',
            entity_id=order_id,
            changes=changes,
            severity=AuditLogger.SEVERITY_WARNING,
            ip_address=ip_address,
            details=f"Order refunded: {order_id} - Reason: {reason}"
        )
    
    @staticmethod
    def log_inventory_adjustment(
        user_id: str = None,
        product_id: str = None,
        adjustment_quantity: int = None,
        reason: str = None,
        ip_address: str = None
    ):
        """
        Log inventory adjustment
        
        Args:
            user_id: User ID
            product_id: Product ID
            adjustment_quantity: Quantity adjusted
            reason: Reason for adjustment
            ip_address: IP address
        """
        changes = {
            'adjustment_quantity': adjustment_quantity,
            'reason': reason
        }
        
        return AuditLogger.log_action(
            user_id=user_id,
            action=AuditLogger.ACTION_INVENTORY_ADJUSTED,
            entity_type='Inventory',
            entity_id=product_id,
            changes=changes,
            severity=AuditLogger.SEVERITY_WARNING,
            ip_address=ip_address,
            details=f"Inventory adjusted: {product_id} by {adjustment_quantity}"
        )
    
    @staticmethod
    def log_login(user_id: str = None, ip_address: str = None):
        """
        Log user login
        
        Args:
            user_id: User ID
            ip_address: IP address
        """
        return AuditLogger.log_action(
            user_id=user_id,
            action=AuditLogger.ACTION_LOGIN,
            entity_type='User',
            entity_id=user_id,
            severity=AuditLogger.SEVERITY_INFO,
            ip_address=ip_address,
            details=f"User login: {user_id}"
        )
    
    @staticmethod
    def log_logout(user_id: str = None, ip_address: str = None):
        """
        Log user logout
        
        Args:
            user_id: User ID
            ip_address: IP address
        """
        return AuditLogger.log_action(
            user_id=user_id,
            action=AuditLogger.ACTION_LOGOUT,
            entity_type='User',
            entity_id=user_id,
            severity=AuditLogger.SEVERITY_INFO,
            ip_address=ip_address,
            details=f"User logout: {user_id}"
        )
    
    @staticmethod
    def get_user_audit_trail(user_id: str, days: int = 30):
        """
        Get audit trail for a user
        
        Args:
            user_id: User ID
            days: Number of days to look back
            
        Returns:
            QuerySet of audit logs
        """
        from apps.audit.models import AuditLog
        from datetime import timedelta
        
        start_date = timezone.now() - timedelta(days=days)
        
        return AuditLog.objects.filter(
            user_id=user_id,
            timestamp__gte=start_date
        ).order_by('-timestamp')
    
    @staticmethod
    def get_entity_audit_trail(entity_type: str, entity_id: str):
        """
        Get complete audit trail for an entity
        
        Args:
            entity_type: Type of entity
            entity_id: Entity ID
            
        Returns:
            QuerySet of audit logs
        """
        from apps.audit.models import AuditLog
        
        return AuditLog.objects.filter(
            entity_type=entity_type,
            entity_id=str(entity_id)
        ).order_by('-timestamp')
