"""
RequestID middleware.

Attaches a unique request_id to every request so all log records
produced within the same HTTP request can be correlated.
"""

import uuid
import logging

logger = logging.getLogger("beevision.audit_logs")


class RequestIDMiddleware:
    """
    Adds a unique request_id to the request object and injects it into
    the logging context via a LogRecord factory so every log line
    produced during the request lifecycle carries the same ID.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = str(uuid.uuid4())
        request.request_id = request_id

        # Inject into logging context for the duration of this request
        old_factory = logging.getLogRecordFactory()

        def record_factory(*args, **kwargs):
            record = old_factory(*args, **kwargs)
            record.request_id = request_id
            return record

        logging.setLogRecordFactory(record_factory)

        try:
            response = self.get_response(request)
        finally:
            # Restore the original factory after the request completes
            logging.setLogRecordFactory(old_factory)

        response["X-Request-ID"] = request_id
        return response
