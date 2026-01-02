"""Unit tests for servicing models."""

import pytest
from django.test import TestCase
from django.core.exceptions import ValidationError
from decimal import Decimal
from django.utils import timezone

from .models import RelatedParty, Loan, PaymentRequest, PaymentHistory
from .factories import (
    UserFactory, RelatedPartyFactory, LoanFactory,
    PaymentRequestFactory, PaymentHistoryFactory
)
from .constants import PaymentStatus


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
        
        assert pr.status == PaymentStatus.INITIATED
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
        
        assert pr.status == PaymentStatus.INITIATED
    
    def test_payment_request_can_transition_status(self):
        """Test that status can be updated."""
        pr = PaymentRequestFactory()
        
        pr.status = PaymentStatus.PROCESSING
        pr.save()
        
        assert pr.status == PaymentStatus.PROCESSING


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