"""
Django signals for automatic email notifications.

Automatically sends emails when payment events occur.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver
from django.db import transaction
from .models import PaymentHistory, EmailNotification
from .utils.email_utils import send_payment_completed_email
from .constants import PaymentStatus
import logging


logger = logging.getLogger(__name__)


@receiver(post_save, sender=PaymentHistory)
def notify_on_payment_completed(sender, instance, created, **kwargs):
    """
    Send email notification when PaymentHistory completes.
    Args:
        sender: The model class.
        instance: The actual instance being saved.
        created: Boolean; True if a new record was created.
    """
    
    payment_history = instance
    payment_request = payment_history.payment_request
    # Skip if status is not completed
    if payment_request.status != PaymentStatus.COMPLETED:
        return
    
    related_party = payment_request.loan.contact
    
    if not related_party or not related_party.email:
        logger.warning(
            f"Cannot send email: Related party for loan {payment_request.loan.id} "
            f"has no email address"
        )
        return
    
    # Check if we've already sent this notification
    existing_notification = EmailNotification.objects.filter(
        payment_request=payment_request,
        recipient_email=related_party.email,
        status=EmailNotification.NotificationStatus.SENT
    ).first()
    
    if existing_notification:
        logger.info(
            f"Payment completion email already sent for {payment_request.id} "
            f"to {related_party.email}; skipping duplicate"
        )
        return
    
    # Create or update email notification record
    notification, created = EmailNotification.objects.get_or_create(
        payment_request=payment_request,
        notification_type=EmailNotification.NotificationType.PAYMENT_COMPLETED,
        recipient_email=related_party.email,
        defaults={
            'related_party': related_party,
            'subject': f"Payment Confirmation - Loan {payment_request.loan.loan_number}",
            'status': EmailNotification.NotificationStatus.PENDING,
        }
    )
    
    
    # Send email after transaction commit
    result = transaction.on_commit(
        lambda: send_payment_completed_email(payment_request, related_party)
    )    
    
    # Update notification record with result
    if result['success']:
        notification.mark_sent()
        logger.info(
            f"Payment completion email sent for PaymentRequest {payment_request.id} "
            f"to {related_party.email}"
        )
    else:
        notification.mark_failed(
            error_msg=result['error'] or result['message'],
            attempt_count=result['attempt_count']
        )
        logger.error(
            f"Failed to send payment completion email for PaymentRequest "
            f"{payment_request.id}: {result['message']}"
        )