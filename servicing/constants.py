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