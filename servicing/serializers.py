from rest_framework import serializers
from .models import RelatedParty, Loan, PaymentRequest, PaymentHistory


class RelatedPartySerializer(serializers.ModelSerializer):
    """Serializer for RelatedParty model"""
    email = serializers.EmailField(required=True, allow_null=False)  # added to validate email format
    first_name = serializers.CharField(
        allow_blank=False,
        trim_whitespace=True
    )
    last_name = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True
    )
    class Meta:
        model = RelatedParty
        fields = ['id', 'first_name', 'last_name', 'email', 'phone', 'user']
        read_only_fields = ['id', 'user']


class LoanSerializer(serializers.ModelSerializer):
    """Serializer for Loan model"""
    contact_name = serializers.SerializerMethodField()
    
    class Meta:
        model = Loan
        fields = [
            'id', 'loan_number', 'approved_amount', 'disbursed_amount',
            'outstanding_amount', 'loan_payment_amount', 'payment_due_date',
            'contact', 'contact_name'
        ]
        read_only_fields = ['id']
    
    def get_contact_name(self, obj):
        return f"{obj.contact.first_name} {obj.contact.last_name}"


# Added separate serializers for create and read operations for PaymentRequest to clarify intent and future customizations
class LoanPaymentRequestReadSerializer(serializers.ModelSerializer):
    """Serializer for reading PaymentRequest model for the API /loans"""
    loan_number = serializers.CharField(source='loan.loan_number', read_only=True)
    raised_by_username = serializers.CharField(source='request_raised_by.username',read_only=True)

    class Meta:
        model = PaymentRequest
        fields = [
            'id',
            'payment_implementation',
            'payment_mode',
            'payment_amount',
            'status',
            'status_changed_at',
            'payment_frequency',
            'loan',
            'loan_number',
            'payment_date',
            'next_payment_date',
            'created',
            'request_raised_by',
            'raised_by_username',
        ]


class LoanPaymentRequestCreateSerializer(serializers.ModelSerializer):
    """Serializer for Creating PaymentRequest model for the API /loans"""
    loan_number = serializers.CharField(source='loan.loan_number', read_only=True)
    raised_by_username = serializers.CharField(source='request_raised_by.username',read_only=True)
    class Meta:
        model = PaymentRequest
        fields = [
            'id',
            'payment_implementation',
            'payment_mode',
            'payment_amount',
            'status',
            'status_changed_at',
            'payment_frequency',
            'loan',
            'loan_number',
            'payment_date',
            'next_payment_date',
            'created',
            'request_raised_by',
            'raised_by_username',
        ]
        # Added request_raised_by to read_only_fields to prevent wrong users raising requests and stat
        read_only_fields = ["id", "created", "loan", "request_raised_by", "status", "status_changed_at"]
    
    
    def validate(self, attrs):
        """
        Ensuring the user has permission to create a payment request for the loan
        and that the payment amount is valid.
        """
        request = self.context.get('request')
        loan = attrs.get('loan')
        payment_amount = attrs.get('payment_amount')

        # Seralizer is used for both create and update operations, so need to check for None
        if not loan or payment_amount is None:
            return attrs

        # Ownership check
        if request and not request.user.is_staff:
            if loan.contact.user != request.user:
                raise serializers.ValidationError(
                    'You do not have permission to create payment requests for this loan.'
                )

        # Negative Amount validation
        if payment_amount <= 0:
            raise serializers.ValidationError({
                'payment_amount': 'Payment amount must be greater than zero.'
            })

        # Outstanding Amount validation
        if payment_amount > loan.outstanding_amount:
            raise serializers.ValidationError({
                'payment_amount':
                    'Payment amount cannot exceed the loan outstanding amount.'
            })
        return attrs


class LoanPaymentWebhookSerializer(serializers.Serializer):
    """Serializer for processing payment webhook payload for the API /loans"""
    payment_request_id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=['processing', 'completed'])
    status_changed_at = serializers.DateTimeField()


class LoanPaymentHistorySerializer(serializers.ModelSerializer):
    """Serializer for PaymentHistory model for the API /loans"""
    loan_number = serializers.CharField(source='loan.loan_number', read_only=True)
    payment_request_id = serializers.UUIDField(source='payment_request.id', read_only=True)
    
    class Meta:
        model = PaymentHistory
        fields = [
            'id', 'payment_amount', 'processed_at', 'payment_request',
            'payment_request_id', 'loan', 'loan_number'
        ]
        read_only_fields = ['id', 'processed_at']


class PaymentRequestSerializer(serializers.ModelSerializer):
    """Serializer for reading PaymentRequest model  for the API /paymentrequests"""
    loan_number = serializers.CharField(source='loan.loan_number', read_only=True)
    raised_by_username = serializers.CharField(source='request_raised_by.username',read_only=True)

    class Meta:
        model = PaymentRequest
        fields = [
            'id',
            'payment_implementation',
            'payment_mode',
            'payment_amount',
            'status',
            'status_changed_at',
            'payment_frequency',
            'loan',
            'loan_number',
            'payment_date',
            'next_payment_date',
            'created',
            'request_raised_by',
            'raised_by_username',
        ]


class PaymentHistorySerializer(serializers.ModelSerializer):
    """Serializer for PaymentHistory model"""
    loan_number = serializers.CharField(source='loan.loan_number', read_only=True)
    payment_request_id = serializers.UUIDField(source='payment_request.id', read_only=True)
    
    class Meta:
        model = PaymentHistory
        fields = [
            'id', 'payment_amount', 'processed_at', 'payment_request',
            'payment_request_id', 'loan', 'loan_number'
        ]
        read_only_fields = ['id', 'processed_at']
