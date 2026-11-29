"""Explicit tracing that avoids recording raw exception messages."""
from contextlib import contextmanager

import mlflow


@contextmanager
def metadata_span(name):
    with mlflow.start_span(name=name) as span:
        try:
            yield span
        except Exception as error:
            span.set_attribute("error_type", type(error).__name__)
            # Suppress exception chaining before MLflow records the span event.
            raise RuntimeError(f"{name} failed") from None
