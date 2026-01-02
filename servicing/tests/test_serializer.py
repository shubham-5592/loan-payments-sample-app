"""Tests for serializer validation."""

import pytest
from decimal import Decimal
from django.test import TestCase

from .serializers import (
    RelatedPartySerializer, LoanSerializer,
    PaymentRequestSerializer, PaymentHistorySerializer
)
from .factories import (
    RelatedPartyFactory, LoanFactory,
    PaymentRequestFactory, PaymentHistoryFactory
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


@pytest.mark.django_db
class TestPaymentRequestSerializer(TestCase):
    """Test PaymentRequest serializer validation."""
    
    def test_serialize_valid_payment_request(self):
        """Test serializing a valid payment request."""
        pr = PaymentRequestFactory()
        serializer = PaymentRequestSerializer(pr)
        
        assert serializer.data['id']
        assert serializer.data['payment_amount']
        assert serializer.data['status'] == 'initiated'
    
    def test_reject_negative_amount(self):
        """Test that negative amounts are rejected."""
        loan = LoanFactory()
        data = {
            'loan': str(loan.id),
            'payment_amount': '-5000.00',
            'payment_frequency': 'one_time',
        }
        serializer = PaymentRequestSerializer(data=data)
        
        assert not serializer.is_valid()
        assert 'payment_amount' in serializer.errors
    
    def test_reject_zero_amount(self):
        """Test that zero amount is rejected."""
        loan = LoanFactory()
        data = {
            'loan': str(loan.id),
            'payment_amount': '0.00',
            'payment_frequency': 'one_time',
        }
        serializer = PaymentRequestSerializer(data=data)
        
        assert not serializer.is_valid()
        assert 'payment_amount' in serializer.errors
    
    def test_one_time_requires_payment_date(self):
        """Test that one-time payments must have a payment date."""
        loan = LoanFactory()
        data = {
            'loan': str(loan.id),
            'payment_amount': '5000.00',
            'payment_frequency': 'one_time',
            'payment_date': None,  # Missing
        }
        serializer = PaymentRequestSerializer(data=data)
        
        assert not serializer.is_valid()
        assert 'non_field_errors' in serializer.errors or 'payment_date' in serializer.errors
    
    def test_loan_field_is_read_only(self):
        """Test that loan field cannot be modified."""
        pr = PaymentRequestFactory()
        data = PaymentRequestSerializer(pr).data
        
        # Try to change the loan (should be read-only)
        new_loan = LoanFactory()
        data['loan'] = str(new_loan.id)
        
        serializer = PaymentRequestSerializer(pr, data=data, partial=True)
        # Loan should not be updatable
        assert 'loan' in serializer.Meta.read_only_fields