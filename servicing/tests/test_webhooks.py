"""Tests for webhook security and processing."""

import pytest
import json
import hmac
import hashlib
from decimal import Decimal
from django.test import TestCase
from django.conf import settings
from rest_framework.test import APIClient
from rest_framework import status

from .factories import UserFactory, LoanFactory, PaymentRequestFactory
from .models import WebhookIdempotencyKey


def generate_signature(payload_bytes, secret):
    """Generate HMAC-SHA256 signature for testing."""
    return hmac.new(
        secret.encode(),
        payload_bytes,
        hashlib.sha256
    ).hexdigest()


@pytest.mark.django_db
class TestWebhookSecurity(TestCase):
    """Test webhook endpoint security."""
    
    def setUp(self):
        """Set up test client and webhook data."""
        self.client = APIClient()
        self.user = UserFactory()
        self.loan = LoanFactory(contact__user=self.user)
        self.payment_request = PaymentRequestFactory(loan=self.loan)
        self.webhook_secret = settings.WEBHOOK_SIGNING_SECRET
    
    def test_webhook_requires_valid_signature(self):
        """Test that webhook rejects invalid signatures."""
        payload = {
            'idempotency_key': 'test-key-1',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        
        # Wrong signature
        bad_signature = 'invalid_signature_here'
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=bad_signature
        )
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_webhook_accepts_valid_signature(self):
        """Test that webhook accepts valid signatures."""
        payload = {
            'idempotency_key': 'test-key-valid',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        
        valid_signature = generate_signature(payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=valid_signature
        )
        
        assert response.status_code == status.HTTP_200_OK
    
    def test_webhook_idempotency_key_required(self):
        """Test that idempotency key is required."""
        payload = {
            # Missing idempotency_key
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        valid_signature = generate_signature(payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=valid_signature
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestWebhookIdempotency(TestCase):
    """Test webhook idempotency handling."""
    
    def setUp(self):
        """Set up test client and webhook data."""
        self.client = APIClient()
        self.user = UserFactory()
        self.loan = LoanFactory(contact__user=self.user)
        self.payment_request = PaymentRequestFactory(loan=self.loan)
        self.webhook_secret = settings.WEBHOOK_SIGNING_SECRET
    
    def test_webhook_duplicate_is_idempotent(self):
        """Test that duplicate webhooks return 200 on second attempt."""
        payload = {
            'idempotency_key': 'test-idempotent-key',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        valid_signature = generate_signature(payload_bytes, self.webhook_secret)
        
        # First request
        response1 = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=valid_signature
        )
        assert response1.status_code == status.HTTP_200_OK
        
        # Second request with same idempotency key
        response2 = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=valid_signature
        )
        assert response2.status_code == status.HTTP_200_OK
        
        # Verify only one PaymentHistory was created
        assert self.payment_request.payment_histories.count() == 1
    
    def test_webhook_records_idempotency_key(self):
        """Test that processed webhooks are recorded."""
        payload = {
            'idempotency_key': 'test-record-key',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        valid_signature = generate_signature(payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=valid_signature
        )
        
        assert response.status_code == status.HTTP_200_OK
        assert WebhookIdempotencyKey.objects.filter(
            idempotency_key='test-record-key'
        ).exists()