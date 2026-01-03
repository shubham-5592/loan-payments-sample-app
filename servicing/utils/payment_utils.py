from django.core.exceptions import ValidationError
from ..models import PaymentRequest, PaymentHistory
from ..constants import StatusChoices
from django.utils.timezone import now
from .webhook_utils import record_webhook_processed
from .audit_utils import audit_log
from ..constants import AuditEventType


def process_payment(idempotency_key, payment_request_id, loan_id, payload):
    """
    Process the payment webhook to update PaymentRequest status.
    Args:
        loan_id: ID of the loan
        payload: Webhook payload (dict)
    Returns:
        PaymentRequest: Updated PaymentRequest instance
    """
    
    payload_status = payload.get('status')
    if not payload_status:
        raise ValueError('Missing status.')
    status_changed_at = payload.get('status_changed_at', now())
    try:
        # added select for update as we need to update only status and status_changed_at fields
        payment_request = PaymentRequest.objects.select_for_update().get(
            id=payment_request_id,
            loan_id=loan_id,
        )
    except ValidationError:
        raise ValueError('Invalid PaymentRequest ID format.')
    except PaymentRequest.DoesNotExist:
        raise ValueError('PaymentRequest not found')
    
    # Only allow update if not already completed/cancelled
    if payment_request.status in [
        StatusChoices.COMPLETED,
        StatusChoices.CANCELLED,
    ]:
        raise ValueError('PaymentRequest already processed.')

    # Removed multiple save points, updating fields in a single save call
    if payload_status == StatusChoices.COMPLETED:
        payment_request.status = StatusChoices.COMPLETED
        payment_request.status_changed_at = status_changed_at
        payment_request.save(update_fields=['status', 'status_changed_at'])

        PaymentHistory.objects.create(
            payment_amount=payment_request.payment_amount,
            payment_request=payment_request,
            loan=payment_request.loan,
        )
        record_webhook_processed(idempotency_key, loan_id, payment_request_id)
        payment_request
    else:
        payment_request.status = StatusChoices.PROCESSING
        payment_request.status_changed_at = status_changed_at
        payment_request.save(update_fields=['status', 'status_changed_at'])
    
    return payment_request

