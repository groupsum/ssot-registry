"""Public API probe copied outside the workspace for wheel and sdist checks."""

from typing import assert_type

from ssot_pack_contracts import normalize_document_kind

kind = assert_type(normalize_document_kind("specs"), str)
assert kind == "spec"
