from .models import AuditEvent

def record_audit(actor, action, instance=None, details=None):
    """Write a minimal audit event; avoid storing credentials or sensitive payloads."""
    AuditEvent.objects.create(
        actor=actor if getattr(actor, 'is_authenticated', False) else None,
        action=action[:100],
        entity_type=instance.__class__.__name__ if instance is not None else '',
        entity_id=str(instance.pk) if instance is not None and instance.pk else '',
        details=details or {},
    )
