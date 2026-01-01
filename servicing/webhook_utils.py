import hmac
import hashlib
import time
from django.conf import settings
from django.utils.crypto import constant_time_compare
from django.utils.timezone import now
from .models import WebhookRequest, PaymentRequest, PaymentHistory
from .constants import StatusChoices
import json
from rest_framework.status import HTTP_400_BAD_REQUEST, HTTP_401_UNAUTHORIZED, HTTP_500_INTERNAL_SERVER_ERROR


WEBHOOK_TOLERANCE_SECONDS = 120  # 2 minutes

# Custom exception for webhook authentication errors | future scope
class WebhookAuthenticationError(Exception):
    def __init__(self, message, status_code=HTTP_400_BAD_REQUEST):
        super().__init__(message)
        self.status_code = status_code

def verify_signature(timestamp, raw_body, signature):
    """
    Check if HMAC-SHA256 signature of webhook payload.
    Args:
        timestamp: X-Webhook-Timestamp header value
        raw_body: Raw request body (bytes)
        signature_header: X-Webhook-Signature header value
    Returns:
        bool: True if signature is valid
    """
    secret = settings.WEBHOOK_SIGNING_SECRET.encode('utf-8')
    if not secret:
        raise WebhookAuthenticationError('Webhook secret not configured', status_code=HTTP_500_INTERNAL_SERVER_ERROR)
    
    signed_payload = f"{timestamp}.{raw_body}".encode('utf-8')

    expected_signature = hmac.new(
        key=secret,
        msg=signed_payload,
        digestmod=hashlib.sha256,
    ).hexdigest()

    # Expected format: v1=<signature>
    if not signature.startswith('v1='):
        raise WebhookAuthenticationError('Invalid signature format', status_code=HTTP_400_BAD_REQUEST)

    received_signature = signature.split('=', 1)[1]

    if not constant_time_compare(received_signature, expected_signature):
        raise WebhookAuthenticationError('Invalid webhook signature', status_code=HTTP_401_UNAUTHORIZED)
    # hmac.compare_digest(expected_signature, signature)
    return True


def check_duplicate(key):
    """
    Check if webhook has already been processed.
    Returns:
        bool: is_duplicate
    """
    try:
        WebhookRequest.objects.get(request_key=key)
        return True
    except WebhookRequest.DoesNotExist:
        return False


def record_webhook_processed(key, loan_id, payment_request_id):
    """Record that a webhook has been processed."""
    return WebhookRequest.objects.create(
        request_key=key,
        loan_id=loan_id,
        payment_request_id=payment_request_id
    )


def verify_timestamp(timestamp):
    """Verify that the timestamp is int and is within the allowed tolerance.
    Args:
        timestamp: X-Webhook-Timestamp header value
    """
    # checking if the timestamp is an integer or not
    try:
        timestamp = int(timestamp)
    except ValueError:
        raise WebhookAuthenticationError('Invalid timestamp', status_code=HTTP_400_BAD_REQUEST)

    # checking if the timpestamp is within the tolerance limit. 
    # This helps us prevent people using the sme old requests to replay to attack us.
    now = int(time.time())
    if abs(now - timestamp) > WEBHOOK_TOLERANCE_SECONDS:
        raise WebhookAuthenticationError('Webhook timestamp outside tolerance', status_code=HTTP_400_BAD_REQUEST)
    return


def validate_auth(*args, request):
    """
    Validate webhook request authenticity and idempotency.
    Args:
        request: DRF Request object
    Returns:
        dict: {
            "is_duplicate": bool,
            "idempotency_key": str,
            "payment_request_id": str,
        }
    """
    
    # Industrial standard headers for webhook verification - a timestamp and a signature.
    timestamp = request.headers.get('X-Webhook-Timestamp')
    signature = request.headers.get('X-Webhook-Signature')
    payload = request.body
    raw_body = payload.decode('utf-8')

    if not timestamp or not signature:
        raise WebhookAuthenticationError('Missing webhook headers')

    verify_timestamp(timestamp)
    if not verify_signature(timestamp, raw_body, signature):
        raise WebhookAuthenticationError('Invalid webhook signature', status_code=HTTP_401_UNAUTHORIZED)
    
    # 2. Check idempotency
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        raise WebhookAuthenticationError('Invalid JSON payload.', status_code=HTTP_400_BAD_REQUEST)
    
    idempotency_key = data.get('idempotency_key')
    payment_request_id = data.get('payment_request_id')
    
    if not idempotency_key or not payment_request_id:
        # logger.warning(f"Missing idempotency_key or payment_request_id for loan {pk}")
        raise WebhookAuthenticationError('Missing idempotency_key or payment_request_id.', status_code=HTTP_400_BAD_REQUEST)
    
    is_duplicate = check_duplicate(idempotency_key)
    return {
        "is_duplicate": is_duplicate,
        "idempotency_key": idempotency_key,
        "payment_request_id": payment_request_id,
    }


def process_payment_webhook(*_, payment_request_id, loan_id, payload):
    """
    Process the payment webhook to update PaymentRequest status.
    Args:
        loan_id: ID of the loan
        payload: Webhook payload (dict)
    Returns:
        PaymentRequest: Updated PaymentRequest instance
    """
    payment_request_id = payload.get('payment_request_id')

    if not payment_request_id:
        raise ValueError('Missing payment_request_id.')
    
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
    except PaymentRequest.DoesNotExist:
        raise ValueError('PaymentRequest not found')
    
    # Only allow update if not already completed/cancelled
    if payment_request.status in [
        StatusChoices.COMPLETED.name,
        StatusChoices.CANCELLED.name,
    ]:
        raise ValueError('PaymentRequest already processed.')

    # Removed multiple save points, updating fields in a single save call
    if payload_status == StatusChoices.COMPLETED.name:
        payment_request.status = StatusChoices.COMPLETED.name
        payment_request.status_changed_at = status_changed_at
        payment_request.save(update_fields=['status', 'status_changed_at'])

        PaymentHistory.objects.create(
            payment_amount=payment_request.payment_amount,
            payment_request=payment_request,
            loan=payment_request.loan,
        )
        record_webhook_processed(payload.get('idempotency_key'), loan_id, payment_request_id)

    else:
        payment_request.status = StatusChoices.PROCESSING.name
        payment_request.status_changed_at = status_changed_at
        payment_request.save(update_fields=['status', 'status_changed_at'])
    
    return payment_request

