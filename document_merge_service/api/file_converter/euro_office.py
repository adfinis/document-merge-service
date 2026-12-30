import requests
from django.conf import settings
from rest_framework.exceptions import ValidationError


def convert(file_contents, filename, **kwargs):
    form_data = {}
    if settings.EURO_OFFICE_LANGUAGE:
        form_data["lang"] = settings.EURO_OFFICE_LANGUAGE
    if settings.EURO_OFFICE_PDF_A:
        form_data["PDFVer"] = "PDF/A"

    result = requests.post(
        f"{settings.EURO_OFFICE_URL.rstrip('/')}/cool/convert-to/pdf",
        data=form_data,
        files={"data": (filename, file_contents)},
        timeout=settings.EURO_OFFICE_TIMEOUT,
        allow_redirects=False,
    )
    result.raise_for_status()

    if result.status_code != 200 or not result.content.startswith(b"%PDF-"):
        raise ValidationError(f"Failed to convert {filename} to a PDF")

    return result.content
