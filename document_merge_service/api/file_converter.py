import json

import requests
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from django.utils.timezone import now
from rest_framework import status
from rest_framework.exceptions import ValidationError

PDF_A_PROFILES = {
    "A1a": "PDF/A-1a",
    "A1b": "PDF/A-1b",
    "A2b": "PDF/A-2b",
    "A3b": "PDF/A-3b",
}

# Gotenberg's set-metadata stage uses these exact, case-sensitive JSON keys.
METADATA_KEYS = {
    key.lower(): key
    for key in (
        "title",
        "author",
        "subject",
        "keywords",
        "creator",
        "producer",
        "creationDate",
        "modDate",
    )
}


def _metadata(settings_metadata):
    """
    Normalize case-insensitive keys to Gotenberg's required casing.

    Reject unsupported keys and duplicates that differ only in case.
    """
    metadata = {}

    for key, value in settings_metadata.items():
        normalized_key = key.lower()
        if normalized_key not in METADATA_KEYS:
            raise ImproperlyConfigured(
                f"Unsupported Gotenberg PDF metadata key: {key}. "
                f"Supported keys: {', '.join(METADATA_KEYS.values())}."
            )
        if METADATA_KEYS[normalized_key] in metadata:
            raise ImproperlyConfigured(f"Duplicate Gotenberg PDF metadata key: {key}.")
        metadata[METADATA_KEYS[normalized_key]] = value

    return metadata


def _pdf_date(value):
    """Format a datetime as a PDF date (e.g. ``D:20260101120000+00'00'``)."""
    offset = value.strftime("%z") or "+0000"
    return value.strftime("D:%Y%m%d%H%M%S") + offset[:3] + "'" + offset[3:] + "'"


def _stages(metadata, profiles, flatten):
    """Build the ordered post-processing stages for the Gotenberg 9 API."""
    stages = []
    if metadata:
        stages.append({"op": "set-metadata", **metadata})
    if flatten:
        stages.append({"op": "flatten-form"})
    if profiles:
        # Remediation must run last so later stages can't break conformance.
        profile = profiles[0] if len(profiles) == 1 else profiles
        stages.append({"op": "remediate", "profile": profile})
    return stages


class FileConverter:
    @staticmethod
    def convert(file_contents, filename, raise_on_residual=True):
        timestamp = now()

        metadata = {
            "creator": "document-merge-service",
            "creationDate": _pdf_date(timestamp),
            "modDate": _pdf_date(timestamp),
            **_metadata(settings.GOTENBERG_PDF_METADATA),
        }

        profiles = []
        if settings.GOTENBERG_PDF_A_FORMAT:
            profiles.append(PDF_A_PROFILES[settings.GOTENBERG_PDF_A_FORMAT])

        if settings.GOTENBERG_PDF_UA:
            profiles.append("PDF/UA-1")

        form_data = {
            "exportFormFields": "true"
            if settings.GOTENBERG_EXPORT_FORM_FIELDS
            else "false",
            "stages": json.dumps(
                _stages(
                    metadata,
                    profiles,
                    settings.GOTENBERG_PDF_FLATTEN,
                )
            ),
        }
        if settings.GOTENBERG_PDF_UA:
            form_data["nativePdfua"] = "PDF/UA-1"

        try:
            result = requests.post(
                f"{settings.GOTENBERG_URL}/forms/libreoffice/convert",
                data=form_data,
                files={"files": (filename, file_contents)},
                timeout=settings.GOTENBERG_TIMEOUT,
            )
            result.raise_for_status()

            residual = int(result.headers.get("Gotenberg-Remediation-Residual", 0))
            if raise_on_residual and residual > 0:
                raise ValidationError(
                    f"Failed to convert {filename} to a PDF: "
                    f"{residual} PDF conformance violations remain"
                )

            return HttpResponse(
                content=result.content,
                status=status.HTTP_200_OK,
                content_type="application/pdf",
            )
        except requests.RequestException as exc:
            raise ValidationError(f"Failed to convert {filename} to a PDF") from exc
