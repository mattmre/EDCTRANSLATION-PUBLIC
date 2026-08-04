"""EDC_TRANSLATION package."""

from typing import Any

from edc_translation.models import (
    DocumentTranslation,
    EngineCapability,
    PageTranslation,
    SpanTranslation,
    TranslationRequest,
)


def translate_document_bundle(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """Lazily enter the service layer without creating package import cycles."""

    from edc_translation.service import translate_document_bundle as _translate

    return _translate(*args, **kwargs)

__all__ = [
    "DocumentTranslation",
    "EngineCapability",
    "PageTranslation",
    "SpanTranslation",
    "TranslationRequest",
    "translate_document_bundle",
]
