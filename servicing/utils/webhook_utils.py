import hmac
import hashlib
import time
from django.conf import settings
from django.utils.crypto import constant_time_compare
from django.utils.timezone import now
from ..models import WebhookRequest, PaymentRequest, PaymentHistory
from ..constants import StatusChoices
import json
from rest_framework.status import HTTP_400_BAD_REQUEST, HTTP_401_UNAUTHORIZED, HTTP_500_INTERNAL_SERVER_ERROR
from .audit_utils import audit_log
from ..constants import AuditEventType
import logging
logger = logging.getLogger(__name__)


WEBHOOK_TOLERANCE_SECONDS = 120  # 2 minutes

# Custom exception for webhook authentication errors | future scope
class WebhookAuthenticationError(Exception):
    def __init__(self, message, status_code=HTTP_400_BAD_REQUEST):
        super().__init__(message)
        self.status_code = status_code

def verify_signature(timestamp, raw_body, signature, loan_id, ip_addr):
    """
    Check if HMAC-SHA256 signature of webhook payload.
    Args:
        timestamp: X-Webhook-Timestamp header value
        raw_body: Raw request body (bytes)
        signature_header: X-Webhook-Signature header value
        loan_id: ID of the loan
        ip_addr: IP address of the request origin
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
        audit_log(
            event_type=AuditEventType.WEBHOOK_SIGNATURE_INVALID,
            entity_type='Loan',
            entity_id=loan_id,
            description=f"Invalid signature format. Verification failed for loan {loan_id}",
            user_ip=ip_addr
        )
        raise WebhookAuthenticationError('Invalid signature format', status_code=HTTP_400_BAD_REQUEST)

    received_signature = signature.split('=', 1)[1]

    if not constant_time_compare(received_signature, expected_signature):
        audit_log(
            event_type=AuditEventType.WEBHOOK_SIGNATURE_INVALID,
            entity_type='Loan',
            entity_id=loan_id,
            description=f"Invalid webhook signature. Verification failed for loan {loan_id}",
            user_ip=ip_addr
        )
        raise WebhookAuthenticationError('Invalid webhook signature', status_code=HTTP_401_UNAUTHORIZED)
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
    
    audit_log(
        event_type=AuditEventType.WEBHOOK_PROCESSED,
        entity_type='PaymentRequest',
        entity_id=str(payment_request_id),
        description=f"PaymentRequest {payment_request_id} marked as COMPLETED via webhook.",
    )
    return WebhookRequest.objects.create(
        request_key=key,
        loan_id=loan_id,
        payment_request_id=payment_request_id
    )


def verify_timestamp(timestamp, loan_id, ip_addr):
    """Verify that the timestamp is int and is within the allowed tolerance.
    Args:
        timestamp: X-Webhook-Timestamp header value
        loan_id: ID of the loan
        ip_addr: IP address of the request origin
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
        audit_log(
            event_type=AuditEventType.WEBHOOK_SIGNATURE_INVALID,
            entity_type='Loan',
            entity_id=loan_id,
            description=f"Webhook signature verification failed for loan {loan_id}",
            user_ip=ip_addr
        )
        raise WebhookAuthenticationError('Webhook timestamp outside tolerance', status_code=HTTP_400_BAD_REQUEST)
    return


def validate_auth(*args, request, loan_id, ip_addr):
    """
    Validate webhook request authenticity and idempotency.
    Args:
        request: DRF Request object
        loan_id: ID of the loan
        ip_addr: IP address of the request origin
    Returns:
        tuple: (is_duplicate: bool, idempotency_key: str, payment_request_id: str)

    """
    
    # Industrial standard headers for webhook verification - a timestamp and a signature.
    timestamp = request.headers.get('X-Webhook-Timestamp')
    signature = request.headers.get('X-Webhook-Signature')
    payload = request.body
    raw_body = payload.decode('utf-8')

    if not timestamp or not signature:
        logger.error('Missing webhook headers')
        audit_log(
            event_type=AuditEventType.WEBHOOK_FAILED,
            entity_type='Loan',
            entity_id=loan_id,
            description=f"Invalid JSON payload. Verification failed for loan {loan_id}",
            user_ip=ip_addr
        )
        raise WebhookAuthenticationError('Missing webhook headers')

    verify_timestamp(timestamp, loan_id, ip_addr)
    if not verify_signature(timestamp, raw_body, signature, loan_id, ip_addr):
        raise WebhookAuthenticationError('Invalid webhook signature', status_code=HTTP_401_UNAUTHORIZED)
    
    # 2. Check idempotency
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        logger.error('Invalid JSON payload.')
        audit_log(
            event_type=AuditEventType.WEBHOOK_FAILED,
            entity_type='Loan',
            entity_id=loan_id,
            description=f"Invalid JSON payload. Verification failed for loan {loan_id}",
            user_ip=ip_addr
        )
        raise WebhookAuthenticationError('Invalid JSON payload.', status_code=HTTP_400_BAD_REQUEST)
    
    idempotency_key = data.get('idempotency_key')
    payment_request_id = data.get('payment_request_id')
    
    if not idempotency_key or not payment_request_id:
        logger.warning(f"Missing idempotency_key or payment_request_id for loan {loan_id}")
        
        audit_log(
            event_type=AuditEventType.WEBHOOK_FAILED,
            entity_type='Loan',
            entity_id=loan_id,
            description=f"Missing idempotency_key or payment_request_id. Verification failed for loan {loan_id}",
            user_ip=ip_addr
        )
        raise WebhookAuthenticationError('Missing idempotency_key or payment_request_id.', status_code=HTTP_400_BAD_REQUEST)
    
    is_duplicate = check_duplicate(idempotency_key)
    if is_duplicate:
        logger.info(f"Duplicate webhook detected for loan {loan_id} with idempotency_key {idempotency_key}")
        audit_log(
            event_type=AuditEventType.WEBHOOK_DUPLICATE,
            entity_type='Loan',
            entity_id=loan_id,
            description=f"Duplicate webhook detected for loan {loan_id} with idempotency_key {idempotency_key}. Ignoring processing for loan {loan_id}",
            user_ip=ip_addr
        )
    return is_duplicate, idempotency_key, payment_request_id

