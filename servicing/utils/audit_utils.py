from datetime import datetime, date
from decimal import Decimal
import uuid
from ..models import AuditLog


def audit_log(
    event_type,
    user=None,
    entity_type=None,
    entity_id=None,
    old_values=None,
    new_values=None,
    description=None,
    details=None,
    user_ip=None
):
    """
    Create an audit log entry.
    
    Args:
        event_type: Type of event (from AuditEventType)
        user: User who performed action (can be None for system events)
        entity_type: Type of entity affected ('Loan', 'PaymentRequest', etc.)
        entity_id: ID of affected entity
        old_values: Previous values (dict)
        new_values: New values (dict)
        description: Human-readable description
        details: Additional context (dict)
        user_ip: IP address of user (if applicable)
    
    Returns:
        AuditLog: Created audit log entry
    """
    
    changed_fields = None
    if old_values and new_values:
        # Track which fields changed
        changed_fields = [
            field for field in new_values.keys()
            if old_values.get(field) != new_values.get(field)
        ]
    
    return AuditLog.objects.create(
        event_type=event_type,
        user=user,
        user_ip=user_ip,
        entity_type=entity_type,
        entity_id=entity_id,
        old_values=make_json_safe(old_values),
        new_values=make_json_safe(new_values),
        changed_fields=changed_fields,
        description=description,
        details=details
    )


def get_model_diff(old, new, fields):
    """
    Compare selected fields on two model instances.

    Returns:
        (old_values, new_values, changed_fields)
    """
    old_values = {}
    new_values = {}
    changed_fields = []

    for field in fields:
        old_val = getattr(old, field)
        new_val = getattr(new, field)

        if old_val != new_val:
            old_values[field] = old_val
            new_values[field] = new_val
            changed_fields.append(field)

    return old_values, new_values, changed_fields


def cache_old_instance(sender, instance):
    if not instance.pk:
        return

    try:
        instance._old_instance = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        instance._old_instance = None


def json_safe(value):
    if isinstance(value, Decimal):
        return str(value)  # DO NOT convert to float (precision loss)
    if isinstance(value, (uuid.UUID,)):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def make_json_safe(data: dict) -> dict:
    if data is None: return data
    return {
        key: json_safe(value)
        for key, value in data.items()
    }