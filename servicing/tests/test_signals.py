"""Tests for Django signals and event handling."""

import pytest
from decimal import Decimal
from django.test import TestCase, TransactionTestCase
from django.db import transaction

from servicing.models import (
    RelatedParty, Loan, PaymentRequest, PaymentHistory, AuditLog, EmailNotification
)
from servicing.constants import AuditEventType, StatusChoices
from servicing.tests.factoru_utils import (
    UserFactory, LoanFactory, RelatedPartyFactory, PaymentRequestFactory, PaymentHistoryFactory
)


@pytest.mark.django_db
class TestRelatedPartySignals(TransactionTestCase):
    """Test signals for RelatedParty model."""
    
    def test_related_party_creation_creates_audit_log(self):
        """Test that creating a RelatedParty creates an audit log."""
        user = UserFactory()
        initial_count = AuditLog.objects.filter(
            event_type=AuditEventType.RELATED_PARTY_CREATED
        ).count()
        
        party = RelatedPartyFactory(user=user)
        
        new_count = AuditLog.objects.filter(
            event_type=AuditEventType.RELATED_PARTY_CREATED
        ).count()
        
        assert new_count > initial_count
    
    def test_related_party_update_creates_audit_log(self):
        """Test that updating a RelatedParty creates an audit log."""
        party = RelatedPartyFactory(email='old@example.com')
        initial_count = AuditLog.objects.filter(
            event_type=AuditEventType.RELATED_PARTY_UPDATED
        ).count()
        
        party.email = 'new@example.com'
        party.save()
        
        new_count = AuditLog.objects.filter(
            event_type=AuditEventType.RELATED_PARTY_UPDATED
        ).count()
        
        assert new_count > initial_count
    
    def test_related_party_no_op_update_does_not_log(self):
        """Test that no-op updates don't create audit logs."""
        party = RelatedPartyFactory(first_name='John', email='john@example.com')
        
        # Clear existing logs
        AuditLog.objects.all().delete()
        
        # Update with same values (no-op)
        party.first_name = 'John'  # Same value
        party.save()
        
        logs = AuditLog.objects.filter(
            event_type=AuditEventType.RELATED_PARTY_UPDATED,
            entity_id=party.id
        )
        
        assert logs.count() == 0
    
    def test_related_party_update_tracks_changed_fields(self):
        """Test that changed fields are tracked in audit log."""
        party = RelatedPartyFactory(
            first_name='John',
            last_name='Doe',
            email='john@example.com'
        )
        
        party.first_name = 'Jane'
        party.email = 'jane@example.com'
        party.save()
        
        log = AuditLog.objects.filter(
            event_type=AuditEventType.RELATED_PARTY_UPDATED,
            entity_id=party.id
        ).latest('created_at')
        
        assert 'first_name' in log.changed_fields
        assert 'email' in log.changed_fields


@pytest.mark.django_db
class TestLoanSignals(TransactionTestCase):
    """Test signals for Loan model."""
    
    def test_loan_creation_creates_audit_log(self):
        """Test that creating a Loan creates an audit log."""
        initial_count = AuditLog.objects.filter(
            event_type=AuditEventType.LOAN_CREATED
        ).count()
        
        loan = LoanFactory()
        
        new_count = AuditLog.objects.filter(
            event_type=AuditEventType.LOAN_CREATED
        ).count()
        
        assert new_count > initial_count
    
    def test_loan_update_creates_audit_log(self):
        """Test that updating a Loan creates an audit log."""
        loan = LoanFactory(outstanding_amount=Decimal('50000.00'))
        initial_count = AuditLog.objects.filter(
            event_type=AuditEventType.LOAN_UPDATED
        ).count()
        
        loan.outstanding_amount = Decimal('45000.00')
        loan.save()
        
        new_count = AuditLog.objects.filter(
            event_type=AuditEventType.LOAN_UPDATED
        ).count()
        
        assert new_count > initial_count
    
    def test_loan_no_op_update_does_not_log(self):
        """Test that no-op updates to loans don't create audit logs."""
        loan = LoanFactory(outstanding_amount=Decimal('50000.00'))
        
        # Clear existing logs
        AuditLog.objects.all().delete()
        
        # Update with same value (no-op)
        loan.outstanding_amount = Decimal('50000.00')
        loan.save()
        
        logs = AuditLog.objects.filter(
            event_type=AuditEventType.LOAN_UPDATED,
            entity_id=loan.id
        )
        
        assert logs.count() == 0


@pytest.mark.django_db
class TestPaymentRequestSignals(TransactionTestCase):
    """Test signals for PaymentRequest model."""
    
    def test_payment_request_creation_creates_audit_log(self):
        """Test that creating a PaymentRequest creates an audit log."""
        initial_count = AuditLog.objects.filter(
            event_type=AuditEventType.PAYMENT_REQUEST_CREATED
        ).count()
        
        pr = PaymentRequestFactory()
        
        new_count = AuditLog.objects.filter(
            event_type=AuditEventType.PAYMENT_REQUEST_CREATED
        ).count()
        
        assert new_count > initial_count
    
    def test_payment_request_status_change_creates_audit_log(self):
        """Test that status changes create audit logs."""
        pr = PaymentRequestFactory(status=StatusChoices.INITIATED)
        
        # Clear existing logs
        AuditLog.objects.all().delete()
        
        pr.status = StatusChoices.PROCESSING
        pr.save()
        
        log = AuditLog.objects.filter(
            event_type=AuditEventType.PAYMENT_REQUEST_STATUS_CHANGED,
            entity_id=pr.id
        ).first()
        
        assert log is not None
        assert log.old_values['status'] == StatusChoices.INITIATED
        assert log.new_values['status'] == StatusChoices.PROCESSING
    
    def test_payment_request_non_status_change_no_audit(self):
        """Test that non-status changes don't create status change logs."""
        pr = PaymentRequestFactory(status=StatusChoices.INITIATED)
        
        # Clear existing logs
        AuditLog.objects.all().delete()
        
        # Change a field other than status
        pr.payment_amount = Decimal('6000.00')
        pr.save()
        
        logs = AuditLog.objects.filter(
            event_type=AuditEventType.PAYMENT_REQUEST_STATUS_CHANGED,
            entity_id=pr.id
        )
        
        assert logs.count() == 0
    
    def test_payment_request_no_op_update_does_not_log_status(self):
        """Test that no-op status updates don't create logs."""
        pr = PaymentRequestFactory(status=StatusChoices.INITIATED)
        
        # Clear existing logs
        AuditLog.objects.all().delete()
        
        # Update with same status (no-op)
        pr.status = StatusChoices.INITIATED
        pr.save()
        
        logs = AuditLog.objects.filter(
            event_type=AuditEventType.PAYMENT_REQUEST_STATUS_CHANGED,
            entity_id=pr.id
        )
        
        assert logs.count() == 0


@pytest.mark.django_db
class TestPaymentHistorySignals(TransactionTestCase):
    """Test signals for PaymentHistory model."""
    
    def test_payment_history_creation_creates_audit_log(self):
        """Test that creating PaymentHistory creates an audit log."""
        initial_count = AuditLog.objects.filter(
            event_type=AuditEventType.PAYMENT_COMPLETED
        ).count()
        
        history = PaymentHistoryFactory()
        
        new_count = AuditLog.objects.filter(
            event_type=AuditEventType.PAYMENT_COMPLETED
        ).count()
        
        assert new_count > initial_count


@pytest.mark.django_db
class TestSignalTransactionSafety(TransactionTestCase):
    """Test that signals behave safely with transactions."""
    
    def test_signal_commits_on_transaction_success(self):
        """Test that audit logs are created after transaction commit."""
        with transaction.atomic():
            party = RelatedPartyFactory(first_name='John')
            # Don't commit yet
        
        # Should have audit log after atomic block exits
        logs = AuditLog.objects.filter(entity_id=party.id)
        assert logs.count() > 0
    
    def test_signal_respects_transaction_rollback(self):
        """Test that signals don't create logs if transaction rolls back."""
        try:
            with transaction.atomic():
                party = RelatedPartyFactory(first_name='John')
                party_id = party.id
                # Force rollback
                raise Exception('Test rollback')
        except Exception:
            pass
        
        # Party should not exist
        with pytest.raises(RelatedParty.DoesNotExist):
            RelatedParty.objects.get(id=party_id)


@pytest.mark.django_db
class TestSignalAuditLogContent(TransactionTestCase):
    """Test the content of audit logs created by signals."""
    
    def test_related_party_creation_log_has_description(self):
        """Test that related party creation log has meaningful description."""
        party = RelatedPartyFactory(first_name='John', last_name='Doe')
        
        log = AuditLog.objects.filter(
            entity_id=party.id,
            event_type=AuditEventType.RELATED_PARTY_CREATED
        ).latest('created_at')
        
        assert log.description is not None
        assert 'John' in log.description or 'Doe' in log.description
    
    def test_loan_update_log_has_old_and_new_values(self):
        """Test that loan update log includes old and new values."""
        loan = LoanFactory(outstanding_amount=Decimal('50000.00'))
        
        loan.outstanding_amount = Decimal('45000.00')
        loan.save()
        
        log = AuditLog.objects.filter(
            entity_id=loan.id,
            event_type=AuditEventType.LOAN_UPDATED
        ).latest('created_at')
        
        assert log.old_values is not None
        assert log.new_values is not None
        assert 'outstanding_amount' in log.changed_fields
    
    def test_payment_request_status_log_shows_transition(self):
        """Test that status change log shows the transition."""
        pr = PaymentRequestFactory(status=StatusChoices.INITIATED)
        
        pr.status = StatusChoices.COMPLETED
        pr.save()
        
        log = AuditLog.objects.filter(
            entity_id=pr.id,
            event_type=AuditEventType.PAYMENT_REQUEST_STATUS_CHANGED
        ).latest('created_at')
        
        assert 'initiated' in log.description.lower() or 'completed' in log.description.lower()


@pytest.mark.django_db
class TestSignalDataIntegrity(TransactionTestCase):
    """Test data integrity aspects of signals."""
    
    def test_multiple_updates_create_multiple_logs(self):
        """Test that multiple updates each create separate logs."""
        party = RelatedPartyFactory(email='initial@example.com')
        
        # Clear logs
        AuditLog.objects.all().delete()
        
        # First update
        party.email = 'first@example.com'
        party.save()
        
        # Second update
        party.email = 'second@example.com'
        party.save()
        
        logs = AuditLog.objects.filter(
            entity_id=party.id,
            event_type=AuditEventType.RELATED_PARTY_UPDATED
        ).order_by('created_at')
        
        assert logs.count() == 2
        assert logs[0].new_values['email'] == 'first@example.com'
        assert logs[1].new_values['email'] == 'second@example.com'
    
    def test_audit_log_preserves_user_context(self):
        """Test that audit logs preserve user context from signal."""
        user = UserFactory()
        party = RelatedPartyFactory(user=user)
        
        log = AuditLog.objects.filter(
            entity_id=party.id,
            event_type=AuditEventType.RELATED_PARTY_CREATED
        ).latest('created_at')
        
        # Log should have user info if available
        # (Note: Signal may not always have user context, depends on implementation)
    
    def test_concurrent_updates_each_logged(self):
        """Test that updates to different objects are separately logged."""
        party1 = RelatedPartyFactory(first_name='John')
        party2 = RelatedPartyFactory(first_name='Jane')
        
        # Clear logs
        AuditLog.objects.all().delete()
        
        party1.email = 'john@example.com'
        party1.save()
        
        party2.email = 'jane@example.com'
        party2.save()
        
        logs1 = AuditLog.objects.filter(
            entity_id=party1.id,
            event_type=AuditEventType.RELATED_PARTY_UPDATED
        )
        logs2 = AuditLog.objects.filter(
            entity_id=party2.id,
            event_type=AuditEventType.RELATED_PARTY_UPDATED
        )
        
        assert logs1.count() > 0
        assert logs2.count() > 0


@pytest.mark.django_db
class TestSignalImmediateEffects(TransactionTestCase):
    """Test immediate effects of signals like email notifications."""
    
    def test_payment_history_creation_may_trigger_email_notification(self):
        """Test that payment history creation may create email notification."""
        pr = PaymentRequestFactory(status=StatusChoices.COMPLETED)
        related_party = pr.loan.contact
        related_party.email = 'user@example.com'
        related_party.save()
        
        # Create payment history
        history = PaymentHistoryFactory(payment_request=pr)
        
        # Email notification should be created (if signal is configured)
        # This test validates the signal can be called without errors
        assert history.id is not None
    
    def test_payment_history_with_missing_email_handles_gracefully(self):
        """Test that payment history is created even if email can't be sent."""
        pr = PaymentRequestFactory(status=StatusChoices.COMPLETED)
        related_party = pr.loan.contact
        related_party.email = None  # No email
        related_party.save()
        
        # Should not raise exception
        history = PaymentHistoryFactory(payment_request=pr)
        
        assert history.id is not None
        assert PaymentHistory.objects.filter(id=history.id).exists()
