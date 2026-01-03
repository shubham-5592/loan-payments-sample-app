from django.db import models
from django.conf import settings
from django.utils.timezone import now
from django.forms.models import model_to_dict
import uuid
from .constants import (
    PaymentFrequencyChoices,
    StatusChoices,
    PaymentModeChoices,
    PaymentImplementationChoices,
    NotificationStatusChoices,
    AuditEventType)


class ModelToDictMixin:
    def to_dict(self, fields=None, exclude=None):
        """
        Convert model instance to dict.
        
        Args:
            fields (list): Optional list of fields to include
            exclude (list): Optional list of fields to exclude
        
        Returns:
            dict
        """
        return model_to_dict(
            self,
            fields=fields,
            exclude=exclude,
        )


class RelatedParty(ModelToDictMixin, models.Model):
    """Model representing a related party associated with a user"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    email = models.EmailField(blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='related_parties',
        blank=True,
        null=True
    )
    
    # Audit trail timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name_plural = 'Related Parties'
        ordering = ['last_name', 'first_name']
    
    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Loan(ModelToDictMixin, models.Model):
    """Model representing a loan"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    loan_number = models.CharField(max_length=50, unique=True)
    approved_amount = models.DecimalField(max_digits=12, decimal_places=2)
    disbursed_amount = models.DecimalField(max_digits=12, decimal_places=2)
    outstanding_amount = models.DecimalField(max_digits=12, decimal_places=2)
    loan_payment_amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_due_date = models.DateField(blank=True, null=True)
    contact = models.ForeignKey(
        RelatedParty,
        on_delete=models.CASCADE,
        related_name='loans'
    )
    
    # Audit trail timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-payment_due_date']
    
    def __str__(self):
        return f"Loan {self.loan_number}"


class PaymentRequest(ModelToDictMixin, models.Model):
    """Model representing a payment request for a loan"""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment_implementation = models.CharField(
        max_length=20,
        choices=PaymentImplementationChoices.choices,
        default=PaymentImplementationChoices.STRIPE
    )
    payment_mode = models.CharField(
        max_length=20,
        choices=PaymentModeChoices.choices,
        default=PaymentModeChoices.ACH
    )
    payment_amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.INITIATED
    )
    # Added default to now for easier tracking of status changes
    status_changed_at = models.DateTimeField(blank=True, null=True, default=now)
    payment_frequency = models.CharField(
        max_length=20,
        choices=PaymentFrequencyChoices.choices
    )
    loan = models.ForeignKey(
        Loan,
        on_delete=models.CASCADE,
        related_name='payment_requests'
    )
    payment_date = models.DateField(blank=True, null=True)
    next_payment_date = models.DateField(blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    # Audit trail timestamp
    updated = models.DateTimeField(auto_now=True)
    request_raised_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='payment_requests'
    )
    
    class Meta:
        ordering = ['-created']
    
    def __str__(self):
        return f"Payment Request {self.id} - {self.loan.loan_number}"


class PaymentHistory(ModelToDictMixin, models.Model):
    """Model representing payment history for a loan"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment_amount = models.DecimalField(max_digits=12, decimal_places=2)
    processed_at = models.DateTimeField(auto_now_add=True)
    payment_request = models.ForeignKey(
        PaymentRequest,
        on_delete=models.CASCADE,
        related_name='payment_histories'
    )
    loan = models.ForeignKey(
        Loan,
        on_delete=models.CASCADE,
        related_name='payment_histories'
    )
    
    class Meta:
        verbose_name_plural = 'Payment Histories'
        ordering = ['-processed_at']
    
    def __str__(self):
        return f"Payment {self.id} - {self.loan.loan_number}"


class WebhookRequest(models.Model):
    """Model to track processed webhook requests to ensure idempotency."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request_key = models.CharField(max_length=255, unique=True, db_index=True)
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name='webhook_requests')
    payment_request = models.ForeignKey(PaymentRequest, on_delete=models.CASCADE, related_name='webhook_requests')
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-processed_at']



class EmailNotification(models.Model):
    """
    Tracks email notifications sent to related parties. Includes type, status, recipient,
    content, and retry information.
    """
    
    # Unique identifier
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    
    payment_request = models.ForeignKey(
        'PaymentRequest',
        on_delete=models.CASCADE,
        related_name='email_notifications'
    )
    
    # Email details
    recipient_email = models.EmailField()  # We have stored email in RelatedParty, but storing here in case the user goes and changes email id later.
    subject = models.CharField(max_length=255)
    email_body_text = models.TextField(blank=True)
    
    # Status tracking
    status = models.CharField(
        max_length=20,
        choices=NotificationStatusChoices.choices,
        default=NotificationStatusChoices.PENDING,
        db_index=True
    )
    error_message = models.TextField(blank=True)
    
    # Retry tracking
    attempt_count = models.PositiveIntegerField(default=0)
    last_attempted_at = models.DateTimeField(null=True, blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    # Audit trail timestamps
    updated_at = models.DateTimeField(auto_now=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def mark_sent(self):
        """Mark email as successfully sent."""
        self.status = NotificationStatusChoices.SENT
        self.sent_at = now()
        self.save(update_fields=['status', 'sent_at'])
    
    def mark_failed(self, error_msg):
        """Mark email as failed with error details."""
        self.status = NotificationStatusChoices.FAILED
        self.error_message = error_msg
        self.attempt_count += 1
        self.last_attempted_at = now()
        self.save(update_fields=[
            'status',
            'error_message',
            'attempt_count',
            'last_attempted_at',
        ])

    def mark_bounced(self, error_msg):
        """Mark email as bounced with error details."""
        self.status = NotificationStatusChoices.BOUNCED
        self.error_message = error_msg
        self.attempt_count += 1
        self.last_attempted_at = now()
        self.save(update_fields=[
            'status',
            'error_message',
            'attempt_count',
            'last_attempted_at',
        ])


class AuditLog(models.Model):
    """
    Audit log entry for tracking system events.
    
    Records who did what, when, and on which object.
    """
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    
    # Event metadata
    event_type = models.CharField(max_length=50, choices=AuditEventType.choices, db_index=True)
    
    # Who performed the action
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        blank=True, related_name='audit_logs')
    user_ip = models.GenericIPAddressField(null=True, blank=True)
    
    # What entity was affected
    entity_type = models.CharField(max_length=50)  # 'RelatedParty', 'Loan', etc.
    entity_id = models.UUIDField(db_index=True)  # ID of affected entity
    
    # State changes
    old_values = models.JSONField(null=True, blank=True)  # Previous state
    new_values = models.JSONField(null=True, blank=True)  # New state
    changed_fields = models.JSONField(null=True, blank=True)  # Which fields changed
    
    # Additional context
    description = models.TextField(blank=True)  # Human-readable summary
    details = models.JSONField(null=True, blank=True)  # Additional data
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event_type', 'created_at']),
            models.Index(fields=['entity_type', 'entity_id']),
            models.Index(fields=['user', 'created_at']),
        ]
    
    def __str__(self):
        return f"{self.event_type} on {self.entity_type}#{self.entity_id} by {self.user or 'system'}"

