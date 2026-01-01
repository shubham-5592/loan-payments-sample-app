from rest_framework.permissions import BasePermission


class IsRelatedPartyOwner(BasePermission):
    """
    Allows access only if the authenticated user owns the RelatedParty.
    Staff users are allowed.
    """
    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True
        return obj.user == request.user


class IsLoanOwner(BasePermission):
    """
    Allows access only if the authenticated user owns the loan
    via the related party.
    Staff users are allowed.
    """
    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True
        return obj.contact.user == request.user


class IsPaymentRequestCreator(BasePermission):
    """
    Allows access only if the authenticated user created the PaymentRequest.
    Staff users are allowed.
    """
    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True
        return obj.request_raised_by == request.user
