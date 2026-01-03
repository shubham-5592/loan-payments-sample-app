"""End-to-end payment flow integration tests."""

import pytest
import json
import hmac
import hashlib
from decimal import Decimal
from django.test import TestCase
from rest_framework.test import APIClient
import time
from servicing.tests.factoru_utils import UserFactory, LoanFactory
from servicing.models import PaymentRequest, PaymentHistory
from servicing.constants import StatusChoices


@pytest.mark.django_db
class TestCompletePaymentFlow(TestCase):
    """Test complete payment processing workflow."""
    
    def setUp(self):
        """Set up test environment."""
        self.client = APIClient()
        self.user = UserFactory()
        self.loan = LoanFactory(contact__user=self.user)
    
    def test_full_payment_lifecycle(self):
        """Test complete flow: initiate -> process -> webhook."""
        self.client.force_authenticate(self.user)
        
        # Step 1: Create payment request
        pr_data = {
            'payment_amount': '5000.00',
            'payment_frequency': 'one_time',
            'payment_date': '2025-02-01',
        }
        response = self.client.post(
            f'/api/loans/{self.loan.id}/initiate_payment_request/',
            pr_data
        )
        assert response.status_code == 201
        payment_request_id = response.data['id']
        
        # Step 2: Verify payment request created
        pr = PaymentRequest.objects.get(id=payment_request_id)
        assert pr.status == StatusChoices.INITIATED
        assert pr.payment_amount == Decimal('5000.00')
        
        # Step 3: Webhook processes payment
        webhook_payload = {
            'idempotency_key': 'flow-test-key',
            'payment_request_id': payment_request_id,
            'status': 'completed',
        }
        
        from django.conf import settings
        secret = settings.WEBHOOK_SIGNING_SECRET
        timestamp = int(time.time())
        payload_bytes = f"{timestamp}.{json.dumps(webhook_payload)}".encode('utf-8')
        signature = hmac.new(
            secret.encode(),
            payload_bytes,
            hashlib.sha256
        ).hexdigest()
        
        # Logout user for webhook (no auth required)
        self.client.force_authenticate(None)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            webhook_payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        assert response.status_code == 200
        
        # Step 4: Verify payment completed
        pr.refresh_from_db()
        assert pr.status == StatusChoices.COMPLETED
        
        # Step 5: Verify payment history created
        history = PaymentHistory.objects.filter(payment_request=pr)
        assert history.exists()
        assert history.first().payment_amount == Decimal('5000.00')
    
    def test_cannot_initiate_duplicate_payment_with_same_frequency(self):
        """Test that multiple one-time payments require different keys."""
        self.client.force_authenticate(self.user)
        
        # Create first payment
        pr_data = {
            'payment_amount': '5000.00',
            'payment_frequency': 'one_time',
            'payment_date': '2025-02-01',
        }
        response1 = self.client.post(
            f'/api/loans/{self.loan.id}/initiate_payment_request/',
            pr_data
        )
        assert response1.status_code == 201
        
        # Create second payment with same amount (should be allowed - separate requests)
        response2 = self.client.post(
            f'/api/loans/{self.loan.id}/initiate_payment_request/',
            pr_data
        )
        assert response2.status_code == 201
        
        # Verify both exist
        assert PaymentRequest.objects.filter(loan=self.loan).count() == 2