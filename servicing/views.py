from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import RelatedParty, Loan, PaymentRequest, PaymentHistory, WebhookRequest
from .serializers import (
    RelatedPartySerializer,
    LoanSerializer,
    PaymentRequestSerializer,
    PaymentHistorySerializer,
    LoanPaymentRequestCreateSerializer,
    LoanPaymentRequestReadSerializer,
    LoanPaymentWebhookSerializer,
    LoanPaymentHistorySerializer
)
from .constants import PaymentImplementationChoices, PaymentModeChoices, StatusChoices
from .permissions import IsRelatedPartyOwner, IsLoanOwner, IsPaymentRequestCreator
from .utils.webhook_utils import validate_auth, WebhookAuthenticationError
from django.db import transaction
from .utils.payment_utils import process_payment
from .utils.audit_utils import audit_log
from .constants import AuditEventType
import logging

logger = logging.getLogger(__name__)


class RelatedPartyViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing Related Parties.
    Provides CRUD operations for related parties.
    """
    queryset = RelatedParty.objects.all()
    serializer_class = RelatedPartySerializer
    permission_classes = [permissions.IsAuthenticated, IsRelatedPartyOwner]
    
    def get_queryset(self):
        """Filter to show only related parties for the authenticated user"""
        user = self.request.user
        if user.is_staff:
            return RelatedParty.objects.all()
        return RelatedParty.objects.filter(user=user)

    # added this to make sure the owner themselves are making changes to their details
    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class LoanViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing Loans.
    Provides CRUD operations for loans.
    """
    queryset = Loan.objects.all()
    serializer_class = LoanSerializer
    permission_classes = [permissions.IsAuthenticated, IsLoanOwner]
    
    def get_queryset(self):
        """Filter to show only loans for the authenticated user's contacts"""
        user = self.request.user
        if user.is_staff:
            return Loan.objects.all()
        return Loan.objects.filter(contact__user=user)
    
    @action(detail=True, methods=['get'])
    def payment_requests(self, request, pk=None):
        """Get all payment requests for this loan"""
        loan = self.get_object()
        payment_requests = loan.payment_requests.all()
        serializer = LoanPaymentRequestReadSerializer(payment_requests, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def initiate_payment_request(self, request, pk=None):
        """Process a payment for this loan: create a PaymentRequest and return it"""
        loan = self.get_object()
        data = request.data.copy()
        data['loan'] = str(loan.id)  # Ensure the loan is set correctly
        serializer = LoanPaymentRequestCreateSerializer(
            data=data,
            context={'request': request},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        payment_request = serializer.save(
            loan=loan,
            request_raised_by=request.user,
            payment_implementation=request.data.get('payment_implementation', PaymentImplementationChoices.STRIPE),
            payment_mode=request.data.get('payment_mode', PaymentModeChoices.ACH),
            status=StatusChoices.INITIATED,
        )

        return Response(
            LoanPaymentRequestCreateSerializer(payment_request).data,
            status=status.HTTP_201_CREATED,
        )
    
    @action(detail=True, methods=['get'])
    def payment_history(self, request, pk=None):
        """Get payment history for this loan"""
        loan = self.get_object()
        history = loan.payment_histories.all()
        serializer = LoanPaymentHistorySerializer(history, many=True)
        return Response(serializer.data)
    
    # Assume that this endpoint is called by the external payment processor webhook
    # Not applying permission classes here as this endpoint is called by the external service.
    @action(detail=True, methods=['post'], url_path='payment-webhook', authentication_classes=[],permission_classes=[])
    def payment_webhook(self, request, pk=None):
        """Webhook endpoint to update payment request status to processed (success)"""
        ip_addr = request.META.get('REMOTE_ADDR')
        # Log webhook received
        audit_log(
            event_type=AuditEventType.WEBHOOK_RECEIVED,
            entity_type='Loan',
            entity_id=pk,
            description=f"Webhook received for loan {pk}",
            details={
                'ip_address': ip_addr,
                'headers': dict(request.headers),
            },
            user_ip=ip_addr
        )
        logger.info(f"Webhook received for loan {pk}")
        try:
            is_duplicate, idempotency_key, payment_request_id = validate_auth(request=request, loan_id=pk, ip_addr=ip_addr)
            if is_duplicate:
                payment_request_obj = WebhookRequest.objects.get(request_key=idempotency_key).payment_request
                serializer = LoanPaymentWebhookSerializer(payment_request_obj)
                return Response(serializer.data, status=status.HTTP_200_OK)
            with transaction.atomic():
                payment_request_obj = process_payment(
                    idempotency_key=idempotency_key,
                    payment_request_id=payment_request_id,
                    loan_id=pk, 
                    payload=request.data
                )
            
        except WebhookAuthenticationError as exc:
            return Response({'detail': str(exc)}, status=exc.status_code)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        serializer = LoanPaymentWebhookSerializer(payment_request_obj)
        return Response(serializer.data, status=status.HTTP_200_OK)


class PaymentRequestViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing Payment Requests.
    Provides CRUD operations for payment requests.
    """
    queryset = PaymentRequest.objects.all()
    serializer_class = PaymentRequestSerializer
    permission_classes = [permissions.IsAuthenticated, IsPaymentRequestCreator]
    
    def get_queryset(self):
        """Filter to show only payment requests created by the authenticated user"""
        user = self.request.user
        if user.is_staff:
            return PaymentRequest.objects.all()
        return PaymentRequest.objects.filter(request_raised_by=user)
    
    def perform_create(self, serializer):
        """Set the request_raised_by to the current user"""
        serializer.save(request_raised_by=self.request.user)
    
    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        """Cancel a payment request"""
        payment_request = self.get_object()
        if payment_request.status in [StatusChoices.COMPLETED, StatusChoices.CANCELLED]:
            return Response(
                {'detail': 'Cannot cancel a completed or already cancelled request'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payment_request.status = StatusChoices.CANCELLED
        # Only update the status field
        payment_request.save(update_fields=['status'])
        return Response(self.get_serializer(payment_request).data)


class PaymentHistoryViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing Payment History.
    Provides CRUD operations for payment history records.
    """
    queryset = PaymentHistory.objects.all()
    serializer_class = PaymentHistorySerializer
    permission_classes = [permissions.IsAuthenticated]  # we do not need any furthere permission checks here because the filtering is done in get_queryset
    
    def get_queryset(self):
        """Filter to show only payment history for the authenticated user's loans"""
        user = self.request.user
        if user.is_staff:
            return PaymentHistory.objects.all()
        return PaymentHistory.objects.filter(loan__contact__user=user)

