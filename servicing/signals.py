"""
Django signals for automatic email notifications.

Automatically sends emails when payment events occur.
"""

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.db import transaction
from .models import PaymentHistory, EmailNotification
from .utils.email_utils import send_payment_completed_email
from .constants import StatusChoices, AuditEventType
import logging
from django.forms.models import model_to_dict

from .models import RelatedParty, Loan, PaymentRequest, PaymentHistory
from .utils.audit_utils import audit_log, get_model_diff, cache_old_instance
import logging

logger = logging.getLogger(__name__)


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
    
    if created:
        transaction.on_commit(
            lambda: audit_log(
                event_type=AuditEventType.PAYMENT_COMPLETED,
                entity_type='PaymentHistory',
                entity_id=instance.id,
                new_values={
                    'payment_amount': str(instance.payment_amount),
                    'loan_id': str(instance.loan.id),
                    'payment_request_id': str(instance.payment_request.id),
                },
                description=f"Payment completed: ${instance.payment_amount} for loan {instance.loan.loan_number}"
            )
        )
        logger.info(f"AuditLog: Payment {instance.id} completed for ${instance.payment_amount}")

    payment_history = instance
    payment_request = payment_history.payment_request
    # Skip if status is not completed
    if payment_request.status != StatusChoices.COMPLETED:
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


@receiver(pre_save, sender=RelatedParty)
def cache_old_related_party(sender, instance, **kwargs):
    cache_old_instance(sender=sender, instance=instance)


@receiver(post_save, sender=RelatedParty)
def log_related_party_changes(sender, instance, created, **kwargs):
    """Log RelatedParty creation or update."""
    fields = ['first_name', 'last_name', 'email', 'phone']
    if created:
        transaction.on_commit(
            lambda: audit_log(
                event_type=AuditEventType.RELATED_PARTY_CREATED.name,
                user=instance.user,
                entity_type='RelatedParty',
                entity_id=instance.id,
                new_values= instance.to_dict(fields=fields),
                description=f"Created related party: {instance}"
            )
        )
        logger.info(f"AuditLog: RelatedParty {instance.id} created")
        return
    
    old = getattr(instance, '_old_instance', None)
    if not old:
        return

    old_vals, new_vals, changed = get_model_diff(old, instance, fields)

    if not changed:
        return  # No-op update

    transaction.on_commit(
        lambda: audit_log(
            event_type=AuditEventType.RELATED_PARTY_UPDATED.name,
            user=instance.user,
            entity_type='RelatedParty',
            entity_id=instance.id,
            old_values=old_vals,
            new_values=new_vals,
            changed_fields=changed,
            description=f"Updated related party: {instance}"
        )
    )

    logger.info(f"AuditLog: RelatedParty {instance.id} updated fields {changed}")
    return

@receiver(pre_save, sender=Loan)
def cache_old_loan(sender, instance, **kwargs):
    cache_old_instance(sender=sender, instance=instance)


@receiver(post_save, sender=Loan)
def log_loan_changes(sender, instance, created, **kwargs):
    """Log Loan creation or update."""
    fields = [
        'approved_amount',
        'disbursed_amount',
        'outstanding_amount',
        'loan_payment_amount',
        'payment_due_date',
    ]
    if created:
        transaction.on_commit(
            lambda: audit_log(
                event_type=AuditEventType.RELATED_PARTY_CREATED.name,
                user=instance.user,
                entity_type='Loan',
                entity_id=instance.id,
                new_values= instance.to_dict(fields=fields),
                description=f"Created loan: {instance.loan_number}"
            )
        )
        logger.info(f"AuditLog: Loan {instance.id} created")
        return
    
    old = getattr(instance, '_old_instance', None)
    if not old:
        return

    old_vals, new_vals, changed = get_model_diff(old, instance, fields)

    if not changed:
        return  # No-op update

    transaction.on_commit(
        lambda: audit_log(
            event_type=AuditEventType.LOAN_UPDATED.name,
            user=instance.user,
            entity_type='Loan',
            entity_id=instance.id,
            old_values=old_vals,
            new_values=new_vals,
            changed_fields=changed,
            description=f"Updated Loan: {instance.loan_number}"
        )
    )
    
    logger.info(f"AuditLog: RelatedParty {instance.id} updated fields {changed}")
    return


@receiver(post_save, sender=PaymentRequest)
def log_payment_request_changes(sender, instance, created, **kwargs):
    """Log PaymentRequest creation or status changes."""
    fields = [
        'payment_amount',
        'status',
        'payment_frequency',
        ]
    if created:
        transaction.on_commit(
            lambda: audit_log(
                event_type=AuditEventType.PAYMENT_REQUEST_CREATED,
                user=instance.request_raised_by,
                entity_type='PaymentRequest',
                entity_id=instance.id,
                new_values=instance.to_dict(fields=fields),
                description=f"Created payment request {instance.id} for loan {instance.loan.loan_number}"
            )
        )
        logger.info(f"AuditLog: PaymentRequest {instance.id} created")


    old = getattr(instance, '_old_instance', None)
    if not old:
        return

    old_vals, new_vals, changed = get_model_diff(old, instance, fields)

    if not changed:
        return  # No-op update
    
    if old_vals['status'] != new_vals['status']:
        transaction.on_commit(
            lambda: audit_log(
                event_type=AuditEventType.PAYMENT_REQUEST_STATUS_CHANGED,
                user=instance.request_raised_by,
                entity_type='PaymentRequest',
                entity_id=instance.id,
                old_values=old_vals,
                new_values=new_vals,
                changed_fields=changed,
                description=(
                    f"PaymentRequest {instance.id} status changed from "
                    f"{old_vals['status']} to {new_vals['status']}"
                )
            )
        )
        logger.info(
            f"AuditLog: PaymentRequest {instance.id} status changed "
            f"from {old_vals['status']} to {new_vals['status']}"
        )

    return
