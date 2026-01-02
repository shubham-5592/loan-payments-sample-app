from django.contrib import admin
from .models import (
    RelatedParty,
    Loan, 
    PaymentRequest, 
    PaymentHistory,
    WebhookRequest,
    EmailNotification
    )

@admin.register(RelatedParty)
class RelatedPartyAdmin(admin.ModelAdmin):
    list_display = ('first_name', 'last_name', 'email', 'phone', 'user')
    search_fields = ('first_name', 'last_name', 'email', 'phone')
    list_filter = ('user',)

@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ('loan_number', 'approved_amount', 'disbursed_amount', 'outstanding_amount', 'loan_payment_amount', 'payment_due_date', 'contact')
    search_fields = ('loan_number',)
    list_filter = ('contact',)

@admin.register(PaymentRequest)
class PaymentRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'loan', 'payment_amount', 'status', 'payment_frequency', 'created', 'request_raised_by')
    search_fields = ('id', 'loan__loan_number')
    list_filter = ('status', 'payment_frequency', 'loan', 'request_raised_by')

@admin.register(PaymentHistory)
class PaymentHistoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'loan', 'payment_amount', 'processed_at', 'payment_request')
    search_fields = ('id', 'loan__loan_number')
    list_filter = ('loan', 'payment_request')


@admin.register(WebhookRequest)
class WebhookRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'received_at', 'idempotency_key', 'processed')
    search_fields = ('id', 'idempotency_key')
    list_filter = ('processed',)

@admin.register(EmailNotification)
class EmailNotificationAdmin(admin.ModelAdmin):
    list_display = ('id', 'to_email', 'subject', 'sent_at', 'status')
    search_fields = ('to_email', 'subject')
    list_filter = ('status',)
