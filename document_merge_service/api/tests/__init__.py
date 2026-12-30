from document_merge_service.api.file_converter import ENGINES

_ENGINE_NAMES = tuple(key.replace("-", "_") for key in ENGINES)
PDF_ENGINE_FIXTURES = tuple(f"{name}_engine" for name in _ENGINE_NAMES)
PDF_ENGINE_URL_FIXTURES = tuple(f"{name}_url" for name in _ENGINE_NAMES)
