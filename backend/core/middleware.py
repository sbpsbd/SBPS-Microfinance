import logging
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)

class APIAuditMiddleware(MiddlewareMixin):
    """Capture API mutation metadata after authentication; never log request bodies."""
    def process_response(self, request, response):
        if not request.path.startswith('/api/') or request.method in ('GET', 'HEAD', 'OPTIONS'):
            return response
        try:
            from .models import AuditEvent
            user = getattr(request, 'user', None)
            actor = user if getattr(user, 'is_authenticated', False) else None
            AuditEvent.objects.create(
                actor=actor,
                action='api.request.' + request.method.lower(),
                entity_type='HTTP',
                entity_id=request.path[:100],
                details={'status_code': response.status_code, 'method': request.method},
            )
        except Exception:
            # Audit failure must be visible to operators; do not silently discard it.
            logger.exception('Unable to persist API mutation audit event')
        return response
