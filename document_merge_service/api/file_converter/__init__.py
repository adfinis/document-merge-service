import requests
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from rest_framework.exceptions import ValidationError

from . import euro_office, gotenberg

ENGINES = {
    "gotenberg": gotenberg.convert,
    "euro-office": euro_office.convert,
}


class FileConverter:
    @staticmethod
    def convert(file_contents, filename, **kwargs):
        try:
            convert = ENGINES[settings.PDF_CONVERSION_ENGINE]
        except KeyError as exc:
            raise ImproperlyConfigured(
                f"Unknown PDF_CONVERSION_ENGINE: {settings.PDF_CONVERSION_ENGINE}. "
                f"Supported engines: {', '.join(ENGINES)}."
            ) from exc

        try:
            pdf = convert(file_contents, filename, **kwargs)
        except requests.RequestException as exc:
            raise ValidationError(f"Failed to convert {filename} to a PDF") from exc

        return HttpResponse(pdf, content_type="application/pdf")
