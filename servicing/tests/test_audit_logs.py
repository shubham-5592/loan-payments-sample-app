"""Tests for audit logging system."""

import pytest
import uuid
from decimal import Decimal
from django.test import TestCase

from servicing.models import AuditLog
from servicing.constants import AuditEventType
from servicing.utils.audit_utils import audit_log, get_model_diff, cache_old_instance
from servicing.tests.factoru_utils import (
    UserFactory, LoanFactory, PaymentRequestFactory, RelatedPartyFactory
)


@pytest.mark.django_db
class TestAuditLogCreation(TestCase):
    """Test audit log entry creation."""
    
    def test_create_simple_audit_log(self):
        """Test creating a basic audit log entry."""
        user = UserFactory()
        entity_id = uuid.uuid4()
        
        log = audit_log(
            event_type=AuditEventType.LOAN_CREATED,
            user=user,
            entity_type='Loan',
            entity_id=entity_id,
            description='Created new loan'
        )
        
        assert log.event_type == AuditEventType.LOAN_CREATED
        assert log.user == user
        assert log.entity_type == 'Loan'
        assert log.entity_id == entity_id
        assert log.description == 'Created new loan'
    
    def test_create_audit_log_without_user(self):
        """Test creating audit log for system events (no user)."""
        entity_id = uuid.uuid4()
        
        log = audit_log(
            event_type=AuditEventType.WEBHOOK_RECEIVED,
            entity_type='Loan',
            entity_id=entity_id,
            description='Webhook received from external service'
        )
        
        assert log.user is None
        assert log.event_type == AuditEventType.WEBHOOK_RECEIVED
    
    def test_audit_log_with_ip_address(self):
        """Test audit log tracking IP address."""
        log = audit_log(
            event_type=AuditEventType.WEBHOOK_RECEIVED,
            entity_type='Loan',
            entity_id=uuid.uuid4(),
            user_ip='192.168.1.100',
            description=f"Webhook received for loan",
        )
        
        assert log.user_ip == '192.168.1.100'
    
    def test_audit_log_with_details(self):
        """Test audit log with additional details."""
        details = {
            'webhook_source': 'stripe',
            'payment_method': 'card',
            'retry_count': 2
        }
        
        log = audit_log(
            event_type=AuditEventType.WEBHOOK_RECEIVED,
            entity_type='Loan',
            entity_id=uuid.uuid4(),
            details=details,
            description="test"
        )
        
        assert log.details == details


@pytest.mark.django_db
class TestAuditLogFieldTracking(TestCase):
    """Test tracking of field changes in audit logs."""
    
    def test_audit_log_tracks_old_values(self):
        """Test that old values are recorded."""
        old_values = {
            'status': 'initiated',
            'payment_amount': '5000.00'
        }
        
        log = audit_log(
            event_type=AuditEventType.PAYMENT_REQUEST_STATUS_CHANGED,
            entity_type='PaymentRequest',
            entity_id=uuid.uuid4(),
            old_values=old_values,
            description="test"
        )
        
        assert log.old_values == old_values
    
    def test_audit_log_tracks_new_values(self):
        """Test that new values are recorded."""
        new_values = {
            'status': 'completed',
            'payment_amount': '5000.00'
        }
        
        log = audit_log(
            event_type=AuditEventType.PAYMENT_REQUEST_STATUS_CHANGED,
            entity_type='PaymentRequest',
            entity_id=uuid.uuid4(),
            new_values=new_values,
            description="test"
        )
        
        assert log.new_values == new_values
    
    def test_audit_log_detects_changed_fields(self):
        """Test that changed_fields is automatically calculated."""
        log = audit_log(
            event_type=AuditEventType.LOAN_UPDATED,
            entity_type='Loan',
            entity_id=uuid.uuid4(),
            old_values={
                'outstanding_amount': '50000.00',
                'payment_due_date': '2025-02-01'
            },
            new_values={
                'outstanding_amount': '45000.00',
                'payment_due_date': '2025-02-01'
            },
            description="test"
        )
        
        assert 'outstanding_amount' in log.changed_fields
        assert 'payment_due_date' not in log.changed_fields
        assert len(log.changed_fields) == 1
    
    def test_audit_log_with_multiple_changed_fields(self):
        """Test tracking multiple field changes."""
        log = audit_log(
            event_type=AuditEventType.RELATED_PARTY_UPDATED,
            entity_type='RelatedParty',
            entity_id=uuid.uuid4(),
            old_values={
                'first_name': 'John',
                'last_name': 'Doe',
                'email': 'john@example.com',
                'phone': '555-1234'
            },
            new_values={
                'first_name': 'Jane',
                'last_name': 'Smith',
                'email': 'jane@example.com',
                'phone': '555-5678'
            },
            description="test"
        )
        
        assert len(log.changed_fields) == 4
        assert all(f in log.changed_fields for f in ['first_name', 'last_name', 'email', 'phone'])


@pytest.mark.django_db
class TestModelDiffDetection(TestCase):
    """Test get_model_diff utility function."""
    
    def test_detect_no_changes(self):
        """Test detecting when no fields changed."""
        loan1 = LoanFactory()
        loan2 = LoanFactory()
        
        # Copy all field values
        for field in ['approved_amount', 'disbursed_amount', 'outstanding_amount']:
            setattr(loan2, field, getattr(loan1, field))
        
        old_vals, new_vals, changed = get_model_diff(loan1, loan2, 
            ['approved_amount', 'disbursed_amount', 'outstanding_amount'])
        
        assert changed == []
        assert old_vals == {}
        assert new_vals == {}
    
    def test_detect_single_field_change(self):
        """Test detecting a single field change."""        
        from decimal import Decimal
        
        loan1 = LoanFactory(outstanding_amount=Decimal('50000.00'))
        loan2 = LoanFactory(outstanding_amount=Decimal('45000.00'))
        old_vals, new_vals, changed = get_model_diff(
            loan1, 
            loan2,
            ['outstanding_amount']
        )
        
        assert 'outstanding_amount' in changed
        assert old_vals['outstanding_amount'] == Decimal('50000.00')
        assert new_vals['outstanding_amount'] == Decimal('45000.00')
    
    def test_detect_multiple_field_changes(self):
        """Test detecting multiple field changes."""
        pr1 = PaymentRequestFactory(
            status='initiated',
            payment_amount=Decimal('5000.00')
        )
        pr2 = PaymentRequestFactory(
            status='completed',
            payment_amount=Decimal('5000.00')
        )
        
        old_vals, new_vals, changed = get_model_diff(
            pr1,
            pr2,
            ['status', 'payment_amount']
        )
        
        assert len(changed) >= 1  # status changed
        assert 'status' in changed
    
    def test_get_model_diff_returns_tuples(self):
        """Test that get_model_diff returns proper tuple structure."""
        loan1 = LoanFactory()
        loan2 = LoanFactory()
        
        result = get_model_diff(loan1, loan2, ['approved_amount'])
        
        assert isinstance(result, tuple)
        assert len(result) == 3
        old_vals, new_vals, changed = result
        assert isinstance(old_vals, dict)
        assert isinstance(new_vals, dict)
        assert isinstance(changed, list)


@pytest.mark.django_db
class TestAuditLogEventTypes(TestCase):
    """Test different audit event types."""
    
    def test_related_party_created_event(self):
        """Test logging related party creation."""
        party = RelatedPartyFactory()
        
        log = audit_log(
            event_type=AuditEventType.RELATED_PARTY_CREATED,
            entity_type='RelatedParty',
            entity_id=party.id,
            new_values={
                'first_name': party.first_name,
                'last_name': party.last_name,
                'email': party.email
            },
            description="test"
        )
        
        assert log.event_type == AuditEventType.RELATED_PARTY_CREATED
    
    def test_related_party_updated_event(self):
        """Test logging related party update."""
        party = RelatedPartyFactory()
        
        log = audit_log(
            event_type=AuditEventType.RELATED_PARTY_UPDATED,
            entity_type='RelatedParty',
            entity_id=party.id,
            old_values={'email': 'old@example.com'},
            new_values={'email': 'new@example.com'},
            description="test"
        )
        
        assert log.event_type == AuditEventType.RELATED_PARTY_UPDATED
        assert 'email' in log.changed_fields
    
    def test_loan_created_event(self):
        """Test logging loan creation."""
        loan = LoanFactory()
        
        log = audit_log(
            event_type=AuditEventType.LOAN_CREATED,
            entity_type='Loan',
            entity_id=loan.id,
            description="test"
        )
        
        assert log.event_type == AuditEventType.LOAN_CREATED
    
    def test_payment_request_created_event(self):
        """Test logging payment request creation."""
        pr = PaymentRequestFactory()
        
        log = audit_log(
            event_type=AuditEventType.PAYMENT_REQUEST_CREATED,
            entity_type='PaymentRequest',
            entity_id=pr.id,
            description="test"
        )
        
        assert log.event_type == AuditEventType.PAYMENT_REQUEST_CREATED
    
    def test_payment_request_status_changed_event(self):
        """Test logging payment request status change."""
        pr = PaymentRequestFactory()
        
        log = audit_log(
            event_type=AuditEventType.PAYMENT_REQUEST_STATUS_CHANGED,
            entity_type='PaymentRequest',
            entity_id=pr.id,
            old_values={'status': 'initiated'},
            new_values={'status': 'completed'},
            description="test"
        )
        
        assert log.event_type == AuditEventType.PAYMENT_REQUEST_STATUS_CHANGED
    
    def test_payment_completed_event(self):
        """Test logging payment completion."""
        log = audit_log(
            event_type=AuditEventType.PAYMENT_COMPLETED,
            entity_type='PaymentHistory',
            entity_id=uuid.uuid4(),
            description="test"
        )
        
        assert log.event_type == AuditEventType.PAYMENT_COMPLETED
    
    def test_webhook_received_event(self):
        """Test logging webhook reception."""
        log = audit_log(
            event_type=AuditEventType.WEBHOOK_RECEIVED,
            entity_type='Loan',
            entity_id=uuid.uuid4(),
            user_ip='192.168.1.1',
            description="test"
        )
        
        assert log.event_type == AuditEventType.WEBHOOK_RECEIVED
    
    def test_webhook_signature_invalid_event(self):
        """Test logging invalid webhook signature."""
        log = audit_log(
            event_type=AuditEventType.WEBHOOK_SIGNATURE_INVALID,
            entity_type='Loan',
            entity_id=uuid.uuid4(),
            user_ip='192.168.1.1',
            description="test"
        )
        
        assert log.event_type == AuditEventType.WEBHOOK_SIGNATURE_INVALID


@pytest.mark.django_db
class TestAuditLogQuerying(TestCase):
    """Test querying and filtering audit logs."""
    
    def test_query_logs_by_event_type(self):
        """Test filtering logs by event type."""
        party = RelatedPartyFactory()
        loan = LoanFactory()
        
        audit_log(
            event_type=AuditEventType.RELATED_PARTY_CREATED,
            entity_type='RelatedParty',
            entity_id=party.id,
            description="test"
        )
        audit_log(
            event_type=AuditEventType.LOAN_CREATED,
            entity_type='Loan',
            entity_id=loan.id,
            description="test"
        )
        
        party_logs = AuditLog.objects.filter(event_type=AuditEventType.RELATED_PARTY_CREATED)
        loan_logs = AuditLog.objects.filter(event_type=AuditEventType.LOAN_CREATED)
        
        assert party_logs.count() >= 1
        assert loan_logs.count() >= 1
    
    def test_query_logs_by_entity_type(self):
        """Test filtering logs by entity type."""
        party = RelatedPartyFactory()
        loan = LoanFactory()
        
        audit_log(
            event_type=AuditEventType.RELATED_PARTY_CREATED,
            entity_type='RelatedParty',
            entity_id=party.id,
            description="test"
        )
        audit_log(
            event_type=AuditEventType.LOAN_CREATED,
            entity_type='Loan',
            entity_id=loan.id,
            description="test"
        )
        
        party_logs = AuditLog.objects.filter(entity_type='RelatedParty')
        loan_logs = AuditLog.objects.filter(entity_type='Loan')
        
        assert party_logs.count() >= 1
        assert loan_logs.count() >= 1
    
    def test_query_logs_by_entity_id(self):
        """Test filtering logs by specific entity ID."""
        party = RelatedPartyFactory()
        
        audit_log(
            event_type=AuditEventType.RELATED_PARTY_CREATED,
            entity_type='RelatedParty',
            entity_id=party.id,
            description="test"
        )
        
        logs = AuditLog.objects.filter(entity_id=party.id)
        assert logs.count() >= 1
        assert all(log.entity_id == party.id for log in logs)
    
    def test_query_logs_by_user(self):
        """Test filtering logs by user."""
        user = UserFactory()
        party = RelatedPartyFactory(user=user)
        
        audit_log(
            event_type=AuditEventType.RELATED_PARTY_CREATED,
            user=user,
            entity_type='RelatedParty',
            entity_id=party.id,
            description="test"
        )
        
        logs = AuditLog.objects.filter(user=user)
        assert logs.count() >= 1
    
    def test_audit_logs_ordered_by_created_at(self):
        """Test that logs are ordered by creation time descending."""
        log1 = audit_log(
            event_type=AuditEventType.LOAN_CREATED,
            entity_type='Loan',
            entity_id=uuid.uuid4(),
            description="test"
        )
        log2 = audit_log(
            event_type=AuditEventType.LOAN_UPDATED,
            entity_type='Loan',
            entity_id=uuid.uuid4(),
            description="test"
        )
        
        logs = AuditLog.objects.filter(
            id__in=[log1.id, log2.id]
        )
        
        ordered = list(logs)
        # Should be descending by created_at
        assert ordered[0].created_at >= ordered[1].created_at


@pytest.mark.django_db
class TestAuditLogIndexes(TestCase):
    """Test that audit logs can be efficiently queried."""
    
    def test_query_by_event_type_and_timestamp(self):
        """Test querying by event type and timestamp (for time range audits)."""
        audit_log(
            event_type=AuditEventType.PAYMENT_COMPLETED,
            entity_type='PaymentHistory',
            entity_id=uuid.uuid4(),
            description="test"
        )
        
        from django.utils import timezone
        logs = AuditLog.objects.filter(
            event_type=AuditEventType.PAYMENT_COMPLETED,
            created_at__gte=timezone.now() - timezone.timedelta(hours=1)
        )
        
        assert logs.count() >= 1
    
    def test_query_by_entity_type_and_id(self):
        """Test querying by entity type and entity ID."""
        entity_id = uuid.uuid4()
        
        audit_log(
            event_type=AuditEventType.LOAN_CREATED,
            entity_type='Loan',
            entity_id=entity_id,
            description="test"
        )
        audit_log(
            event_type=AuditEventType.LOAN_UPDATED,
            entity_type='Loan',
            entity_id=entity_id,
            description="test"
        )
        
        logs = AuditLog.objects.filter(
            entity_type='Loan',
            entity_id=entity_id,
            description="test"
        )
        
        assert logs.count() == 2
