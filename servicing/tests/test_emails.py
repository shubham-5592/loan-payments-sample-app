"""Tests for email notification system."""

import pytest
from django.test import TestCase
from unittest.mock import patch

from servicing.models import EmailNotification
from servicing.utils.email_utils import send_payment_completed_email
from servicing.tests.factoru_utils import PaymentRequestFactory


@pytest.mark.django_db
class TestEmailNotificationModel(TestCase):
    """Test EmailNotification model operations."""
    
    def test_mark_email_sent_updates_status_and_timestamp(self):
        """Test marking email as sent updates status and sent_at."""
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='user@example.com',
            subject='Test',
            email_body_text='Test body',
            status='pending'
        )
        
        assert notification.sent_at is None
        notification.mark_sent()
        notification.refresh_from_db()
        
        assert notification.status == 'sent'
        assert notification.sent_at is not None
    
    def test_mark_failed_increments_attempt_count(self):
        """Test that mark_failed increments attempt count."""
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='user@example.com',
            subject='Test',
            email_body_text='Test body',
            attempt_count=0
        )
        
        notification.mark_failed('Connection timeout')
        notification.refresh_from_db()
        
        assert notification.attempt_count == 1
        assert notification.status == 'failed'
        assert notification.error_message == 'Connection timeout'
        assert notification.last_attempted_at is not None
    
    def test_mark_failed_multiple_times(self):
        """Test that mark_failed can be called multiple times."""
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='user@example.com',
            subject='Test',
            email_body_text='Test body',
            attempt_count=0
        )
        
        notification.mark_failed('Error 1')
        notification.refresh_from_db()
        assert notification.attempt_count == 1
        
        notification.mark_failed('Error 2')
        notification.refresh_from_db()
        assert notification.attempt_count == 2
        assert notification.error_message == 'Error 2'
    
    def test_mark_bounced_updates_status(self):
        """Test marking email as bounced."""
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='invalid@example.com',
            subject='Test',
            email_body_text='Test body'
        )
        
        notification.mark_bounced('Email address does not exist')
        notification.refresh_from_db()
        
        assert notification.status == 'bounced'
        assert notification.error_message == 'Email address does not exist'
        assert notification.attempt_count == 1
    
    def test_notification_tracks_last_attempted_at(self):
        """Test that last_attempted_at is updated on failure."""
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='user@example.com',
            subject='Test',
            email_body_text='Test body'
        )
        
        assert notification.last_attempted_at is None
        notification.mark_failed('Error')
        notification.refresh_from_db()
        
        assert notification.last_attempted_at is not None


@pytest.mark.django_db
class TestEmailSending(TestCase):
    """Test email sending functionality."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.payment_request = PaymentRequestFactory()
    
    def test_send_email_success(self):
        """Test successful email sending."""
        related_party = self.payment_request.loan.contact
        
        with patch('servicing.utils.email_utils.send_mail') as mock_send:
            mock_send.return_value = 1
            
            result = send_payment_completed_email(
                self.payment_request,
                related_party
            )
        
        assert result['success'] is True
        assert result['attempt_count'] == 1
        assert result['error'] is None
    
    def test_send_email_with_missing_email_address(self):
        """Test email sending fails gracefully without email."""
        related_party = self.payment_request.loan.contact
        related_party.email = None
        related_party.save()
        
        result = send_payment_completed_email(
            self.payment_request,
            related_party
        )
        
        assert result['success'] is False
        assert 'no email address' in result['error'].lower()
    
    def test_send_email_with_invalid_email(self):
        """Test email sending fails with invalid email format."""
        related_party = self.payment_request.loan.contact
        related_party.email = 'not-a-valid-email'
        related_party.save()
        
        result = send_payment_completed_email(
            self.payment_request,
            related_party
        )
        
        assert result['success'] is False
        assert 'Invalid email' in result['error']
    
    def test_send_email_retry_on_failure(self):
        """Test that email sending retries on failure."""
        related_party = self.payment_request.loan.contact
        
        with patch('servicing.utils.email_utils.send_mail') as mock_send:
            # Fail on first two attempts, succeed on third
            mock_send.side_effect = [
                Exception('Connection error'),
                Exception('Connection error'),
                1  # Success
            ]
            with patch('servicing.utils.email_utils.time.sleep'):
                result = send_payment_completed_email(
                    self.payment_request,
                    related_party
                )
        
        assert result['success'] is True
        assert result['attempt_count'] == 3
        assert mock_send.call_count == 3
    
    def test_send_email_exhausts_retries(self):
        """Test that email sending gives up after max retries."""
        related_party = self.payment_request.loan.contact
        
        with patch('servicing.utils.email_utils.send_mail') as mock_send:
            mock_send.side_effect = Exception('Permanent error')
            with patch('servicing.utils.email_utils.time.sleep'):
                result = send_payment_completed_email(
                    self.payment_request,
                    related_party
                )
        
        assert result['success'] is False
        assert result['attempt_count'] == 3  # MAX_RETRIES
        assert 'failed after 3 attempts' in result['message'].lower()
    
    def test_send_email_captures_last_error(self):
        """Test that the last error message is captured."""
        related_party = self.payment_request.loan.contact
        error_msg = 'Specific SMTP error message'
        
        with patch('servicing.utils.email_utils.send_mail') as mock_send:
            mock_send.side_effect = Exception(error_msg)
            with patch('servicing.utils.email_utils.time.sleep'):
                result = send_payment_completed_email(
                    self.payment_request,
                    related_party
                )
        
        assert result['success'] is False
        assert error_msg in result['error']


@pytest.mark.django_db
class TestEmailNotificationIntegration(TestCase):
    """Test email notifications integration with payment flow."""
    
    def test_email_notification_created_on_payment_completion(self):
        """Test that email notification can be created for payment request."""
        payment_request = PaymentRequestFactory()
        related_party = payment_request.loan.contact
        
        notification = EmailNotification.objects.create(
            payment_request=payment_request,
            recipient_email=related_party.email,
            subject=f'Payment Confirmation - Loan {payment_request.loan.loan_number}',
            email_body_text='Thank you for your payment'
        )
        
        assert notification.status == 'pending'
        assert notification.payment_request == payment_request
        assert notification.recipient_email == related_party.email
    
    def test_multiple_notifications_for_same_request(self):
        """Test that multiple notifications can be created for a request."""
        payment_request = PaymentRequestFactory()
        related_party = payment_request.loan.contact
        
        notification1 = EmailNotification.objects.create(
            payment_request=payment_request,
            recipient_email=related_party.email,
            subject='Notification 1',
            email_body_text='Body 1'
        )
        notification2 = EmailNotification.objects.create(
            payment_request=payment_request,
            recipient_email='other@example.com',
            subject='Notification 2',
            email_body_text='Body 2'
        )
        
        notifications = EmailNotification.objects.filter(payment_request=payment_request)
        assert notifications.count() == 2
    
    def test_notification_attempt_tracking(self):
        """Test tracking of notification send attempts."""
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='user@example.com',
            subject='Test',
            email_body_text='Body'
        )
        
        # Simulate failed attempts
        notification.mark_failed('Attempt 1 failed')
        notification.mark_failed('Attempt 2 failed')
        notification.mark_sent()
        
        notification.refresh_from_db()
        assert notification.attempt_count == 2
        assert notification.status == 'sent'
    
    def test_pending_notifications_can_be_queried(self):
        """Test that pending notifications can be found."""
        payment_request1 = PaymentRequestFactory()
        payment_request2 = PaymentRequestFactory()
        
        EmailNotification.objects.create(
            payment_request=payment_request1,
            recipient_email='user1@example.com',
            subject='Test1',
            email_body_text='Body1',
            status='pending'
        )
        EmailNotification.objects.create(
            payment_request=payment_request2,
            recipient_email='user2@example.com',
            subject='Test2',
            email_body_text='Body2',
            status='sent'
        )
        
        pending = EmailNotification.objects.filter(status='pending')
        assert pending.count() == 1
        assert pending.first().recipient_email == 'user1@example.com'
    
    def test_failed_notifications_can_be_retried(self):
        """Test that failed notifications can be retried."""
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='user@example.com',
            subject='Test',
            email_body_text='Body',
            status='failed'
        )
        
        failed = EmailNotification.objects.filter(status='failed')
        assert failed.exists()
        
        # Retry by marking as pending again
        notification.status = 'pending'
        notification.save()
        notification.refresh_from_db()
        
        assert notification.status == 'pending'
    
    def test_bounced_notifications_not_retried(self):
        """Test that bounced emails are not in pending queue."""
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='bounced@example.com',
            subject='Test',
            email_body_text='Body',
            status='bounced'
        )
        
        pending = EmailNotification.objects.filter(status='pending')
        assert notification not in pending


@pytest.mark.django_db
class TestEmailValidation(TestCase):
    """Test email validation edge cases."""
    
    def test_email_notification_with_empty_body(self):
        """Test that email can have empty body."""
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='user@example.com',
            subject='Test',
            email_body_text=''
        )
        
        assert notification.email_body_text == ''
    
    def test_email_notification_with_long_subject(self):
        """Test that email can have long subject (up to 255 chars)."""
        long_subject = 'A' * 255
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='user@example.com',
            subject=long_subject,
            email_body_text='Body'
        )
        
        assert len(notification.subject) == 255
    
    def test_email_error_message_stored(self):
        """Test that error messages are properly stored."""
        notification = EmailNotification.objects.create(
            payment_request=PaymentRequestFactory(),
            recipient_email='user@example.com',
            subject='Test',
            email_body_text='Body'
        )
        
        error_details = 'SMTP server connection failed: Connection refused on port 25'
        notification.mark_failed(error_details)
        notification.refresh_from_db()
        
        assert notification.error_message == error_details
