from django.db import models

# Separating constants into their own file for better organization

class PaymentFrequencyChoices(models.TextChoices):
    ONE_TIME = ("one_time", "One Time")
    MONTHLY = ("monthly", "Monthly")
    WEEKLY = ("weekly", "Weekly")
    BI_WEEKLY = ("bi-weekly", "Bi-Weekly")


class StatusChoices(models.TextChoices):
    INITIATED = ("initiated", "Initiated")
    PROCESSING = ("processing", "Processing")
    COMPLETED = ("completed", "Completed")
    CANCELLED = ("cancelled", "Cancelled")


class PaymentModeChoices(models.TextChoices):
    ACH = ("ach", "ACH")


class PaymentImplementationChoices(models.TextChoices):
    STRIPE = ("stripe", "Stripe")

class NotificationStatusChoices(models.TextChoices):
    PENDING = ("pending", "Pending")
    SENT = ("sent", "Sent")
    FAILED = ("failed", "Failed")
    BOUNCED = ("bounced", "Bounced")

company_name = "LoanServicing Pvt. Ltd."

class AuditEventType(models.TextChoices):
    """
    Constants for audit event types.
    Used in AuditLog entries to specify the type of event.
    """ 
    RELATED_PARTY_CREATED = ('related_party_created', 'Related Party Created')
    RELATED_PARTY_UPDATED = ('related_party_updated', 'Related Party Updated')
    RELATED_PARTY_DELETED = ('related_party_deleted', 'Related Party Deleted')
    LOAN_CREATED = ('loan_created', 'Loan Created')
    LOAN_UPDATED = ('loan_updated', 'Loan Updated')
    LOAN_DELETED = ('loan_deleted', 'Loan Deleted')
    PAYMENT_REQUEST_CREATED = ('payment_request_created', 'Payment Request Created')
    PAYMENT_REQUEST_STATUS_CHANGED = ('payment_request_status_changed', 'Payment Request Status Changed')
    PAYMENT_REQUEST_CANCELLED = ('payment_request_cancelled', 'Payment Request Cancelled')
    PAYMENT_REQUEST_DELETED = ('payment_request_deleted', 'Payment Request Deleted')
    PAYMENT_COMPLETED = ('payment_completed', 'Payment Completed')
    PAYMENT_HISTORY_CREATED = ('payment_history_created', 'Payment History Created')
    WEBHOOK_RECEIVED = ('webhook_received', 'Webhook Received')
    WEBHOOK_SIGNATURE_INVALID = ('webhook_signature_invalid', 'Webhook Signature Invalid')
    WEBHOOK_PROCESSED = ('webhook_processed', 'Webhook Processed')
    WEBHOOK_FAILED = ('webhook_failed', 'Webhook Failed')
    WEBHOOK_IDEMPOTENT_DUPLICATE = ('webhook_idempotent_duplicate', 'Webhook Idempotent Duplicate')
    WEBHOOK_COMPLETED = ('webhook_completed', 'Webhook Completed')

