"""Unit tests for servicing models."""

import pytest
import uuid
from django.test import TestCase
from django.core.exceptions import ValidationError
from decimal import Decimal
from django.utils import timezone

from servicing.models import RelatedParty, Loan, PaymentRequest, PaymentHistory
from servicing.tests.factoru_utils import (
    UserFactory, RelatedPartyFactory, LoanFactory,
    PaymentRequestFactory, PaymentHistoryFactory
)
from servicing.constants import StatusChoices


@pytest.mark.django_db
class TestRelatedPartyModel(TestCase):
    """Test RelatedParty model validation and behavior."""
    
    def test_create_related_party(self):
        """Test creating a valid RelatedParty."""
        user = UserFactory()
        party = RelatedPartyFactory(user=user)
        
        assert party.first_name is not None
        assert party.user == user
        assert str(party) == f"{party.first_name} {party.last_name}"
    
    def test_related_party_email_blank(self):
        """Test that email can be blank."""
        party = RelatedPartyFactory(email='')
        party.full_clean()  # Should not raise
        assert party.email == ''
    
    def test_related_party_phone_blank(self):
        """Test that phone can be blank."""
        party = RelatedPartyFactory(phone='')
        party.full_clean()
        assert party.phone == ''


@pytest.mark.django_db
class TestLoanModel(TestCase):
    """Test Loan model validation and constraints."""
    
    def test_create_loan_with_contact(self):
        """Test creating a loan with valid contact."""
        contact = RelatedPartyFactory()
        loan = LoanFactory(contact=contact)
        
        assert loan.loan_number is not None
        assert loan.contact == contact
        assert loan.approved_amount > 0
    
    def test_loan_number_uniqueness(self):
        """Test that loan numbers must be unique."""
        loan1 = LoanFactory(loan_number='LOAN-123')
        
        with pytest.raises(Exception):  # IntegrityError
            LoanFactory(loan_number='LOAN-123')
    
    def test_loan_financial_constraints(self):
        """Test that financial fields accept valid Decimal values."""
        loan = LoanFactory(
            approved_amount=Decimal('50000.00'),
            outstanding_amount=Decimal('10000.00')
        )
        loan.full_clean()
        
        assert loan.approved_amount == Decimal('50000.00')
        assert loan.outstanding_amount == Decimal('10000.00')


@pytest.mark.django_db
class TestPaymentRequestModel(TestCase):
    """Test PaymentRequest model validation and status transitions."""
    
    def test_create_payment_request(self):
        """Test creating a valid payment request."""
        pr = PaymentRequestFactory()
        
        assert pr.status == StatusChoices.INITIATED
        assert pr.payment_amount > 0
        assert pr.payment_frequency is not None
    
    def test_payment_request_default_status(self):
        """Test that default status is initiated."""
        loan = LoanFactory()
        user = loan.contact.user
        
        pr = PaymentRequest.objects.create(
            loan=loan,
            payment_amount=Decimal('5000.00'),
            payment_frequency='one_time',
            request_raised_by=user
        )
        
        assert pr.status == StatusChoices.INITIATED
    
    def test_payment_request_can_transition_status(self):
        """Test that status can be updated."""
        pr = PaymentRequestFactory()
        
        pr.status = StatusChoices.PROCESSING
        pr.save()
        
        assert pr.status == StatusChoices.PROCESSING


@pytest.mark.django_db
class TestPaymentHistoryModel(TestCase):
    """Test PaymentHistory model constraints and audit trail."""
    
    def test_create_payment_history(self):
        """Test creating a payment history record."""
        payment_request = PaymentRequestFactory()
        history = PaymentHistoryFactory(payment_request=payment_request)
        
        assert history.payment_amount > 0
        assert history.payment_request == payment_request
        assert history.loan == payment_request.loan
    
    def test_payment_history_has_timestamp(self):
        """Test that payment history records creation timestamp."""
        history = PaymentHistoryFactory()
        
        assert history.processed_at is not None
        assert isinstance(history.processed_at, type(timezone.now()))
    
    def test_payment_history_linked_to_loan(self):
        """Test that history is linked to correct loan."""
        loan = LoanFactory()
        payment_request = PaymentRequestFactory(loan=loan)
        history = PaymentHistoryFactory(payment_request=payment_request)
        
        assert history.loan == loan


# === Additional test coverage for edge cases and constraints ===

@pytest.mark.django_db
class TestRelatedPartyModelExtended(TestCase):
    """Extended tests for RelatedParty edge cases."""
    
    def test_related_party_email_optional(self):
        """Test that email is optional when set to None."""
        party = RelatedPartyFactory(email=None)
        party.full_clean()  # Should not raise
        assert party.email is None
    
    def test_related_party_phone_optional(self):
        """Test that phone is optional when set to None."""
        party = RelatedPartyFactory(phone=None)
        party.full_clean()  # Should not raise
        assert party.phone is None
    
    def test_related_party_user_optional(self):
        """Test that user relationship is optional."""
        party = RelatedPartyFactory(user=None)
        assert party.user is None
        assert str(party) == f"{party.first_name} {party.last_name}"
    
    def test_related_party_ordering(self):
        """Test that related parties are ordered by last_name then first_name."""
        party_a = RelatedPartyFactory(first_name='John', last_name='Smith')
        party_b = RelatedPartyFactory(first_name='Alice', last_name='Brown')
        party_c = RelatedPartyFactory(first_name='Bob', last_name='Brown')
        
        queryset = RelatedParty.objects.filter(
            id__in=[party_a.id, party_b.id, party_c.id]
        )
        ordered = list(queryset)
        
        # Should be: Brown Alice, Brown Bob, Smith John
        assert ordered[0].id == party_b.id  # Brown Alice
        assert ordered[1].id == party_c.id  # Brown Bob
        assert ordered[2].id == party_a.id  # Smith John


@pytest.mark.django_db
class TestLoanModelExtended(TestCase):
    """Extended tests for Loan edge cases."""
    
    def test_loan_ordering_by_payment_due_date(self):
        """Test that loans are ordered by payment_due_date descending."""
        from django.utils import timezone
        from datetime import timedelta
        
        today = timezone.now().date()
        loan_a = LoanFactory(payment_due_date=today + timedelta(days=10))
        loan_b = LoanFactory(payment_due_date=today + timedelta(days=5))
        loan_c = LoanFactory(payment_due_date=today + timedelta(days=15))
        
        queryset = Loan.objects.filter(
            id__in=[loan_a.id, loan_b.id, loan_c.id]
        )
        ordered = list(queryset)
        
        # Should be ordered descending: day 15, day 10, day 5
        assert ordered[0].id == loan_c.id
        assert ordered[1].id == loan_a.id
        assert ordered[2].id == loan_b.id
    
    def test_loan_with_null_payment_due_date(self):
        """Test that loan can have null payment_due_date."""
        loan = LoanFactory(payment_due_date=None)
        loan.full_clean()  # Should not raise
        assert loan.payment_due_date is None
    
    def test_loan_str_representation(self):
        """Test loan string representation."""
        loan = LoanFactory(loan_number='LOAN-999')
        assert str(loan) == 'Loan LOAN-999'
    
    def test_loan_decimal_precision(self):
        """Test that loan decimal fields maintain precision."""
        loan = LoanFactory(
            approved_amount=Decimal('123456.78'),
            disbursed_amount=Decimal('99999.99'),
            outstanding_amount=Decimal('1234.56'),
            loan_payment_amount=Decimal('100.01')
        )
        loan.refresh_from_db()
        
        assert loan.approved_amount == Decimal('123456.78')
        assert loan.disbursed_amount == Decimal('99999.99')
        assert loan.outstanding_amount == Decimal('1234.56')
        assert loan.loan_payment_amount == Decimal('100.01')


@pytest.mark.django_db
class TestPaymentRequestModelExtended(TestCase):
    """Extended tests for PaymentRequest edge cases."""
    
    def test_payment_request_status_choices(self):
        """Test all valid status transitions."""
        pr = PaymentRequestFactory(status=StatusChoices.INITIATED)
        assert pr.status == StatusChoices.INITIATED
        
        pr.status = StatusChoices.PROCESSING
        pr.save()
        assert pr.status == StatusChoices.PROCESSING
        
        pr.status = StatusChoices.COMPLETED
        pr.save()
        assert pr.status == StatusChoices.COMPLETED
    
    def test_payment_request_frequency_choices(self):
        """Test all payment frequency options."""
        from servicing.constants import PaymentFrequencyChoices
        
        for freq_value, _ in PaymentFrequencyChoices.choices:
            pr = PaymentRequestFactory(payment_frequency=freq_value)
            assert pr.payment_frequency == freq_value
    
    def test_payment_request_payment_implementation_choices(self):
        """Test payment implementation options."""
        from servicing.constants import PaymentImplementationChoices
        
        for impl_value, _ in PaymentImplementationChoices.choices:
            pr = PaymentRequestFactory(payment_implementation=impl_value)
            assert pr.payment_implementation == impl_value
    
    def test_payment_request_payment_mode_choices(self):
        """Test payment mode options."""
        from servicing.constants import PaymentModeChoices
        
        for mode_value, _ in PaymentModeChoices.choices:
            pr = PaymentRequestFactory(payment_mode=mode_value)
            assert pr.payment_mode == mode_value
    
    def test_payment_request_status_changed_at_default(self):
        """Test that status_changed_at defaults to now()."""
        from django.utils import timezone as tz
        before = tz.now()
        
        pr = PaymentRequestFactory()
        
        after = tz.now()
        
        assert before <= pr.status_changed_at <= after
    
    def test_payment_request_can_have_null_dates(self):
        """Test that payment_date and next_payment_date can be null."""
        pr = PaymentRequestFactory(
            payment_date=None,
            next_payment_date=None
        )
        pr.full_clean()  # Should not raise
        assert pr.payment_date is None
        assert pr.next_payment_date is None
    
    def test_payment_request_ordering(self):
        """Test that payment requests are ordered by creation descending."""
        loan = LoanFactory()
        user = loan.contact.user
        
        pr1 = PaymentRequestFactory(loan=loan, request_raised_by=user)
        pr2 = PaymentRequestFactory(loan=loan, request_raised_by=user)
        pr3 = PaymentRequestFactory(loan=loan, request_raised_by=user)
        
        queryset = PaymentRequest.objects.filter(loan=loan)
        ordered = list(queryset)
        
        # Should be ordered descending by created: pr3, pr2, pr1
        assert ordered[0].id == pr3.id
        assert ordered[1].id == pr2.id
        assert ordered[2].id == pr1.id


@pytest.mark.django_db
class TestPaymentHistoryModelExtended(TestCase):
    """Extended tests for PaymentHistory edge cases."""
    
    def test_payment_history_ordering_by_processed_at(self):
        """Test that payment histories are ordered by processed_at descending."""
        payment_request = PaymentRequestFactory()
        
        # Create three history records (will have different created times)
        history1 = PaymentHistoryFactory(payment_request=payment_request)
        history2 = PaymentHistoryFactory(payment_request=payment_request)
        history3 = PaymentHistoryFactory(payment_request=payment_request)
        
        queryset = PaymentHistory.objects.filter(payment_request=payment_request)
        ordered = list(queryset)
        
        # Should be ordered descending: history3, history2, history1
        assert ordered[0].id == history3.id
        assert ordered[1].id == history2.id
        assert ordered[2].id == history1.id
    
    def test_payment_history_str_representation(self):
        """Test payment history string representation."""
        loan = LoanFactory(loan_number='LOAN-555')
        history = PaymentHistoryFactory(loan=loan)
        
        expected = f"Payment {history.id} - LOAN-555"
        assert str(history) == expected
    
    def test_payment_history_cascade_delete_with_payment_request(self):
        """Test that payment histories are deleted with payment request."""
        payment_request = PaymentRequestFactory()
        history = PaymentHistoryFactory(payment_request=payment_request)
        
        payment_request_id = payment_request.id
        history_id = history.id
        
        payment_request.delete()
        
        with pytest.raises(PaymentHistory.DoesNotExist):
            PaymentHistory.objects.get(id=history_id)
    
    def test_payment_history_cascade_delete_with_loan(self):
        """Test that payment histories are deleted when loan is deleted."""
        loan = LoanFactory()
        payment_request = PaymentRequestFactory(loan=loan)
        history = PaymentHistoryFactory(payment_request=payment_request, loan=loan)
        
        history_id = history.id
        loan.delete()
        
        with pytest.raises(PaymentHistory.DoesNotExist):
            PaymentHistory.objects.get(id=history_id)


@pytest.mark.django_db
class TestWebhookRequestModel(TestCase):
    """Test WebhookRequest model for idempotency tracking."""
    
    def test_create_webhook_request(self):
        """Test creating a webhook request record."""
        from servicing.models import WebhookRequest
        
        loan = LoanFactory()
        payment_request = PaymentRequestFactory(loan=loan)
        
        webhook = WebhookRequest.objects.create(
            request_key='unique-key-123',
            loan=loan,
            payment_request=payment_request
        )
        
        assert webhook.request_key == 'unique-key-123'
        assert webhook.loan == loan
        assert webhook.payment_request == payment_request
    
    def test_webhook_request_key_unique(self):
        """Test that request_key must be unique."""
        from servicing.models import WebhookRequest
        
        loan = LoanFactory()
        payment_request = PaymentRequestFactory(loan=loan)
        
        WebhookRequest.objects.create(
            request_key='duplicate-key',
            loan=loan,
            payment_request=payment_request
        )
        
        # Attempting to create with same key should raise IntegrityError
        with pytest.raises(Exception):
            WebhookRequest.objects.create(
                request_key='duplicate-key',
                loan=loan,
                payment_request=payment_request
            )
    
    def test_webhook_request_ordering(self):
        """Test that webhook requests are ordered by processed_at descending."""
        from servicing.models import WebhookRequest
        
        loan = LoanFactory()
        payment_request = PaymentRequestFactory(loan=loan)
        
        webhook1 = WebhookRequest.objects.create(
            request_key='key-1',
            loan=loan,
            payment_request=payment_request
        )
        webhook2 = WebhookRequest.objects.create(
            request_key='key-2',
            loan=loan,
            payment_request=payment_request
        )
        webhook3 = WebhookRequest.objects.create(
            request_key='key-3',
            loan=loan,
            payment_request=payment_request
        )
        
        queryset = WebhookRequest.objects.filter(loan=loan)
        ordered = list(queryset)
        
        # Should be ordered descending: webhook3, webhook2, webhook1
        assert ordered[0].id == webhook3.id
        assert ordered[1].id == webhook2.id
        assert ordered[2].id == webhook1.id


@pytest.mark.django_db
class TestEmailNotificationModel(TestCase):
    """Test EmailNotification model for email tracking."""
    
    def test_create_email_notification(self):
        """Test creating an email notification record."""
        from servicing.models import EmailNotification
        
        payment_request = PaymentRequestFactory()
        notification = EmailNotification.objects.create(
            payment_request=payment_request,
            recipient_email='user@example.com',
            subject='Test Subject',
            email_body_text='Test body'
        )
        
        assert notification.payment_request == payment_request
        assert notification.recipient_email == 'user@example.com'
        assert notification.status == 'pending'
    
    def test_mark_email_sent(self):
        """Test marking email as successfully sent."""
        from servicing.models import EmailNotification
        
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='user@example.com',
            subject='Test',
            email_body_text='Test'
        )
        
        notification.mark_sent()
        notification.refresh_from_db()
        
        assert notification.status == 'sent'
        assert notification.sent_at is not None
    
    def test_mark_email_failed_increments_attempt(self):
        """Test that mark_failed increments attempt count."""
        from servicing.models import EmailNotification
        
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='user@example.com',
            subject='Test',
            email_body_text='Test'
        )
        
        initial_attempts = notification.attempt_count
        notification.mark_failed('Connection timeout')
        notification.refresh_from_db()
        
        assert notification.attempt_count == initial_attempts + 1
        assert notification.status == 'failed'
        assert notification.error_message == 'Connection timeout'
        assert notification.last_attempted_at is not None
    
    def test_mark_email_bounced(self):
        """Test marking email as bounced."""
        from servicing.models import EmailNotification
        
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='invalid@example.com',
            subject='Test',
            email_body_text='Test'
        )
        
        notification.mark_bounced('Invalid email address')
        notification.refresh_from_db()
        
        assert notification.status == 'bounced'
        assert notification.error_message == 'Invalid email address'
        assert notification.attempt_count == 1
    
    def test_email_notification_ordering(self):
        """Test that notifications are ordered by created_at descending."""
        from servicing.models import EmailNotification
        
        payment_request = PaymentRequestFactory()
        
        notification1 = EmailNotification.objects.create(
            payment_request=payment_request,
            recipient_email='user1@example.com',
            subject='Test1',
            email_body_text='Body1'
        )
        notification2 = EmailNotification.objects.create(
            payment_request=payment_request,
            recipient_email='user2@example.com',
            subject='Test2',
            email_body_text='Body2'
        )
        notification3 = EmailNotification.objects.create(
            payment_request=payment_request,
            recipient_email='user3@example.com',
            subject='Test3',
            email_body_text='Body3'
        )
        
        queryset = EmailNotification.objects.filter(payment_request=payment_request)
        ordered = list(queryset)
        
        # Should be ordered descending: notification3, notification2, notification1
        assert ordered[0].id == notification3.id
        assert ordered[1].id == notification2.id
        assert ordered[2].id == notification1.id


@pytest.mark.django_db
class TestAuditLogModel(TestCase):
    """Test AuditLog model for audit trail tracking."""
    
    def test_create_audit_log(self):
        """Test creating an audit log entry."""
        from servicing.models import AuditLog
        from servicing.constants import AuditEventType
        
        user = UserFactory()
        
        audit = AuditLog.objects.create(
            event_type=AuditEventType.LOAN_CREATED,
            user=user,
            entity_type='Loan',
            entity_id=uuid.uuid4(),
            description='Test loan created'
        )
        
        assert audit.event_type == AuditEventType.LOAN_CREATED
        assert audit.user == user
        assert audit.entity_type == 'Loan'
    
    def test_audit_log_with_old_and_new_values(self):
        """Test audit log recording field changes."""
        from servicing.models import AuditLog
        from servicing.constants import AuditEventType
        
        audit = AuditLog.objects.create(
            event_type=AuditEventType.LOAN_UPDATED,
            entity_type='Loan',
            entity_id=uuid.uuid4(),
            old_values={'outstanding_amount': '50000.00'},
            new_values={'outstanding_amount': '45000.00'},
            changed_fields=['outstanding_amount']
        )
        
        assert audit.old_values['outstanding_amount'] == '50000.00'
        assert audit.new_values['outstanding_amount'] == '45000.00'
        assert 'outstanding_amount' in audit.changed_fields
    
    def test_audit_log_user_ip_tracking(self):
        """Test audit log can record user IP address."""
        from servicing.models import AuditLog
        from servicing.constants import AuditEventType
        
        audit = AuditLog.objects.create(
            event_type=AuditEventType.WEBHOOK_RECEIVED,
            entity_type='Loan',
            entity_id=uuid.uuid4(),
            user_ip='192.168.1.1'
        )
        
        assert audit.user_ip == '192.168.1.1'
    
    def test_audit_log_ordering(self):
        """Test that audit logs are ordered by created_at descending."""
        from servicing.models import AuditLog
        from servicing.constants import AuditEventType
        
        audit1 = AuditLog.objects.create(
            event_type=AuditEventType.LOAN_CREATED,
            entity_type='Loan',
            entity_id=uuid.uuid4()
        )
        audit2 = AuditLog.objects.create(
            event_type=AuditEventType.LOAN_UPDATED,
            entity_type='Loan',
            entity_id=uuid.uuid4()
        )
        audit3 = AuditLog.objects.create(
            event_type=AuditEventType.PAYMENT_REQUEST_CREATED,
            entity_type='PaymentRequest',
            entity_id=uuid.uuid4()
        )
        
        queryset = AuditLog.objects.filter(
            id__in=[audit1.id, audit2.id, audit3.id]
        )
        ordered = list(queryset)
        
        # Should be ordered descending: audit3, audit2, audit1
        assert ordered[0].id == audit3.id
        assert ordered[1].id == audit2.id
        assert ordered[2].id == audit1.id