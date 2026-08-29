#!/usr/bin/env python3
"""Independent normative roster for the 722-unit Turkic access edition.

This module is deliberately code-pinned rather than inferred from the mutable
requirements or dependency-scope files. Changing the intended service,
community, role, unit, or downstream-evidence universe therefore changes a
reviewable control artifact and invalidates the dependency freeze head.
"""

from __future__ import annotations

from typing import Any


EXPECTED_REQUIRED_ROLES = (
    "normative_orthography",
    "reference_grammar",
    "authoritative_dictionary",
    "native_math_terminology",
    "math_textbook_or_monograph",
    "academic_prose",
    "corpus_or_frequency",
    "parallel_cross_language",
)

EXPECTED_SERVICE_CANONS = (
    {
        "canon_id": "CANON-UZ",
        "primary_tags": ("uz-Latn",),
        "required_additional_scripts": ("uz-Cyrl",),
        "shelf": "uz-Latn",
        "service_status": "required_service_canon",
    },
    {
        "canon_id": "CANON-KK",
        "primary_tags": ("kk-Cyrl",),
        "required_additional_scripts": ("kk-Latn",),
        "shelf": "kk-Cyrl",
        "service_status": "required_service_canon",
    },
    {
        "canon_id": "CANON-KY",
        "primary_tags": ("ky-Cyrl",),
        "required_additional_scripts": (),
        "shelf": "ky-Cyrl",
        "service_status": "required_service_canon",
    },
    {
        "canon_id": "CANON-AZ",
        "primary_tags": ("az-Latn",),
        "required_additional_scripts": ("az-Arab", "az-Cyrl"),
        "shelf": "az-Latn",
        "service_status": "required_service_canon",
    },
    {
        "canon_id": "CANON-TK",
        "primary_tags": ("tk-Latn",),
        "required_additional_scripts": ("tk-Cyrl",),
        "shelf": "tk-Latn",
        "service_status": "required_service_canon",
    },
    {
        "canon_id": "CANON-UG",
        "primary_tags": ("ug-Arab",),
        "required_additional_scripts": ("ug-Latn", "ug-Cyrl"),
        "shelf": "ug-Arab",
        "service_status": "required_service_canon",
    },
)

EXPECTED_COMMUNITY_BASELINES = (
    {
        "baseline_id": "BASELINE-CRH",
        "language_tags": ("crh-Latn", "crh-Cyrl"),
        "shelf": "community-baselines/BASELINE-CRH",
        "coverage_claim": "separate_evidence_required",
    },
    {
        "baseline_id": "BASELINE-AHISKA",
        "language_tags": ("tr-Ahiska",),
        "shelf": "community-baselines/BASELINE-AHISKA",
        "coverage_claim": "separate_evidence_required",
    },
    {
        "baseline_id": "BASELINE-GAG",
        "language_tags": ("gag-Latn",),
        "shelf": "community-baselines/BASELINE-GAG",
        "coverage_claim": "separate_evidence_required",
    },
    {
        "baseline_id": "BASELINE-IRQ-TKM",
        "language_tags": ("tr-IQ-Turkmen",),
        "shelf": "community-baselines/BASELINE-IRQ-TKM",
        "coverage_claim": "separate_evidence_required",
    },
    {
        "baseline_id": "BASELINE-SYR-TKM",
        "language_tags": ("tr-SY-Turkmen",),
        "shelf": "community-baselines/BASELINE-SYR-TKM",
        "coverage_claim": "separate_evidence_required",
    },
    {
        "baseline_id": "BASELINE-SOUTH-AZ",
        "language_tags": ("az-Arab",),
        "shelf": "community-baselines/BASELINE-SOUTH-AZ",
        "coverage_claim": "separate_evidence_required",
    },
)

EXPECTED_SERVICE_CANON_IDS = tuple(item["canon_id"] for item in EXPECTED_SERVICE_CANONS)
EXPECTED_BASELINE_IDS = tuple(item["baseline_id"] for item in EXPECTED_COMMUNITY_BASELINES)
EXPECTED_SUBJECT_KINDS = (
    "decision",
    "register_entry",
    "morpheme",
    "canonical_unit",
    "script_profile",
    "contrast",
    "qa_receipt",
    "admission_receipt",
    "artifact",
)
EXPECTED_OLP_IDENTIFIERS = tuple(f"OLP-{number:04d}" for number in range(1, 723))

# These are irreducible minima, not complete per-subject profiles. The frozen
# subject universe may strengthen them but may never weaken them.
MIN_DISTINCT_SERVICE_CANONS_BY_KIND = {
    "decision": 1,
    "register_entry": 6,
    "morpheme": 6,
    "canonical_unit": 6,
    "script_profile": 1,
    "contrast": 2,
    "qa_receipt": 6,
    "admission_receipt": 6,
    "artifact": 1,
}

REQUIRED_UPSTREAM_KIND_COUNTS = {
    "admission_receipt": {
        "canonical_unit": 1,
        "script_profile": 3,
        "contrast": 1,
        "qa_receipt": 2,
    }
}

LIVE_STATUS_POLICY = {
    "decision": ("active",),
    "register_entry": ("selected", "selected_"),
    "morpheme": ("selected", "selected_"),
    "script_profile": ("selected",),
    "canonical_unit": ("complete",),
    "contrast": ("complete", "pass", "admitted"),
    "qa_receipt": ("pass", "complete"),
    "admission_receipt": ("admission_ready", "pass", "complete"),
    "artifact": ("active", "current", "complete", "pass", "published"),
}


def _service_projection(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "canon_id": item.get("canon_id"),
        "primary_tags": tuple(item.get("primary_tags", [])),
        "required_additional_scripts": tuple(item.get("required_additional_scripts", [])),
        "shelf": item.get("shelf"),
        "service_status": item.get("service_status"),
    }


def _baseline_projection(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "baseline_id": item.get("baseline_id"),
        "language_tags": tuple(item.get("language_tags", [])),
        "shelf": item.get("shelf"),
        "coverage_claim": item.get("coverage_claim"),
    }


def requirements_roster_errors(requirements: dict[str, Any]) -> list[str]:
    """Return exact normative-roster differences; an empty list is success."""
    errors: list[str] = []
    roles = tuple(requirements.get("required_roles", []))
    services = tuple(
        _service_projection(item)
        for item in requirements.get("service_canons", [])
        if isinstance(item, dict)
    )
    baselines = tuple(
        _baseline_projection(item)
        for item in requirements.get("mandatory_community_baselines", [])
        if isinstance(item, dict)
    )
    if roles != EXPECTED_REQUIRED_ROLES:
        errors.append("required role roster differs from the exact eight-role contract")
    if services != EXPECTED_SERVICE_CANONS:
        errors.append("service canon roster/tags/scripts/shelves differ from UZ/KK/KY/AZ/TK/UG")
    if baselines != EXPECTED_COMMUNITY_BASELINES:
        errors.append("mandatory community-baseline roster/tags/shelves differ from the exact six")
    return errors


def live_status_allowed(kind: str, status: str) -> bool:
    allowed = LIVE_STATUS_POLICY.get(kind, ())
    return any(status == marker or (marker.endswith("_") and status.startswith(marker)) for marker in allowed)
