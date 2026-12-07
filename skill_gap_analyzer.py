"""Compare a user's skills with a selected role's catalogue requirements."""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from database.seed_data import DEFAULT_CSV_PATH, JobRole, normalize_skill_name
from services.job_data import load_job_catalog, normalize_user_skills


def _find_role(job_role: str | JobRole, csv_path: str | Path) -> JobRole:
    if isinstance(job_role, JobRole):
        return job_role
    if not isinstance(job_role, str) or not job_role.strip():
        raise ValueError("A valid job role title or role ID is required.")

    search_key = job_role.strip().casefold()
    for role in load_job_catalog(csv_path):
        if role.title.casefold() == search_key or role.role_id.casefold() == search_key:
            return role
    raise ValueError(f"Unknown job role '{job_role}'. Check the title or role ID.")


def analyze_skill_gap(
    user_skills: Iterable[str] | str | None,
    job_role: str | JobRole,
    csv_path: str | Path = DEFAULT_CSV_PATH,
) -> dict[str, Any]:
    """Return separate essential coverage, skill gaps, alternatives, and learning order."""
    role = _find_role(job_role, csv_path)
    roles = [role]
    normalized_skills = normalize_user_skills(user_skills, roles)
    known = {normalize_skill_name(skill) for skill in normalized_skills}

    matched_required = [
        skill for skill in role.required_skills if normalize_skill_name(skill) in known
    ]
    missing_required = [
        skill for skill in role.required_skills if normalize_skill_name(skill) not in known
    ]
    matched_optional = [
        skill for skill in role.optional_skills if normalize_skill_name(skill) in known
    ]
    missing_optional = [
        skill for skill in role.optional_skills if normalize_skill_name(skill) not in known
    ]

    alternative_groups = []
    unsatisfied_groups = []
    for group_name, alternatives in role.alternative_skill_groups:
        matched = [
            skill for skill in alternatives if normalize_skill_name(skill) in known
        ]
        group_result = {
            "group": group_name,
            "alternatives": list(alternatives),
            "matched_alternatives": matched,
            "missing_alternatives": (
                []
                if matched
                else [
                    skill for skill in alternatives
                    if normalize_skill_name(skill) not in known
                ]
            ),
            "satisfied": bool(matched),
        }
        alternative_groups.append(group_result)
        if not matched:
            unsatisfied_groups.append(group_result)

    total_essential_requirements = len(role.required_skills) + len(alternative_groups)
    matched_essential_count = len(matched_required) + sum(
        group["satisfied"] for group in alternative_groups
    )
    coverage = (
        100 * matched_essential_count / total_essential_requirements
        if total_essential_requirements
        else 0.0
    )

    explanations = {
        skill: (
            f"The catalogue lists {skill} as required for {role.title}. "
            f"The role is described as: {role.description}"
        )
        for skill in missing_required
    }
    for group in unsatisfied_groups:
        explanations[f"Choose one: {' / '.join(group['alternatives'])}"] = (
            f"The catalogue groups these technologies as alternatives for {group['group']}; "
            "one option is enough to satisfy this requirement."
        )

    next_skills = list(missing_required)
    next_skills.extend(
        f"Choose one: {' / '.join(group['alternatives'])}"
        for group in unsatisfied_groups
    )
    next_skills.extend(missing_optional)

    return {
        "role_id": role.role_id,
        "role_title": role.title,
        "role_description": role.description,
        "essential_skill_coverage_percent": round(coverage, 2),
        "matched_essential_skills": matched_required,
        "missing_essential_skills": missing_required,
        "alternative_skill_groups": alternative_groups,
        "matched_optional_skills": matched_optional,
        "missing_optional_skills": missing_optional,
        "recommended_next_skills": next_skills[:5],
        "missing_skill_explanations": explanations,
    }
