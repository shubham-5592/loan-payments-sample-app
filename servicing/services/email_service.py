"""
Email notification service for loan servicing.

Handles sending email notifications to related parties with:
- Template rendering
- Retry logic
- Error tracking
- Delivery audit
"""

from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
import logging
import time
from ..constants import company_name

logger = logging.getLogger(__name__)

MAX_RETRIES = 3  # Maximum number of send attempts
RETRY_DELAY_SECONDS = 5  # Delay between retries in seconds


def send_payment_completed_email(payment_request):
    """
    Send email notification when payment completes.
    
    Args:
        payment_request: PaymentRequest instance
        related_party: RelatedParty instance to notify
    
    Returns:
        dict: {
            'success': bool,
            'message': str,
            'attempt_count': int,
            'error': str or None
        }
    """
    
    # Validate email address
    related_party = payment_request.loan.contact
    if not related_party.email:
        error = f"Related party {related_party.id} has no email address"
        # logger.warning(error)
        return {
            'success': False,
            'message': error,
            'attempt_count': 0,
            'error': error
        }
    
    try:
        validate_email(related_party.email)
    except ValidationError as e:
        error = f"Invalid email {related_party.email}: {str(e)}"
        logger.error(error)
        return {
            'success': False,
            'message': error,
            'attempt_count': 0,
            'error': error
        }
    
    # Email context preparation
    context = {
        'related_party_name': f"{related_party.first_name} {related_party.last_name}",
        'loan_number': payment_request.loan.loan_number,
        'payment_amount': f"{payment_request.payment_amount:.2f}",
        'payment_date': timezone.now().strftime('%B %d, %Y'),
        'company_name': company_name,
        'support_email': settings.SUPPORT_EMAIL,
    }
    
    # getting the templates for email
    try:
        text_content = render_to_string(
            'servicing/emails/payment_succesfull.txt',
            context
        )
    except Exception as e:
        error = f"Template rendering error: {str(e)}"
        logger.error(error)
        return {
            'success': False,
            'message': error,
            'attempt_count': 0,
            'error': error
        }
    
    # Prepare email
    subject = f"Payment Confirmation - Loan {payment_request.loan.loan_number}"
    from_email = settings.DEFAULT_FROM_EMAIL
    to_email = [related_party.email]
    
    # Attempt to send with retries
    attempt_count = 0
    last_error = None
    
    for attempt in range(1, MAX_RETRIES + 1):
        attempt_count = attempt
        try:
            send_mail(
                subject=subject,
                message=text_content,
                from_email=from_email,
                recipient_list=to_email,
                fail_silently=False,
            )
            logger.info(
                f"Payment completed email sent to {related_party.email} "
                f"for PaymentRequest {payment_request.id} (attempt {attempt})"
            )
            return {
                'success': True,
                'message': 'Email sent successfully',
                'attempt_count': attempt_count,
                'error': None
            }
        
        except Exception as e:
            last_error = str(e)
            logger.warning(
                f"Email send attempt {attempt}/{MAX_RETRIES} failed: {last_error}"
            )
            
            # Wait before retry
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY_SECONDS)
    
    # All retries exhausted
    error = f"Email send failed after {MAX_RETRIES} attempts: {last_error}"
    logger.error(error)
    return {
        'success': False,
        'message': error,
        'attempt_count': attempt_count,
        'error': last_error
    }
