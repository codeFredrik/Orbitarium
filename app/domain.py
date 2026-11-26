"""
Domain configuration loader.

All domain-specific content (persona, refusals, vocabulary, starter questions,
facet taxonomy, UI copy) lives in a YAML file selected by the DOMAIN_FILE
environment variable. This module validates that file into pydantic models so
the RAG engine itself stays domain-agnostic.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.config import ROOT_DIR, settings


class DomainConfigError(RuntimeError):
    """Raised when the domain configuration file is missing or invalid."""


class AppIdentity(BaseModel):
    """Human-facing identity of the configured domain."""

    model_config = ConfigDict(extra="forbid")

    name: str
    tagline: str
    description: str = ""


class StarterQuestion(BaseModel):
    """A suggested opening question; facet keys (e.g. era/region) are extras."""

    model_config = ConfigDict(extra="allow")

    question: str


class FacetValue(BaseModel):
    """One selectable value within a facet."""

    model_config = ConfigDict(extra="forbid")

    value: str
    label: str


class Facet(BaseModel):
    """A metadata-backed filter facet (e.g. era, region)."""

    model_config = ConfigDict(extra="forbid")

    key: str
    metadata_field: str
    label: str
    values: List[FacetValue] = Field(default_factory=list)


class DomainConfig(BaseModel):
    """Validated schema for config/domain.<name>.yaml."""

    model_config = ConfigDict(extra="forbid")

    app: AppIdentity

    persona_prompt: str
    rewrite_prompt: str

    refusal_off_topic: str
    refusal_ungrounded: str
    refusal_service_down: str
    degraded_note: str

    off_topic_keywords: List[str]

    starter_questions: List[StarterQuestion]

    facets: List[Facet]

    # Prompt / UI scaffolding copy.
    context_header: str
    context_empty_message: str
    document_fallback_label: str
    context_answer_instruction: str
    assistant_role_label: str
    status_off_topic: str
    status_ungrounded: str
    status_cached: str
    status_generating: str
    offline_primary_template: str
    offline_secondary_template: str

    @model_validator(mode="after")
    def _validate_facets(self) -> "DomainConfig":
        if len(self.facets) != 2:
            raise ValueError(
                f"facets must contain exactly two entries; got {len(self.facets)}"
            )
        keys = [f.key for f in self.facets]
        if len(set(keys)) != len(keys):
            raise ValueError(f"facet keys must be unique; got {keys}")
        fields = [f.metadata_field for f in self.facets]
        if len(set(fields)) != len(fields):
            raise ValueError(
                f"facet metadata_field values must be unique; got {fields}"
            )
        return self

    def starter_questions_as_dicts(self) -> List[Dict[str, Any]]:
        """Return starter questions as plain dicts (includes facet extras)."""
        return [q.model_dump() for q in self.starter_questions]

    def facets_as_dicts(self) -> List[Dict[str, Any]]:
        """Return facets as plain dicts for JSON responses."""
        return [f.model_dump() for f in self.facets]


def resolve_domain_path(path: str | os.PathLike[str] | None = None) -> Path:
    """Resolve an explicit path, DOMAIN_FILE, or the default Orbitarium config."""
    raw = path if path is not None else os.environ.get("DOMAIN_FILE") or settings.DOMAIN_FILE
    if raw:
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = ROOT_DIR / candidate
        return candidate
    return settings.CONFIG_DIR / "domain.orbitarium.yaml"


def load_domain(path: str | os.PathLike[str]) -> DomainConfig:
    """
    Load and validate a domain config file.

    Raises DomainConfigError with a clear message when the file is missing,
    is not valid YAML, or does not satisfy the DomainConfig schema.
    """
    config_path = Path(path)
    if not config_path.exists():
        raise DomainConfigError(f"Domain config not found: {config_path}")

    try:
        text = config_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise DomainConfigError(f"Could not read domain config {config_path}: {exc}") from exc

    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise DomainConfigError(f"Invalid YAML in domain config {config_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise DomainConfigError(
            f"Domain config {config_path} must be a YAML mapping, got {type(raw).__name__}"
        )

    try:
        return DomainConfig(**raw)
    except ValidationError as exc:
        raise DomainConfigError(
            f"Invalid domain config {config_path}:\n{exc}"
        ) from exc


@lru_cache(maxsize=1)
def get_domain() -> DomainConfig:
    """Return the cached domain config selected by DOMAIN_FILE (or default)."""
    return load_domain(resolve_domain_path())
