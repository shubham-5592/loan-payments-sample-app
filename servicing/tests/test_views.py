import pytest
from decimal import Decimal
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status

from .factories import UserFactory, LoanFactory, PaymentRequestFactory
from .models import PaymentRequest


@pytest.mark.django_db
class TestRelatedPartyViewSet(TestCase):
    """Test RelatedParty API endpoints."""
    
    def setUp(self):
        """Set up test client and users."""
        self.client = APIClient()
        self.user = UserFactory()
        self.other_user = UserFactory()
    
    def test_unauthenticated_cannot_access(self):
        """Test that unauthenticated requests are rejected."""
        response = self.client.get('/api/related-parties/')
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_authenticated_can_list_own_parties(self):
        """Test that authenticated users can list their related parties."""
        self.client.force_authenticate(self.user)
        party = RelatedPartyFactory(user=self.user)
        
        response = self.client.get('/api/related-parties/')
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) >= 1
        assert any(p['id'] == str(party.id) for p in response.data)


@pytest.mark.django_db
class TestLoanViewSet(TestCase):
    """Test Loan API endpoints."""
    
    def setUp(self):
        """Set up test client and loans."""
        self.client = APIClient()
        self.user = UserFactory()
        self.party = RelatedPartyFactory(user=self.user)
        self.loan = LoanFactory(contact=self.party)
    
    def test_list_loans_requires_auth(self):
        """Test that loan list requires authentication."""
        response = self.client.get('/api/loans/')
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_authenticated_user_sees_own_loans(self):
        """Test that users see only their own loans."""
        self.client.force_authenticate(self.user)
        
        response = self.client.get('/api/loans/')
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) >= 1
    
    def test_other_user_cannot_see_loan(self):
        """Test that other users cannot see this user's loans."""
        other_user = UserFactory()
        self.client.force_authenticate(other_user)
        
        response = self.client.get(f'/api/loans/{self.loan.id}/')
        
        assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
class TestPaymentRequestViewSet(TestCase):
    """Test PaymentRequest API endpoints."""
    
    def setUp(self):
        """Set up test client and payment requests."""
        self.client = APIClient()
        self.user = UserFactory()
        self.loan = LoanFactory(contact__user=self.user)
    
    def test_initiate_payment_request(self):
        """Test creating a payment request."""
        self.client.force_authenticate(self.user)
        
        data = {
            'payment_amount': '5000.00',
            'payment_frequency': 'one_time',
            'payment_date': '2025-02-01',
        }
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/initiate-payment-request/',
            data
        )
        
        assert response.status_code == status.HTTP_201_CREATED
        assert PaymentRequest.objects.filter(loan=self.loan).exists()
    
    def test_reject_negative_payment_amount(self):
        """Test that negative amounts are rejected."""
        self.client.force_authenticate(self.user)
        
        data = {
            'payment_amount': '-5000.00',
            'payment_frequency': 'one_time',
        }
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/initiate-payment-request/',
            data
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_cancel_payment_request(self):
        """Test cancelling a payment request."""
        self.client.force_authenticate(self.user)
        pr = PaymentRequestFactory(
            loan=self.loan,
            request_raised_by=self.user
        )
        
        response = self.client.post(
            f'/api/payment-requests/{pr.id}/cancel/'
        )
        
        assert response.status_code == status.HTTP_200_OK
        pr.refresh_from_db()
        assert pr.status == 'cancelled'
