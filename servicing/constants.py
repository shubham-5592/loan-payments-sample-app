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