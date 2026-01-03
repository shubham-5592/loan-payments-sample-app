"""Tests for webhook security and processing."""

import pytest
import json
import hmac
import hashlib
import time
from decimal import Decimal
from django.test import TestCase
from django.conf import settings
from rest_framework.test import APIClient
from rest_framework import status

from servicing.tests.factoru_utils import UserFactory, LoanFactory, PaymentRequestFactory
from servicing.models import WebhookRequest, PaymentRequest


def generate_signature(timestamp, payload_bytes, secret):
    """Generate HMAC-SHA256 signature for testing."""
    signed_payload = f"{timestamp}.{payload_bytes.decode('utf-8')}".encode('utf-8')
    return hmac.new(
        secret.encode(),
        signed_payload,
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
    
    def test_webhook_requires_signature_header(self):
        """Test that webhook rejects missing signature header."""
        payload = {
            'idempotency_key': 'test-key-1',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json'
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_webhook_requires_timestamp_header(self):
        """Test that webhook rejects missing timestamp header."""
        payload = {
            'idempotency_key': 'test-key-1',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        signature = generate_signature(str(int(time.time())), payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=f'v1={signature}'
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_webhook_requires_valid_signature(self):
        """Test that webhook rejects invalid signatures."""
        payload = {
            'idempotency_key': 'test-key-1',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        
        # Wrong signature
        bad_signature = 'v1=invalid_signature_here'
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=bad_signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_webhook_rejects_invalid_signature_format(self):
        """Test that webhook rejects signature without v1 prefix."""
        payload = {
            'idempotency_key': 'test-key-1',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        # Missing v1= prefix
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=f'saasfsd={signature}',
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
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
        timestamp = str(int(time.time()))
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        
        assert response.status_code == status.HTTP_200_OK
    
    def test_webhook_rejects_non_integer_timestamp(self):
        """Test that webhook rejects non-integer timestamps."""
        payload = {
            'idempotency_key': 'test-key-1',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        timestamp = 'not-an-integer'
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_webhook_timestamp_tolerance_exceeded(self):
        """Test that webhook rejects timestamps outside tolerance window."""
        payload = {
            'idempotency_key': 'test-key-1',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        
        # Timestamp 3 minutes in the past (tolerance is 2 minutes)
        old_timestamp = str(int(time.time()) - 180)
        signature = generate_signature(old_timestamp, payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=old_timestamp
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_webhook_timestamp_future_rejected(self):
        """Test that future timestamps are rejected."""
        payload = {
            'idempotency_key': 'test-key-1',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        
        # Timestamp 3 minutes in the future
        future_timestamp = str(int(time.time()) + 180)
        signature = generate_signature(future_timestamp, payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=future_timestamp
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_webhook_requires_idempotency_key(self):
        """Test that idempotency key is required."""
        payload = {
            # Missing idempotency_key
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_webhook_requires_payment_request_id(self):
        """Test that payment_request_id is required."""
        payload = {
            'idempotency_key': 'test-key-1',
            # Missing payment_request_id
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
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
        timestamp = str(int(time.time()))
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        # First request
        response1 = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        assert response1.status_code == status.HTTP_200_OK
        
        # Second request with same idempotency key
        response2 = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        assert response2.status_code == status.HTTP_200_OK
    
    def test_webhook_duplicate_returns_existing_record(self):
        """Test that duplicate webhook returns details of processed payment."""
        payload = {
            'idempotency_key': 'test-idempotent-key-2',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        # First request
        response1 = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        first_id = response1.data['id']
        
        # Second request
        response2 = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        second_id = response2.data['id']
        
        # Should be same record
        assert first_id == second_id
    
    def test_webhook_records_idempotency_key(self):
        """Test that processed webhooks are recorded."""
        payload = {
            'idempotency_key': 'test-record-key',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        
        assert response.status_code == status.HTTP_200_OK
        assert WebhookRequest.objects.filter(
            request_key='test-record-key'
        ).exists()
    
    def test_webhook_prevents_duplicate_payment_history(self):
        """Test that duplicate webhooks don't create duplicate payment history."""
        payload = {
            'idempotency_key': 'test-prevent-duplicate',
            'payment_request_id': str(self.payment_request.id),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        # First request
        response1 = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        
        # Count payment histories
        history_count_after_first = self.payment_request.payment_histories.count()
        
        # Second request
        response2 = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        
        # Count should not increase
        history_count_after_second = self.payment_request.payment_histories.count()
        
        assert history_count_after_first == history_count_after_second


@pytest.mark.django_db
class TestWebhookPaymentProcessing(TestCase):
    """Test webhook payment processing logic."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.client = APIClient()
        self.user = UserFactory()
        self.loan = LoanFactory(contact__user=self.user)
        self.payment_request = PaymentRequestFactory(
            loan=self.loan,
            status='initiated'
        )
        self.webhook_secret = settings.WEBHOOK_SIGNING_SECRET
    
    def _send_webhook(self, idempotency_key, status='completed'):
        """Helper to send a signed webhook."""
        payload = {
            'idempotency_key': idempotency_key,
            'payment_request_id': str(self.payment_request.id),
            'status': status,
        }
        payload_bytes = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        return self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
    
    def test_webhook_marks_payment_completed(self):
        """Test that completed webhook updates payment status."""
        response = self._send_webhook('test-completed-key', status='completed')
        
        assert response.status_code == status.HTTP_200_OK
        self.payment_request.refresh_from_db()
        assert self.payment_request.status == 'completed'
    
    def test_webhook_creates_payment_history(self):
        """Test that completed webhook creates payment history."""
        from servicing.models import PaymentHistory
        
        response = self._send_webhook('test-history-key', status='completed')
        
        assert response.status_code == status.HTTP_200_OK
        assert PaymentHistory.objects.filter(
            payment_request=self.payment_request
        ).exists()
    
    def test_webhook_marks_payment_processing(self):
        """Test that processing status is handled."""
        response = self._send_webhook('test-processing-key', status='processing')
        
        assert response.status_code == status.HTTP_200_OK
        self.payment_request.refresh_from_db()
        assert self.payment_request.status == 'processing'
    
    def test_webhook_cannot_revert_completed_status(self):
        """Test that completed payment cannot change status."""
        # Mark as completed first
        self.payment_request.status = 'completed'
        self.payment_request.save()
        
        # Try to change via webhook
        response = self._send_webhook('test-revert-key', status='processing')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_webhook_with_invalid_payment_request_id(self):
        """Test that webhook rejects invalid payment request ID."""
        payload = {
            'idempotency_key': 'test-invalid-pr',
            'payment_request_id': 'invalid-id-format',
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_webhook_with_nonexistent_payment_request(self):
        """Test that webhook rejects nonexistent payment request."""
        import uuid
        
        payload = {
            'idempotency_key': 'test-nonexistent',
            'payment_request_id': str(uuid.uuid4()),
            'status': 'completed',
        }
        payload_bytes = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signature = generate_signature(timestamp, payload_bytes, self.webhook_secret)
        
        response = self.client.post(
            f'/api/loans/{self.loan.id}/payment-webhook/',
            data=payload,
            content_type='application/json',
            HTTP_X_WEBHOOK_SIGNATURE=signature,
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
