from django.contrib import admin
from .models import (
    RelatedParty,
    Loan, 
    PaymentRequest, 
    PaymentHistory,
    WebhookRequest,
    EmailNotification,
    AuditLog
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
    list_display = ('id', 'processed_at', 'request_key', 'payment_request_id', 'loan_id')
    search_fields = ('id', 'request_key')
    list_filter = ('loan_id',)

@admin.register(EmailNotification)
class EmailNotificationAdmin(admin.ModelAdmin):
    list_display = ('id', 'recipient_email', 'subject', 'sent_at', 'status')
    search_fields = ('recipient_email', 'subject')
    list_filter = ('status',)

@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Admin interface for viewing audit logs."""
    
    list_display = [
        'entity_type',
        'user',
        'created_at',
        'description'
    ]
    list_filter = ['event_type', 'created_at', 'entity_type']
    search_fields = ['entity_id', 'user__username', 'description']
    readonly_fields = [
        'id',
        'event_type',
        'user',
        'entity_type',
        'entity_id',
        'changed_fields',
        'description',
        'created_at',
        'user_ip'
    ]
    date_hierarchy = 'created_at'