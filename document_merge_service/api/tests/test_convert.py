import io
import json

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.http.multipartparser import MultiPartParser
from django.urls import reverse
from rest_framework import status

from document_merge_service.api.data import django_file
from document_merge_service.api.file_converter import FileConverter


def parse_request(request):
    return MultiPartParser(
        {
            "CONTENT_TYPE": request.headers["content-type"],
            "CONTENT_LENGTH": request.headers["content-length"],
        },
        io.BytesIO(request.body),
        [],
        "utf-8",
    ).parse()


@pytest.fixture
def gotenberg_url(settings):
    return f"{settings.GOTENBERG_URL}/forms/libreoffice/convert"


@pytest.mark.freeze_time("2026-01-16 14:43")
@pytest.mark.parametrize("with_options", [True, False])
@pytest.mark.parametrize(
    "filename,target_filename",
    [
        ("docx-template.docx", "docx-template.pdf"),
        ("2023.test.test.docx-template.docx", "2023.test.test.docx-template.pdf"),
    ],
)
def test_convert(
    db,
    client,
    filename,
    gotenberg_url,
    requests_mock,
    target_filename,
    settings,
    with_options,
):
    if with_options:
        settings.GOTENBERG_PDF_METADATA = {
            "author": "custom-test",
            "creator": "override!",
            "CreationDate": "D:20250101120000Z",
            "ModDate": "D:20250102120000Z",
        }
        settings.GOTENBERG_TIMEOUT = 12.5
        settings.GOTENBERG_PDF_A_FORMAT = "A2b"
        settings.GOTENBERG_PDF_UA = True
        settings.GOTENBERG_PDF_FLATTEN = True
        settings.GOTENBERG_EXPORT_FORM_FIELDS = False

    requests_mock.post(
        gotenberg_url,
        status_code=status.HTTP_200_OK,
        content=django_file("test-pdf.pdf").read(),
    )

    response = client.post(
        reverse("convert"),
        data={"file": django_file(filename).file, "target_format": "pdf"},
        format="multipart",
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.headers.get("Content-Type") == "application/pdf"
    assert (
        response.headers.get("Content-Disposition")
        == f'attachment; filename="{target_filename}"'
    )

    data, _ = parse_request(requests_mock.last_request)
    data = data.dict()
    assert requests_mock.last_request.timeout == (12.5 if with_options else 30)
    stages = json.loads(data["stages"])
    metadata = stages[0]

    if with_options:
        assert metadata == {
            "op": "set-metadata",
            "creationDate": "D:20250101120000Z",
            "creator": "override!",
            "modDate": "D:20250102120000Z",
            "author": "custom-test",
        }
        assert stages[1] == {"op": "flatten-form"}
        assert stages[2] == {
            "op": "remediate",
            "profile": ["PDF/A-2b", "PDF/UA-1"],
        }
        assert len(stages) == 3
        assert data["nativePdfua"] == "PDF/UA-1"
        assert data["exportFormFields"] == "false"
    else:
        assert metadata == {
            "op": "set-metadata",
            "creationDate": "D:20260116144300+00'00'",
            "creator": "document-merge-service",
            "modDate": "D:20260116144300+00'00'",
        }
        assert len(stages) == 1
        assert "nativePdfua" not in data
        assert data["exportFormFields"] == "true"


@pytest.mark.parametrize(
    "metadata,error",
    [
        ({"invalid": "value"}, "Unsupported Gotenberg PDF metadata key: invalid"),
        (
            {"CreationDate": "D:20250101120000Z", "creationdate": "D:20250102120000Z"},
            "Duplicate Gotenberg PDF metadata key: creationdate",
        ),
    ],
)
def test_invalid_metadata(settings, metadata, error):
    settings.GOTENBERG_PDF_METADATA = metadata

    with pytest.raises(ImproperlyConfigured, match=error):
        FileConverter.convert(b"contents", "test.docx")


def test_incorrect_file_type(db, client):
    url = reverse("convert")
    file_to_convert = django_file("invalid-template.xlsx")

    data = {"file": file_to_convert.file, "target_format": "pdf"}
    response = client.post(url, data=data, format="multipart")

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.parametrize(
    "gotenberg_status",
    [status.HTTP_400_BAD_REQUEST, status.HTTP_502_BAD_GATEWAY],
)
def test_gotenberg_error(db, client, gotenberg_url, requests_mock, gotenberg_status):
    requests_mock.post(gotenberg_url, status_code=gotenberg_status)

    response = client.post(
        reverse("convert"),
        data={"file": django_file("docx-template.docx").file, "target_format": "pdf"},
        format="multipart",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == ["Failed to convert docx-template.docx to a PDF"]


def test_remediation_residual(db, client, gotenberg_url, requests_mock):
    requests_mock.post(
        gotenberg_url,
        status_code=status.HTTP_200_OK,
        headers={"Gotenberg-Remediation-Residual": "2"},
    )

    response = client.post(
        reverse("convert"),
        data={"file": django_file("docx-template.docx").file, "target_format": "pdf"},
        format="multipart",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == [
        "Failed to convert docx-template.docx to a PDF: "
        "2 PDF conformance violations remain"
    ]


def test_remediation_residual_allowed(db, client, gotenberg_url, requests_mock):
    content = django_file("test-pdf.pdf").read()
    requests_mock.post(
        gotenberg_url,
        status_code=status.HTTP_200_OK,
        headers={"Gotenberg-Remediation-Residual": "2"},
        content=content,
    )

    response = client.post(
        reverse("convert"),
        data={
            "file": django_file("docx-template.docx").file,
            "target_format": "pdf",
            "raise_on_residual": "false",
        },
        format="multipart",
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.headers["Content-Type"] == "application/pdf"
    assert response.content == content
