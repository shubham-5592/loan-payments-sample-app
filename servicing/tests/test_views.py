import pytest
from decimal import Decimal
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status

from servicing.tests.factoru_utils import UserFactory, LoanFactory, PaymentRequestFactory, RelatedPartyFactory
from servicing.models import PaymentRequest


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
    
    def test_user_cannot_see_other_users_parties(self):
        """Test that users cannot see other users' related parties."""
        party = RelatedPartyFactory(user=self.user)
        other_party = RelatedPartyFactory(user=self.other_user)
        
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/related-parties/')
        
        party_ids = [p['id'] for p in response.data]
        assert str(party.id) in party_ids
        assert str(other_party.id) not in party_ids
    
    def test_staff_can_list_all_parties(self):
        """Test that staff users can see all related parties."""
        staff_user = UserFactory()
        staff_user.is_staff = True
        staff_user.save()
        
        party1 = RelatedPartyFactory(user=self.user)
        party2 = RelatedPartyFactory(user=self.other_user)
        
        self.client.force_authenticate(staff_user)
        response = self.client.get('/api/related-parties/')
        
        party_ids = [p['id'] for p in response.data]
        assert str(party1.id) in party_ids
        assert str(party2.id) in party_ids
    
    def test_create_related_party_sets_user(self):
        """Test that creating a related party sets the current user."""
        self.client.force_authenticate(self.user)
        
        data = {
            'first_name': 'Jane',
            'last_name': 'Doe',
            'email': 'jane@example.com',
            'phone': '555-5678'
        }
        response = self.client.post('/api/related-parties/', data)
        
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['user'] == self.user.id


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
    
    def test_staff_can_see_all_loans(self):
        """Test that staff can see all loans."""
        staff_user = UserFactory()
        staff_user.is_staff = True
        staff_user.save()
        
        self.client.force_authenticate(staff_user)
        response = self.client.get(f'/api/loans/{self.loan.id}/')
        
        assert response.status_code == status.HTTP_200_OK
    
    def test_get_payment_requests_for_loan(self):
        """Test retrieving payment requests for a loan."""
        PaymentRequestFactory(loan=self.loan, request_raised_by=self.user)
        PaymentRequestFactory(loan=self.loan, request_raised_by=self.user)
        
        self.client.force_authenticate(self.user)
        response = self.client.get(f'/api/loans/{self.loan.id}/payment_requests/')
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2
    
    def test_get_payment_history_for_loan(self):
        """Test retrieving payment history for a loan."""
        from servicing.tests.factoru_utils import PaymentHistoryFactory
        
        pr = PaymentRequestFactory(loan=self.loan, request_raised_by=self.user)
        PaymentHistoryFactory(payment_request=pr, loan=self.loan)
        PaymentHistoryFactory(payment_request=pr, loan=self.loan)
        
        self.client.force_authenticate(self.user)
        response = self.client.get(f'/api/loans/{self.loan.id}/payment_history/')
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2


@pytest.mark.django_db
class TestPaymentRequestViewSet(TestCase):
    """Test PaymentRequest API endpoints."""
    
    def setUp(self):
        """Set up test client and payment requests."""
        self.client = APIClient()
        self.user = UserFactory()
        self.loan = LoanFactory(contact__user=self.user)
    
    def test_list_requires_auth(self):
        """Test that listing payment requests requires authentication."""
        response = self.client.get('/api/payment-requests/')
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_initiate_payment_request(self):
        """Test creating a payment request."""
        self.client.force_authenticate(self.user)
        
        data = {
            'payment_amount': '5000.00',
            'payment_frequency': 'one_time',
            'payment_date': '2025-02-01',
        }
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/initiate_payment_request/',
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
            f'/api/loans/{self.loan.id}/initiate_payment_request/',
            data
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_reject_zero_payment_amount(self):
        """Test that zero amounts are rejected."""
        self.client.force_authenticate(self.user)
        
        data = {
            'payment_amount': '0.00',
            'payment_frequency': 'one_time',
        }
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/initiate_payment_request/',
            data
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_reject_amount_exceeding_outstanding(self):
        """Test that amounts exceeding outstanding balance are rejected."""
        self.client.force_authenticate(self.user)
        
        # Loan outstanding is 95000.00
        data = {
            'payment_amount': '100000.00',
            'payment_frequency': 'one_time',
        }
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/initiate_payment_request/',
            data
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_non_owner_cannot_create_payment_request(self):
        """Test that non-owner cannot create payment request."""
        other_user = UserFactory()
        self.client.force_authenticate(other_user)
        
        data = {
            'payment_amount': '5000.00',
            'payment_frequency': 'one_time',
        }
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/initiate_payment_request/',
            data
        )
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
    
    def test_user_can_only_see_own_payment_requests(self):
        """Test that users can only see their own payment requests."""
        other_user = UserFactory()
        pr1 = PaymentRequestFactory(loan=self.loan, request_raised_by=self.user)
        other_loan = LoanFactory(contact__user=other_user)
        pr2 = PaymentRequestFactory(loan=other_loan, request_raised_by=other_user)
        
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/payment-requests/')
        
        pr_ids = [p['id'] for p in response.data]
        assert str(pr1.id) in pr_ids
        assert str(pr2.id) not in pr_ids
    
    def test_cancel_payment_request(self):
        """Test cancelling a payment request."""
        self.client.force_authenticate(self.user)
        pr = PaymentRequestFactory(
            loan=self.loan,
            request_raised_by=self.user,
            status='initiated'
        )
        
        response = self.client.post(
            f'/api/payment-requests/{pr.id}/cancel/'
        )
        
        assert response.status_code == status.HTTP_200_OK
        pr.refresh_from_db()
        assert pr.status == 'cancelled'
    
    def test_cannot_cancel_completed_request(self):
        """Test that completed payment requests cannot be cancelled."""
        self.client.force_authenticate(self.user)
        pr = PaymentRequestFactory(
            loan=self.loan,
            request_raised_by=self.user,
            status='completed'
        )
        
        response = self.client.post(
            f'/api/payment-requests/{pr.id}/cancel/'
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_cannot_cancel_already_cancelled_request(self):
        """Test that already cancelled requests cannot be cancelled again."""
        self.client.force_authenticate(self.user)
        pr = PaymentRequestFactory(
            loan=self.loan,
            request_raised_by=self.user,
            status='cancelled'
        )
        
        response = self.client.post(
            f'/api/payment-requests/{pr.id}/cancel/'
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestPaymentHistoryViewSet(TestCase):
    """Test PaymentHistory API endpoints."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.client = APIClient()
        self.user = UserFactory()
        self.loan = LoanFactory(contact__user=self.user)
    
    def test_list_requires_auth(self):
        """Test that listing requires authentication."""
        response = self.client.get('/api/payment-history/')
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_user_sees_own_payment_histories(self):
        """Test that users see their own payment histories."""
        from servicing.tests.factoru_utils import PaymentHistoryFactory
        
        pr = PaymentRequestFactory(loan=self.loan, request_raised_by=self.user)
        history = PaymentHistoryFactory(payment_request=pr, loan=self.loan)
        
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/payment-history/')
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) >= 1
        assert any(h['id'] == str(history.id) for h in response.data)
    
    def test_user_cannot_see_other_user_histories(self):
        """Test that users cannot see other users' payment histories."""
        from servicing.tests.factoru_utils import PaymentHistoryFactory
        
        other_user = UserFactory()
        other_loan = LoanFactory(contact__user=other_user)
        other_pr = PaymentRequestFactory(loan=other_loan, request_raised_by=other_user)
        other_history = PaymentHistoryFactory(payment_request=other_pr, loan=other_loan)
        
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/payment-history/')
        
        history_ids = [h['id'] for h in response.data]
        assert str(other_history.id) not in history_ids
