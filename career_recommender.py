"""Content-based job recommendations with a transparent skill-coverage score."""

from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
from sklearn.metrics.pairwise import cosine_similarity

from database.seed_data import DEFAULT_CSV_PATH, JobRole, normalize_skill_name
from models.train_model import (
    ARTIFACT_VERSION,
    DEFAULT_ARTIFACT_PATH,
    create_vectorizer,
)
from services.job_data import build_role_document, load_job_catalog, normalize_user_skills

WEIGHT_ESSENTIAL = 0.70
WEIGHT_OPTIONAL = 0.10
WEIGHT_CONTENT = 0.15
WEIGHT_PREFERENCE = 0.05


def _read_optional_text(value: Any, field_name: str) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, Iterable):
        pieces = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError(f"{field_name} must contain only strings.")
            if item.strip():
                pieces.append(" ".join(item.split()))
        return " ".join(pieces)
    raise ValueError(f"{field_name} must be a string or an iterable of strings.")


def _clamp_unit(value: float) -> float:
    return min(1.0, max(0.0, float(value)))


class CareerRecommender:
    """Rank job roles using skill coverage, TF-IDF similarity, and optional context."""

    def __init__(
        self,
        csv_path: str | Path = DEFAULT_CSV_PATH,
        artifact_path: str | Path | None = DEFAULT_ARTIFACT_PATH,
    ) -> None:
        self.roles = load_job_catalog(csv_path)
        self.documents = [build_role_document(role) for role in self.roles]
        self.artifact_status = "in_memory_no_artifact"

        if artifact_path is None or not Path(artifact_path).is_file():
            self.vectorizer, self.role_vectors = self._fit_in_memory()
            return

        try:
            artifact = joblib.load(artifact_path)
        except (OSError, EOFError, ValueError, TypeError) as error:
            raise RuntimeError(f"Unable to load model artifact '{artifact_path}': {error}") from error
        if not self._artifact_matches_catalog(artifact):
            self.vectorizer, self.role_vectors = self._fit_in_memory()
            self.artifact_status = "in_memory_stale_artifact"
            return
        self.vectorizer = artifact["vectorizer"]
        self.role_vectors = artifact["role_vectors"]
        self.artifact_status = "loaded"

    def _fit_in_memory(self):
        vectorizer = create_vectorizer()
        role_vectors = vectorizer.fit_transform(self.documents)
        return vectorizer, role_vectors

    def _artifact_matches_catalog(self, artifact: Any) -> bool:
        if not isinstance(artifact, dict):
            return False
        return (
            artifact.get("artifact_version") == ARTIFACT_VERSION
            and artifact.get("role_ids") == [role.role_id for role in self.roles]
            and artifact.get("documents") == self.documents
            and hasattr(artifact.get("vectorizer"), "transform")
            and getattr(artifact.get("role_vectors"), "shape", None)
            == (len(self.roles), len(getattr(artifact.get("vectorizer"), "vocabulary_", {})))
        )

    def _similarities(self, text: str):
        vector = self.vectorizer.transform([text])
        if vector.nnz == 0:
            return [0.0] * len(self.roles)
        return cosine_similarity(vector, self.role_vectors)[0].tolist()

    def recommend_jobs(
        self,
        user_skills: Iterable[str] | str | None,
        education: str | None = None,
        experience_level: str | None = None,
        interests: Iterable[str] | str | None = None,
        preferred_category: str | None = None,
        top_n: int = 5,
    ) -> dict[str, Any]:
        """Return the highest-ranked roles and explain each score and skill gap."""
        if isinstance(top_n, bool) or not isinstance(top_n, int) or top_n <= 0:
            raise ValueError("top_n must be a positive integer.")

        skills = normalize_user_skills(user_skills, self.roles)
        if not skills:
            return {
                "status": "insufficient_skills",
                "message": "Add one or more technical skills to receive meaningful career recommendations.",
                "recommendations": [],
                "artifact_status": self.artifact_status,
            }

        education_text = _read_optional_text(education, "education")
        experience_text = _read_optional_text(experience_level, "experience_level")
        interests_text = _read_optional_text(interests, "interests")
        category_text = _read_optional_text(preferred_category, "preferred_category")

        content_scores = self._similarities(" ".join(skills))
        interest_scores = self._similarities(interests_text) if interests_text else None
        entry_context = " ".join((education_text, experience_text))
        entry_context_scores = (
            self._similarities(entry_context) if entry_context else None
        )

        recommendations = []
        normalized_user_skills = {normalize_skill_name(skill) for skill in skills}
        for index, role in enumerate(self.roles):
            recommendation = self._score_role(
                role=role,
                normalized_user_skills=normalized_user_skills,
                content_similarity=content_scores[index],
                interest_similarity=interest_scores[index] if interest_scores else None,
                entry_context_similarity=(
                    entry_context_scores[index] if entry_context_scores else None
                ),
                preferred_category=category_text,
            )
            recommendations.append(recommendation)

        recommendations.sort(key=lambda result: (-result["match_score"], result["title"].casefold()))
        return {
            "status": "ok",
            "message": None,
            "recommendations": recommendations[:top_n],
            "artifact_status": self.artifact_status,
        }

    def _score_role(
        self,
        role: JobRole,
        normalized_user_skills: set[str],
        content_similarity: float,
        interest_similarity: float | None,
        entry_context_similarity: float | None,
        preferred_category: str,
    ) -> dict[str, Any]:
        matched_required = [
            skill for skill in role.required_skills
            if normalize_skill_name(skill) in normalized_user_skills
        ]
        missing_required = [
            skill for skill in role.required_skills
            if normalize_skill_name(skill) not in normalized_user_skills
        ]
        alternative_results = []
        matched_alternative_skills = []
        for group_name, alternatives in role.alternative_skill_groups:
            matched = [
                skill for skill in alternatives
                if normalize_skill_name(skill) in normalized_user_skills
            ]
            matched_alternative_skills.extend(matched)
            alternative_results.append(
                {
                    "group": group_name,
                    "alternatives": list(alternatives),
                    "matched_alternatives": matched,
                    "satisfied": bool(matched),
                }
            )
        matched_optional = [
            skill for skill in role.optional_skills
            if normalize_skill_name(skill) in normalized_user_skills
        ]
        missing_optional = [
            skill for skill in role.optional_skills
            if normalize_skill_name(skill) not in normalized_user_skills
        ]
        essential_total = len(role.required_skills) + len(role.alternative_skill_groups)
        essential_matched = len(matched_required) + sum(
            result["satisfied"] for result in alternative_results
        )
        essential_coverage = essential_matched / essential_total if essential_total else 0.0
        optional_coverage = (
            len(matched_optional) / len(role.optional_skills)
            if role.optional_skills
            else 0.0
        )

        preference_signals = []
        if preferred_category:
            preference_signals.append(
                float(normalize_skill_name(preferred_category) == normalize_skill_name(role.category))
            )
        if interest_similarity is not None:
            preference_signals.append(_clamp_unit(interest_similarity))
        if entry_context_similarity is not None:
            preference_signals.append(_clamp_unit(entry_context_similarity))
        preference_score = (
            sum(preference_signals) / len(preference_signals) if preference_signals else None
        )

        weighted_signals = [
            (WEIGHT_ESSENTIAL, essential_coverage),
            (WEIGHT_CONTENT, _clamp_unit(content_similarity)),
        ]
        skill_signals = [(WEIGHT_ESSENTIAL, essential_coverage)]
        if role.optional_skills:
            weighted_signals.append((WEIGHT_OPTIONAL, optional_coverage))
            skill_signals.append((WEIGHT_OPTIONAL, optional_coverage))
        if preference_score is not None:
            weighted_signals.append((WEIGHT_PREFERENCE, preference_score))

        total_weight = sum(weight for weight, _ in weighted_signals)
        overall_score = 100 * sum(
            weight * score for weight, score in weighted_signals
        ) / total_weight
        skill_weight = sum(weight for weight, _ in skill_signals)
        skill_match_score = 100 * sum(
            weight * score for weight, score in skill_signals
        ) / skill_weight

        matching_skills = list(dict.fromkeys(
            matched_required + matched_alternative_skills + matched_optional
        ))
        missing_alternative_groups = [
            result for result in alternative_results if not result["satisfied"]
        ]
        next_skills = list(missing_required)
        next_skills.extend(
            f"Choose one: {' / '.join(group['alternatives'])}"
            for group in missing_alternative_groups
        )
        next_skills.extend(missing_optional)

        reasons = [
            f"Your skills cover {essential_matched} of {essential_total} essential requirements."
        ]
        if matching_skills:
            reasons.append(f"Matching catalogue skills: {', '.join(matching_skills[:5])}.")
        if matched_optional:
            reasons.append(f"Optional skills matched: {', '.join(matched_optional[:3])}.")
        if preferred_category and normalize_skill_name(preferred_category) == normalize_skill_name(role.category):
            reasons.append("This role matches your preferred career category.")
        if not matching_skills:
            reasons.append("There are no exact catalogue skill matches yet.")

        missing_group_output = [
            {
                "group": group["group"],
                "alternatives": group["alternatives"],
            }
            for group in missing_alternative_groups
        ]
        return {
            "role_id": role.role_id,
            "title": role.title,
            "category": role.category,
            "description": role.description,
            "match_score": round(_clamp_unit(overall_score / 100) * 100, 2),
            "skill_match_score": round(_clamp_unit(skill_match_score / 100) * 100, 2),
            "content_similarity_score": round(
                _clamp_unit(content_similarity) * 100, 2
            ),
            "preference_score": (
                round(_clamp_unit(preference_score) * 100, 2)
                if preference_score is not None
                else None
            ),
            "essential_skill_coverage_percent": round(essential_coverage * 100, 2),
            "optional_skill_coverage_percent": round(optional_coverage * 100, 2),
            "matching_skills": matching_skills,
            "missing_essential_skills": missing_required,
            "missing_essential_skill_groups": missing_group_output,
            "missing_optional_skills": missing_optional,
            "why_recommended": " ".join(reasons),
            "suggested_skills_to_learn": next_skills[:5],
            "learning_roadmap": dict(role.roadmap),
        }


@lru_cache(maxsize=1)
def get_default_recommender() -> CareerRecommender:
    """Create and reuse the process-wide recommender instance."""
    return CareerRecommender()


def recommend_jobs(
    user_skills: Iterable[str] | str | None,
    education: str | None = None,
    experience_level: str | None = None,
    interests: Iterable[str] | str | None = None,
    preferred_category: str | None = None,
    top_n: int = 5,
) -> dict[str, Any]:
    """Convenience function backed by one cached recommender per process."""
    return get_default_recommender().recommend_jobs(
        user_skills=user_skills,
        education=education,
        experience_level=experience_level,
        interests=interests,
        preferred_category=preferred_category,
        top_n=top_n,
    )
