"""Load and normalize career catalogue data for recommendation services."""

from collections.abc import Iterable
from pathlib import Path

from database.seed_data import DEFAULT_CSV_PATH, JobRole, load_roles, normalize_skill_name


def load_job_catalog(csv_path: str | Path = DEFAULT_CSV_PATH) -> list[JobRole]:
    """Load the validated catalogue, allowing it to grow beyond the initial 27 roles."""
    return load_roles(csv_path, expected_role_count=None)


def normalize_user_skills(
    user_skills: Iterable[str] | str | None,
    roles: Iterable[JobRole] | None = None,
) -> list[str]:
    """Normalize known skill labels and remove case/whitespace-insensitive duplicates."""
    if user_skills is None:
        return []
    if isinstance(user_skills, str):
        skill_values = user_skills.split(",")
    else:
        try:
            skill_values = list(user_skills)
        except TypeError as error:
            raise ValueError("user_skills must be a string or an iterable of skill names.") from error

    canonical_names = {}
    if roles is None:
        roles = load_job_catalog()
    for role in roles:
        role_skill_names = list(role.required_skills) + list(role.optional_skills)
        for _, alternatives in role.alternative_skill_groups:
            role_skill_names.extend(alternatives)
        for skill_name in role_skill_names:
            canonical_names.setdefault(normalize_skill_name(skill_name), " ".join(skill_name.split()))

    normalized = []
    seen = set()
    for value in skill_values:
        if not isinstance(value, str):
            raise ValueError("Every user skill must be a string.")
        display_name = " ".join(value.split())
        if not display_name:
            continue
        comparison_key = normalize_skill_name(display_name)
        if comparison_key in seen:
            continue
        normalized.append(canonical_names.get(comparison_key, display_name))
        seen.add(comparison_key)
    return normalized


def build_role_document(role: JobRole) -> str:
    """Create one searchable text document from a role's catalogue fields."""
    alternative_text = " ".join(
        f"{group_name} {' '.join(skills)}"
        for group_name, skills in role.alternative_skill_groups
    )
    roadmap_text = " ".join(recommendation for _, recommendation in role.roadmap)
    return " ".join(
        (
            role.title,
            role.category,
            role.description,
            " ".join(role.required_skills),
            " ".join(role.optional_skills),
            alternative_text,
            role.entry_level_requirements,
            roadmap_text,
        )
    )
