"""Versions written by the current workspace runtime."""

WORKSPACE_SCHEMA_VERSION = "2"
CATALOG_SCHEMA_VERSION = "1"
PROOF_SCHEMA_VERSION = "1"


def workspace_artifact_formats() -> dict[str, str]:
    return {"catalog": CATALOG_SCHEMA_VERSION, "proof": PROOF_SCHEMA_VERSION}
