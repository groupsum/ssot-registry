from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version

from .api import (
    InvalidPackManifestError,
    InvalidPackMetadataError,
    PackContractError,
    PackDocumentEntry,
    PackMetadata,
    UnsupportedDocumentKindError,
    bind_pack_contract,
    get_packaged_document_entry,
    list_packaged_document_ids,
    load_document_manifest,
    load_pack_manifest,
    load_pack_metadata,
    load_pack_schema_version,
    normalize_document_kind,
    read_packaged_document_bytes,
    read_packaged_document_text,
    validate_pack_document_entry,
    validate_pack_metadata,
)

__ssot_package_name__ = "ssot-pack-contracts"

try:
    __version__ = package_version(__ssot_package_name__)
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = [
    "InvalidPackManifestError",
    "InvalidPackMetadataError",
    "PackContractError",
    "PackDocumentEntry",
    "PackMetadata",
    "UnsupportedDocumentKindError",
    "__ssot_package_name__",
    "__version__",
    "bind_pack_contract",
    "get_packaged_document_entry",
    "list_packaged_document_ids",
    "load_document_manifest",
    "load_pack_manifest",
    "load_pack_metadata",
    "load_pack_schema_version",
    "normalize_document_kind",
    "read_packaged_document_bytes",
    "read_packaged_document_text",
    "validate_pack_document_entry",
    "validate_pack_metadata",
]
