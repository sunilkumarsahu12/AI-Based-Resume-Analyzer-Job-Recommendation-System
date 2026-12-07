"""Fit and persist the TF-IDF content representation for the career catalogue."""

import argparse
from pathlib import Path
from typing import Any

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer

from services.job_data import build_role_document, load_job_catalog

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ARTIFACT_PATH = Path(__file__).resolve().with_name("recommendation_model.joblib")
ARTIFACT_VERSION = 1


def create_vectorizer() -> TfidfVectorizer:
    """Create the shared text vectorizer used during artifact building and inference."""
    return TfidfVectorizer(
        lowercase=True,
        strip_accents="unicode",
        ngram_range=(1, 2),
        sublinear_tf=True,
        token_pattern=r"(?u)\b[\w][\w+#.-]*\b",
    )


def build_model_artifact(
    csv_path: str | Path,
    artifact_path: str | Path = DEFAULT_ARTIFACT_PATH,
) -> dict[str, Any]:
    """Fit TF-IDF on catalogue records and save reusable recommendation artifacts."""
    roles = load_job_catalog(csv_path)
    role_ids = [role.role_id for role in roles]
    documents = [build_role_document(role) for role in roles]
    vectorizer = create_vectorizer()
    role_vectors = vectorizer.fit_transform(documents)
    artifact = {
        "artifact_version": ARTIFACT_VERSION,
        "role_ids": role_ids,
        "documents": documents,
        "vectorizer": vectorizer,
        "role_vectors": role_vectors,
    }

    output_path = Path(artifact_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, output_path)
    return artifact


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build the TF-IDF content model for job-role recommendations."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=PROJECT_ROOT / "data" / "job_roles.csv",
        help="Path to the validated job-role CSV.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_ARTIFACT_PATH,
        help="Path for the Joblib artifact.",
    )
    args = parser.parse_args()

    try:
        artifact = build_model_artifact(args.csv, args.output)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(
        f"Built content artifact for {len(artifact['role_ids'])} roles "
        f"with {len(artifact['vectorizer'].vocabulary_)} TF-IDF features: {args.output}"
    )
    print("No supervised model or predictive accuracy metric was computed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
