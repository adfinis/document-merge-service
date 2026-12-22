# Migration from v10 to v11

In DMS version 11, the Gotenberg dependency has been upgraded from 8 to 9. If
you run your own Gotenberg instance, upgrade it to 9 as well.

Changes to be aware of:

- The `PDFENGINES_DISABLE_ROUTES` environment variable has been renamed to
  `PDF_DISABLE_ROUTES`.
- `GOTENBERG_PDF_METADATA` keys are matched case-insensitively (e.g. both
  `Author` and `author` work) and normalized to Gotenberg's required casing.
  Only the standard PDF metadata fields are supported: `Author`, `Title`,
  `Subject`, `Creator`, `Producer`, `Keywords`, `CreationDate`, `ModDate`.
  Unsupported and duplicate keys are rejected. Custom date values must use the
  PDF date format, such as `D:20250101120000Z`.
- `GOTENBERG_PDF_A_FORMAT` additionally accepts `A1b`.
- PDF/A and PDF/UA conversion now uses Gotenberg's native conformance
  validation, which is stricter than the LibreOffice export used before.

---

# Migration from v5 to v6

**Warning**

The `group` attribute will be removed from the Template model.
A suggested migration would be to move the value to `meta` before migrating.

---

The previous pre-defined permission and visibility system was removed in favour of [dgap](https://github.com/adfinis/django-generic-api-permissions).

The integration of `OIDC_GROUPS_API` and `OIDC_GROUPS_API_JSONPATH` was removed with it.
Because every consuming app can now define its own way to handle the permissions.

Example Permissions:

```python
import requests
from rest_framework import exceptions
from generic_permissions.permissions import object_permission_for

from document_merge_service.api.models import Template


class CustomPermission:
    """
    Current settings and how to refactor them
    OIDC_GROUPS_API = "https://example.com/users/{sub}/group"
    OIDC_GROUPS_API_JSONPATH = "$$.included[?(@.type=='services')].id"
    """
    @object_permission_for(Template)
    def has_object_permission_template(self, request, instance):
        uri = "https://example.com/users/{sub}/group"
        # extract header
        token = request.headers["AUTHORIZATION"]

        # previously OIDC_GROUPS_API
        groups_api = f"https://example.com/users/{request.user.username}/group"

        response = requests.get(
            groups_api, verify=True, headers={"authorization": token}
        )
        try:
            response.raise_for_status()
        except requests.HTTPError as e:
            raise exceptions.AuthenticationFailed(
                f"Retrieving groups from {uri} "
                f"failed with error '{str(e)}'."
            )

        result = response.json()

        # previously OIDC_GROUPS_API_JSONPATH was used here to extract the group from the response
        for data in result["included"]:
            if data.type == "services"
                groups = data.id

        return instance.meta["group"] in groups
```

After creating the permission configure it as environment variable in your `docker-compose.yml` file:

```yaml
services:
  document-merge-service:
    image: ghcr.io/adfinis/document-merge-service:latest
    environment:
      - DMS_PERMISSION_CLASSES=document_merge_service.extensions.permissions.CustomPermission
    volumes:
      - ./permissions.py:/app/document_merge_service/extensions/permissions.py
```

Example Visibility:

```python
from django.db.models import Q
from generic_permissions.visibilities import filter_queryset_for

from document_merge_service.api.models import Template


class CustomVisibility:
    """Example Visibility class to replicate previous behaviour."""

    @filter_queryset_for(Template)
    def filter_templates(self, queryset, request):
        queryset = queryset.filter(
            Q(meta__group__in=self.request.user.groups or [])
            | Q(meta__group__isnull=True)
        )

        return queryset
```

After creating the visibility configure it as environment variable in your `docker-compose.yml` file:

```yaml
services:
  document-merge-service:
    image: ghcr.io/adfinis/document-merge-service:latest
    environment:
      - DMS_VISIBILITY_CLASSES=document_merge_service.extensions.visibilities.CustomVisibility
    volumes:
      - ./visibilities.py:/app/document_merge_service/extensions/visibilities.py
```
