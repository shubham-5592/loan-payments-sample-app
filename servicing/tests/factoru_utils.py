import factory
from factory.django import DjangoModelFactory
from django.contrib.auth.models import User
from django.utils import timezone
from decimal import Decimal
import uuid

from ..models import RelatedParty, Loan, PaymentRequest, PaymentHistory


class UserFactory(DjangoModelFactory):
    """Factory for creating test User instances."""
    
    class Meta:
        model = User
    
    username = factory.Sequence(lambda n: f"testuser{n}")
    email = factory.Sequence(lambda n: f"testuser{n}@example.com")
    first_name = factory.Faker('first_name')
    last_name = factory.Faker('last_name')
    is_active = True
    
    @classmethod
    def create(cls, **kwargs):
        """Override to set password securely."""
        user = super().create(**kwargs)
        user.set_password('testpass123')
        user.save()
        return user


class RelatedPartyFactory(DjangoModelFactory):
    """Factory for creating test RelatedParty instances."""
    
    class Meta:
        model = RelatedParty
    
    id = factory.LazyFunction(uuid.uuid4)
    first_name = factory.Faker('first_name')
    last_name = factory.Faker('last_name')
    email = factory.Faker('email')
    phone = factory.LazyFunction(lambda: factory.Faker._get_faker().phone_number()[:20])
    user = factory.SubFactory(UserFactory)


class LoanFactory(DjangoModelFactory):
    """Factory for creating test Loan instances."""
    
    class Meta:
        model = Loan
    
    id = factory.LazyFunction(uuid.uuid4)
    loan_number = factory.Sequence(lambda n: f"LOAN-{n:06d}")
    approved_amount = Decimal('100000.00')
    disbursed_amount = Decimal('100000.00')
    outstanding_amount = Decimal('95000.00')
    loan_payment_amount = Decimal('5000.00')
    payment_due_date = factory.LazyFunction(
        lambda: timezone.now().date() + timezone.timedelta(days=30)
    )
    contact = factory.SubFactory(RelatedPartyFactory)


class PaymentRequestFactory(DjangoModelFactory):
    """Factory for creating test PaymentRequest instances."""
    
    class Meta:
        model = PaymentRequest
    
    id = factory.LazyFunction(uuid.uuid4)
    payment_implementation = 'stripe'
    payment_mode = 'ach'
    payment_amount = Decimal('5000.00')
    status = 'initiated'
    payment_frequency = 'one_time'
    loan = factory.SubFactory(LoanFactory)
    payment_date = factory.LazyFunction(
        lambda: timezone.now().date() + timezone.timedelta(days=7)
    )
    request_raised_by = factory.LazyAttribute(lambda o: o.loan.contact.user)
    created = factory.LazyFunction(timezone.now)


class PaymentHistoryFactory(DjangoModelFactory):
    """Factory for creating test PaymentHistory instances."""
    
    class Meta:
        model = PaymentHistory
    
    id = factory.LazyFunction(uuid.uuid4)
    payment_amount = Decimal('5000.00')
    processed_at = factory.LazyFunction(timezone.now)
    payment_request = factory.SubFactory(PaymentRequestFactory)
    loan = factory.LazyAttribute(lambda o: o.payment_request.loan)