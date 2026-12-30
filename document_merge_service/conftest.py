from io import BytesIO

import pytest
import requests
import sentry_sdk
from django.core.cache import cache
from django.core.files.storage import DefaultStorage
from pytest_factoryboy import register
from rest_framework.test import APIClient

from document_merge_service.api import engines, factories, models
from document_merge_service.api.data import django_file

from .api.authentication import AnonymousUser
from .sentry import sentry_init

register(factories.TemplateFactory)


class TestUser(AnonymousUser):
    def __init__(self, username=None, groups=None):
        self.username = username if username else "admin"
        self.groups = groups or []

    @property
    def is_authenticated(self):
        return True


@pytest.fixture(scope="function", autouse=True)
def _autoclear_cache():
    cache.clear()


@pytest.fixture
def admin_groups():
    return ["admin"]


@pytest.fixture
def admin_user(admin_groups):
    return TestUser(groups=admin_groups)


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def admin_client(db, admin_user):
    client = APIClient()
    client.force_authenticate(user=admin_user)
    return client


@pytest.fixture
def gotenberg_url(settings):
    """Select Gotenberg and return its conversion URL for mocked requests."""
    settings.PDF_CONVERSION_ENGINE = "gotenberg"
    settings.GOTENBERG_URL = "http://gotenberg:8080"

    return "http://gotenberg:8080/forms/libreoffice/convert"


@pytest.fixture
def euro_office_url(settings):
    """Select Euro-Office and return its conversion URL for mocked requests."""
    settings.PDF_CONVERSION_ENGINE = "euro-office"
    settings.EURO_OFFICE_URL = "http://euro-office:8080"

    return "http://euro-office:8080/cool/convert-to/pdf"


def _require_pdf_engine(engine, health_url):
    try:
        requests.get(health_url, timeout=2)
    except requests.ConnectionError:  # pragma: no cover
        pytest.skip(f"{engine} is unavailable at {health_url}")


@pytest.fixture
def gotenberg_engine(settings):
    settings.PDF_CONVERSION_ENGINE = "gotenberg"
    _require_pdf_engine("gotenberg", f"{settings.GOTENBERG_URL}/health")


@pytest.fixture
def euro_office_engine(settings):
    settings.PDF_CONVERSION_ENGINE = "euro-office"
    _require_pdf_engine(
        "euro-office", f"{settings.EURO_OFFICE_URL.rstrip('/')}/healthcheck"
    )


@pytest.fixture
def mock_filefield_name_validation(mocker):
    mocker.patch(
        "django.db.models.fields.files.validate_file_name",
        side_effect=lambda name, *args, **kwargs: name,
    )


@pytest.fixture
def docx_template_with_placeholder(admin_client, template):
    """Return a factory function to build a docx template with a given placeholder."""
    template.engine = models.Template.DOCX_TEMPLATE
    template.template = django_file("docx-template.docx")
    template.save()

    def make_template(placeholder):
        engine = engines.get_engine(template.engine, template.template)
        binary = BytesIO()
        engine.merge({"test": placeholder}, binary)
        binary.seek(0)
        template.template.save("foo.docx", binary)
        template.save()
        DefaultStorage().save(template.template.name, binary)
        return template

    return make_template


@pytest.fixture
def sentry_mock(mocker):
    sentry_init("https://SomePublicKey@0.ingest.sentry.io/0", "test", 0.01, False)

    with sentry_sdk.isolation_scope() as scope:
        client = scope.get_client()
        transport = mocker.MagicMock()

        mocker.patch.object(client, "transport", new=transport)

        return transport
