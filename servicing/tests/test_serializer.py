"""Tests for serializer validation."""

import pytest
from decimal import Decimal
from django.test import TestCase
from rest_framework.test import APIRequestFactory

from servicing.serializers import (
    RelatedPartySerializer, LoanSerializer,
    PaymentRequestSerializer, PaymentHistorySerializer,
    LoanPaymentRequestCreateSerializer,
    LoanPaymentRequestReadSerializer
)
from servicing.tests.factoru_utils import (
    RelatedPartyFactory, LoanFactory,
    PaymentRequestFactory, PaymentHistoryFactory,
    UserFactory
)


@pytest.mark.django_db
class TestRelatedPartySerializer(TestCase):
    """Test RelatedParty serializer validation."""
    
    def test_serialize_valid_related_party(self):
        """Test serializing a valid related party."""
        party = RelatedPartyFactory()
        serializer = RelatedPartySerializer(party)
        
        assert serializer.data['id']
        assert serializer.data['first_name']
        assert serializer.data['last_name']
    
    def test_create_with_valid_data(self):
        """Test creating related party from serializer."""
        data = {
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'john@example.com',
            'phone': '555-1234'
        }
        serializer = RelatedPartySerializer(data=data)
        
        assert serializer.is_valid()
        instance = serializer.save()
        assert instance.first_name == 'John'
    
    def test_reject_empty_first_name(self):
        """Test that empty first name is rejected."""
        data = {
            'first_name': '   ',  # Only whitespace
            'last_name': 'Doe',
            'email': 'test@example.com',
        }
        serializer = RelatedPartySerializer(data=data)
        
        assert not serializer.is_valid()
        assert 'first_name' in serializer.errors
    
    def test_reject_invalid_email(self):
        """Test that invalid email is rejected."""
        data = {
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'not-an-email',
        }
        serializer = RelatedPartySerializer(data=data)
        
        assert not serializer.is_valid()
        assert 'email' in serializer.errors
    
    def test_email_is_required(self):
        """Test that email is required in serializer."""
        data = {
            'first_name': 'John',
            'last_name': 'Doe',
        }
        serializer = RelatedPartySerializer(data=data)
        
        assert not serializer.is_valid()
        assert 'email' in serializer.errors
    
    def test_user_field_is_read_only(self):
        """Test that user field cannot be set via serializer."""
        user1 = UserFactory()
        user2 = UserFactory()
        
        data = {
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'test@example.com',
            'user': str(user1.id)
        }
        serializer = RelatedPartySerializer(data=data)
        assert serializer.is_valid()
        
        # user field should be in read_only_fields
        assert 'user' in serializer.Meta.read_only_fields


@pytest.mark.django_db
class TestLoanSerializer(TestCase):
    """Test Loan serializer."""
    
    def test_serialize_valid_loan(self):
        """Test serializing a valid loan."""
        loan = LoanFactory()
        serializer = LoanSerializer(loan)
        
        assert serializer.data['id']
        assert serializer.data['loan_number']
        assert serializer.data['approved_amount']
        assert 'contact_name' in serializer.data
    
    def test_contact_name_computed_field(self):
        """Test that contact_name is computed from contact."""
        party = RelatedPartyFactory(first_name='Jane', last_name='Smith')
        loan = LoanFactory(contact=party)
        
        serializer = LoanSerializer(loan)
        
        assert serializer.data['contact_name'] == 'Jane Smith'


@pytest.mark.django_db
class TestPaymentRequestSerializerCreate(TestCase):
    """Test PaymentRequest creation serializer."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.factory = APIRequestFactory()
        self.user = UserFactory()
        self.loan = LoanFactory(contact__user=self.user)
    
    def test_create_with_valid_data(self):
        """Test creating payment request with valid data."""
        request = self.factory.post('/')
        request.user = self.user
        
        data = {
            'loan': str(self.loan.id),
            'payment_amount': '5000.00',
            'payment_frequency': 'one_time',
            'payment_date': '2025-02-01',
        }
        serializer = LoanPaymentRequestCreateSerializer(
            data=data,
            context={'request': request}
        )
        
        assert serializer.is_valid()
    
    def test_reject_negative_amount(self):
        """Test that negative amounts are rejected."""
        request = self.factory.post('/')
        request.user = self.user
        
        data = {
            'loan': str(self.loan.id),
            'payment_amount': '-5000.00',
            'payment_frequency': 'one_time',
        }
        serializer = LoanPaymentRequestCreateSerializer(
            data=data,
            context={'request': request}
        )
        
        assert not serializer.is_valid()
        assert 'payment_amount' in serializer.errors
    
    def test_reject_zero_amount(self):
        """Test that zero amount is rejected."""
        request = self.factory.post('/')
        request.user = self.user
        
        data = {
            'loan': str(self.loan.id),
            'payment_amount': '0.00',
            'payment_frequency': 'one_time',
        }
        serializer = LoanPaymentRequestCreateSerializer(
            data=data,
            context={'request': request}
        )
        
        assert not serializer.is_valid()
        assert 'payment_amount' in serializer.errors
    
    def test_amount_exceeding_outstanding_rejected(self):
        """Test that amount cannot exceed outstanding loan balance."""
        request = self.factory.post('/')
        request.user = self.user
        
        # Loan has outstanding_amount of 95000.00
        data = {
            'loan': str(self.loan.id),
            'payment_amount': '100000.00',  # Exceeds outstanding
            'payment_frequency': 'one_time',
        }
        serializer = LoanPaymentRequestCreateSerializer(
            data=data,
            context={'request': request}
        )
        
        assert not serializer.is_valid()
        assert 'payment_amount' in serializer.errors
    
    def test_non_owner_cannot_create_payment_request(self):
        """Test that non-owner cannot create payment for another user's loan."""
        other_user = UserFactory()
        request = self.factory.post('/')
        request.user = other_user
        
        data = {
            'loan': str(self.loan.id),
            'payment_amount': '5000.00',
            'payment_frequency': 'one_time',
        }
        serializer = LoanPaymentRequestCreateSerializer(
            data=data,
            context={'request': request}
        )
        
        assert not serializer.is_valid()
        assert 'non_field_errors' in serializer.errors or any(
            'permission' in str(e).lower() for e in serializer.errors.values()
        )
    
    def test_status_field_is_read_only(self):
        """Test that status field cannot be set via serializer."""
        request = self.factory.post('/')
        request.user = self.user
        
        data = {
            'loan': str(self.loan.id),
            'payment_amount': '5000.00',
            'payment_frequency': 'one_time',
            'status': 'completed'  # Try to set status
        }
        serializer = LoanPaymentRequestCreateSerializer(
            data=data,
            context={'request': request}
        )
        
        # status should be in read_only_fields
        assert 'status' in serializer.Meta.read_only_fields
    
    def test_request_raised_by_is_read_only(self):
        """Test that request_raised_by cannot be set via serializer."""
        request = self.factory.post('/')
        request.user = self.user
        
        other_user = UserFactory()
        data = {
            'loan': str(self.loan.id),
            'payment_amount': '5000.00',
            'payment_frequency': 'one_time',
            'request_raised_by': str(other_user.id)
        }
        serializer = LoanPaymentRequestCreateSerializer(
            data=data,
            context={'request': request}
        )
        
        # request_raised_by should be in read_only_fields
        assert 'request_raised_by' in serializer.Meta.read_only_fields


@pytest.mark.django_db
class TestPaymentRequestSerializerRead(TestCase):
    """Test PaymentRequest read serializer."""
    
    def test_serialize_payment_request(self):
        """Test serializing a payment request."""
        pr = PaymentRequestFactory()
        serializer = LoanPaymentRequestReadSerializer(pr)
        
        assert serializer.data['id']
        assert serializer.data['payment_amount']
        assert serializer.data['status'] == 'initiated'
        assert 'loan_number' in serializer.data
        assert 'raised_by_username' in serializer.data
    
    def test_loan_number_from_related_loan(self):
        """Test that loan_number is retrieved from loan."""
        loan = LoanFactory(loan_number='LOAN-12345')
        pr = PaymentRequestFactory(loan=loan)
        
        serializer = LoanPaymentRequestReadSerializer(pr)
        
        assert serializer.data['loan_number'] == 'LOAN-12345'


@pytest.mark.django_db
class TestPaymentHistorySerializer(TestCase):
    """Test PaymentHistory serializer."""
    
    def test_serialize_valid_payment_history(self):
        """Test serializing valid payment history."""
        history = PaymentHistoryFactory()
        serializer = PaymentHistorySerializer(history)
        
        assert serializer.data['id']
        assert serializer.data['payment_amount']
        assert serializer.data['processed_at']
        assert 'loan_number' in serializer.data
        assert 'payment_request_id' in serializer.data
    
    def test_processed_at_is_read_only(self):
        """Test that processed_at is read-only."""
        assert 'processed_at' in PaymentHistorySerializer.Meta.read_only_fields
    
    def test_loan_number_from_loan(self):
        """Test that loan_number is correctly resolved."""
        loan = LoanFactory(loan_number='LOAN-TEST')
        history = PaymentHistoryFactory(loan=loan)
        
        serializer = PaymentHistorySerializer(history)
        
        assert serializer.data['loan_number'] == 'LOAN-TEST'