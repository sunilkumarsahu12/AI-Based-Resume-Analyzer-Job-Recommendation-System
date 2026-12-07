"""Extract resume text and compare catalogue-listed skills with an IT role."""

from collections.abc import Callable, Iterable
from io import BytesIO
from itertools import chain
from pathlib import Path
import re
import zipfile
from typing import Any

import pymupdf
from docx import Document

from database.seed_data import JobRole, normalize_skill_name
from services.job_data import normalize_user_skills
from services.skill_gap_analyzer import analyze_skill_gap

MAX_RESUME_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_EXTRACTED_TEXT_LENGTH = 100_000
MAX_DOCUMENT_PAGES = 200
MAX_DOCX_UNCOMPRESSED_BYTES = 20 * 1024 * 1024
MAX_DOCX_MEMBERS = 2_000

SECTION_HEADINGS = {
    "summary": "Summary",
    "profile": "Summary",
    "objective": "Summary",
    "technical skills": "Technical Skills",
    "skills": "Technical Skills",
    "programming languages": "Technical Skills",
    "tools": "Technical Skills",
    "technology": "Technical Skills",
    "technologies": "Technical Skills",
    "education": "Education",
    "academic background": "Education",
    "projects": "Projects",
    "project experience": "Projects",
    "work experience": "Experience",
    "professional experience": "Experience",
    "experience": "Experience",
    "internships": "Experience",
    "internship": "Experience",
    "certifications": "Certifications",
    "certificates": "Certifications",
    "licenses and certifications": "Certifications",
}
POSITIVE_SKILL_CONTEXT = re.compile(
    r"\b(?:proficient|experienced|experience|familiar|used|using|built|"
    r"developed|implemented|worked with|hands-on|practiced|programmed with)\b",
    re.IGNORECASE,
)
NEGATIVE_SKILL_CONTEXT = re.compile(
    r"\b(?:no experience with|never used|not used|unfamiliar with|"
    r"no knowledge of)\b",
    re.IGNORECASE,
)
SKILL_ALIASES = {
    "js": "JavaScript",
    "javascript": "JavaScript",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",
    "nodejs": "Node.js",
    "powerbi": "Power BI",
}
RELEVANT_SECTIONS = ("Education", "Projects", "Experience", "Certifications")


class ResumeInputError(ValueError):
    """The uploaded file is unsupported or violates an upload constraint."""


class ResumeAnalysisError(ValueError):
    """The upload is valid in type but cannot be analyzed safely."""


def _extract_pdf(data: bytes) -> str:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            if document.needs_pass:
                raise ResumeAnalysisError(
                    "This PDF is encrypted. Please upload an unlocked PDF."
                )
            if document.page_count > MAX_DOCUMENT_PAGES:
                raise ResumeAnalysisError(
                    f"PDFs must contain no more than {MAX_DOCUMENT_PAGES} pages."
                )
            text_parts = []
            text_length = 0
            for page in document:
                page_text = page.get_text("text")
                text_length += len(page_text)
                if text_length > MAX_EXTRACTED_TEXT_LENGTH:
                    raise ResumeAnalysisError(
                        f"Extracted text exceeds the {MAX_EXTRACTED_TEXT_LENGTH:,}-character analysis limit."
                    )
                text_parts.append(page_text)
            text = "\n".join(text_parts)
    except ResumeAnalysisError:
        raise
    except Exception as error:
        raise ResumeInputError(
            "The PDF is corrupted or could not be read. Please upload a valid PDF."
        ) from error
    return text


def _validate_docx_archive(data: bytes) -> None:
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
            names = {member.filename for member in members}
            normalized_names = {name.casefold() for name in names}
            total_uncompressed_size = sum(member.file_size for member in members)
            if (
                len(members) > MAX_DOCX_MEMBERS
                or total_uncompressed_size > MAX_DOCX_UNCOMPRESSED_BYTES
            ):
                raise ResumeInputError("The DOCX document contains too much embedded data.")
            if (
                "[content_types].xml" not in normalized_names
                or "word/document.xml" not in normalized_names
            ):
                raise ResumeInputError(
                    "The DOCX file is invalid. Please upload a valid DOCX document."
                )
            if any(
                "vbaproject" in name or name.startswith("word/embeddings/")
                for name in normalized_names
            ):
                raise ResumeInputError(
                    "DOCX files containing macros or embedded files are not supported."
                )
    except ResumeInputError:
        raise
    except (zipfile.BadZipFile, OSError) as error:
        raise ResumeInputError(
            "The DOCX file is corrupted or could not be read. Please upload a valid DOCX."
        ) from error


def _extract_docx(data: bytes) -> str:
    _validate_docx_archive(data)
    try:
        document = Document(BytesIO(data))
        document_parts = chain(
            (paragraph.text for paragraph in document.paragraphs),
            (
                cell.text
                for table in document.tables
                for row in table.rows
                for cell in row.cells
            ),
        )
        text_parts = []
        text_length = 0
        for part in document_parts:
            text_length += len(part)
            if text_length > MAX_EXTRACTED_TEXT_LENGTH:
                raise ResumeAnalysisError(
                    f"Extracted text exceeds the {MAX_EXTRACTED_TEXT_LENGTH:,}-character analysis limit."
                )
            text_parts.append(part)
        return "\n".join(text_parts)
    except ResumeAnalysisError:
        raise
    except Exception as error:
        raise ResumeInputError(
            "The DOCX file is corrupted or could not be read. Please upload a valid DOCX."
        ) from error


def _section_for_heading(line: str) -> tuple[str | None, str]:
    heading_text = line.strip().strip(":").strip()
    normalized = re.sub(r"\s+", " ", heading_text.casefold())
    section = SECTION_HEADINGS.get(normalized)
    if section:
        return section, ""
    for heading, canonical_section in SECTION_HEADINGS.items():
        prefix = heading + ":"
        if normalized.startswith(prefix):
            remainder = heading_text[len(heading) + 1 :].strip()
            return canonical_section, remainder
    return None, ""


def _identify_sections(text: str) -> tuple[list[str], list[tuple[str | None, str]]]:
    identified: list[str] = []
    lines: list[tuple[str | None, str]] = []
    active_section: str | None = None
    for line in text.splitlines():
        detected_section, remainder = _section_for_heading(line)
        if detected_section:
            active_section = detected_section
            if detected_section not in identified:
                identified.append(detected_section)
            if remainder:
                lines.append((active_section, remainder))
        else:
            lines.append((active_section, line))
    return identified, lines


def _catalogue_skill_index(roles: Iterable[JobRole]) -> dict[str, str]:
    skill_names = {
        skill
        for role in roles
        for skill in (
            list(role.required_skills)
            + list(role.optional_skills)
            + [item for _, alternatives in role.alternative_skill_groups for item in alternatives]
        )
    }
    index = {normalize_skill_name(skill): skill for skill in skill_names}
    for alias, canonical in SKILL_ALIASES.items():
        canonical_key = normalize_skill_name(canonical)
        if canonical_key in index:
            index[normalize_skill_name(alias)] = index[canonical_key]
    return index


def _skill_pattern(skill: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])",
        re.IGNORECASE,
    )


def _extract_skills(
    lines: list[tuple[str | None, str]],
    roles: Iterable[JobRole],
) -> tuple[list[str], list[str]]:
    skill_index = _catalogue_skill_index(roles)
    patterns = {
        alias: _skill_pattern(alias)
        for alias in skill_index
    }
    explicit: set[str] = set()
    uncertain: set[str] = set()

    for section, line in lines:
        for alias, pattern in patterns.items():
            if not pattern.search(line):
                continue
            canonical = skill_index[alias]
            if section == "Technical Skills":
                explicit.add(canonical)
                continue
            sentence_start = max(
                line.rfind(delimiter, 0, pattern.search(line).start())
                for delimiter in ".!?\n;"
            ) + 1
            sentence_end_candidates = [
                line.find(delimiter, pattern.search(line).end())
                for delimiter in ".!?;"
            ]
            sentence_end = min(
                (position for position in sentence_end_candidates if position >= 0),
                default=len(line),
            )
            context = line[sentence_start:sentence_end]
            before_skill = context[: pattern.search(context).start()] if pattern.search(context) else context
            if NEGATIVE_SKILL_CONTEXT.search(before_skill):
                uncertain.add(canonical)
            elif POSITIVE_SKILL_CONTEXT.search(context):
                explicit.add(canonical)
            else:
                uncertain.add(canonical)

    explicit.difference_update(uncertain)
    return (
        sorted(explicit, key=str.casefold),
        sorted(uncertain, key=str.casefold),
    )


def _extract_section_details(
    lines: list[tuple[str | None, str]],
) -> dict[str, list[str]]:
    details: dict[str, list[str]] = {
        section: [] for section in RELEVANT_SECTIONS
    }
    for section, line in lines:
        cleaned = " ".join(line.split()).strip(" •\t")[:500]
        if section in details and cleaned and cleaned not in details[section]:
            details[section].append(cleaned)
    return {
        section: values[:20]
        for section, values in details.items()
    }


def _extract_text(data: bytes, suffix: str) -> tuple[str, str]:
    if not data:
        raise ResumeInputError("The uploaded resume is empty.")
    if len(data) > MAX_RESUME_UPLOAD_BYTES:
        raise ResumeInputError("The resume exceeds the 5 MB upload limit.")
    if suffix == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise ResumeInputError(
                "The uploaded file does not have valid PDF content."
            )
        text = _extract_pdf(data)
        file_type = "PDF"
    elif suffix == ".docx":
        if not data.startswith(b"PK"):
            raise ResumeInputError(
                "The uploaded file does not have valid DOCX content."
            )
        text = _extract_docx(data)
        file_type = "DOCX"
    else:
        raise ResumeInputError("Unsupported file type. Please upload a PDF or DOCX resume.")

    text = text.strip()
    if not text:
        if file_type == "PDF":
            raise ResumeAnalysisError(
                "No selectable text was found in this PDF. It may be scanned; OCR is not supported."
            )
        raise ResumeAnalysisError(
            "No readable text was found in this DOCX file. Please check the document contents."
        )
    if len(text) > MAX_EXTRACTED_TEXT_LENGTH:
        raise ResumeAnalysisError(
            f"Extracted text exceeds the {MAX_EXTRACTED_TEXT_LENGTH:,}-character analysis limit."
        )
    return text, file_type


def _get_role(roles: list[JobRole], role_id: str) -> JobRole:
    role = next((item for item in roles if item.role_id == role_id), None)
    if role is None:
        raise ValueError("Choose a valid job role from the career catalogue.")
    return role


def analyze_resume(
    data: bytes,
    filename: str,
    roles: Iterable[JobRole],
    target_role: str | None = None,
    *,
    recommender: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Analyze in-memory PDF/DOCX bytes and return a catalogue-grounded report."""
    if not isinstance(data, bytes):
        raise ResumeInputError("The uploaded resume could not be read.")
    if not isinstance(filename, str) or not filename.strip():
        raise ResumeInputError("Choose a PDF or DOCX resume to analyze.")
    suffix = Path(filename).suffix.casefold()
    role_list = list(roles)
    text, file_type = _extract_text(data, suffix)
    identified_sections, lines = _identify_sections(text)
    section_details = _extract_section_details(lines)
    explicit_skills, uncertain_skills = _extract_skills(lines, role_list)
    all_found_skills = normalize_user_skills(explicit_skills, role_list)

    suggestions: list[dict[str, Any]] = []
    selected_role_id = target_role if target_role and target_role != "suggest" else None
    if target_role and target_role != "suggest":
        role = _get_role(role_list, target_role)
    else:
        if not all_found_skills:
            raise ValueError(
                "No confidently identified catalogue skills were found. Select a target role manually."
            )
        if recommender is None:
            from services.career_recommender import recommend_jobs

            recommender = recommend_jobs
        recommendation_result = recommender(all_found_skills, top_n=3)
        if recommendation_result.get("status") != "ok":
            raise ValueError(
                "The existing recommender could not suggest a role from the detected skills. "
                "Choose a target role manually."
            )
        valid_roles = {item.role_id: item for item in role_list}
        for item in recommendation_result.get("recommendations", [])[:3]:
            if not isinstance(item, dict) or item.get("role_id") not in valid_roles:
                continue
            suggestions.append(
                {
                    "role_id": item["role_id"],
                    "title": item.get("title", valid_roles[item["role_id"]].title),
                    "category": item.get("category", valid_roles[item["role_id"]].category),
                    "match_score": item.get("match_score"),
                }
            )
        if not suggestions:
            raise ValueError(
                "The existing recommender returned no usable role suggestions. "
                "Choose a target role manually."
            )
        selected_role_id = suggestions[0]["role_id"]
        role = valid_roles[selected_role_id]

    gap = analyze_skill_gap(all_found_skills, role)
    matched_required = gap["matched_essential_skills"]
    missing_required = gap["missing_essential_skills"]
    required_match_percent = (
        round(100 * len(matched_required) / len(role.required_skills), 2)
        if role.required_skills
        else 0.0
    )
    relevant_skills = sorted(
        set(explicit_skills) - set(role.required_skills),
        key=str.casefold,
    )
    sections_not_found = [
        section for section in RELEVANT_SECTIONS if section not in identified_sections
    ]

    strengths = []
    if explicit_skills:
        strengths.append(
            "The resume explicitly lists catalogue skills: " + ", ".join(explicit_skills) + "."
        )
    if "Projects" in identified_sections:
        strengths.append("A Projects section is present in the extracted resume text.")
    if "Experience" in identified_sections:
        strengths.append(
            "An Experience or Internship section is present; its contents were not independently verified."
        )
    if "Certifications" in identified_sections:
        strengths.append("A Certifications section is present in the extracted resume text.")
    if not strengths:
        strengths.append(
            "The document contains readable text, but no catalogue skills or common resume sections were confidently identified."
        )

    improvements = [
        f"Consider learning or demonstrating {skill}, which the project catalogue lists as required for {role.title}."
        for skill in gap["recommended_next_skills"][:5]
    ]
    section_suggestions = {
        "Education": "Add an Education section if you want to show relevant study or coursework.",
        "Projects": "Add a Projects section with your contribution, technologies used, and outcome.",
        "Experience": "Add relevant work, internship, volunteering, or practical experience if applicable.",
        "Certifications": "List relevant certifications only if you have earned them.",
    }
    improvements.extend(
        section_suggestions[section]
        for section in sections_not_found
    )
    if "Projects" in identified_sections:
        improvements.append(
            "For each project, clarify the problem, your specific contribution, tools used, and outcome. Include measurements only when you can support them."
        )
    improvements.append(
        "A skill not found in the extracted text may still be one you know; confirm the resume reflects your genuine experience."
    )

    return {
        "file_type": file_type,
        "extraction_succeeded": True,
        "sections_identified": identified_sections,
        "section_details": section_details,
        "explicit_skills": explicit_skills,
        "uncertain_skills": uncertain_skills,
        "extraction_note": (
            "Explicit skills were found in a skills section or stated alongside experience/use. "
            "Other catalogue mentions are shown as uncertain and are not counted in the role match."
        ),
        "target_role": {
            "role_id": role.role_id,
            "title": role.title,
            "category": role.category,
            "description": role.description,
            "required_skills": list(role.required_skills),
        },
        "role_suggestions": suggestions,
        "matched_required_skills": matched_required,
        "missing_required_skills": missing_required,
        "alternative_skill_groups": gap["alternative_skill_groups"],
        "other_relevant_skills": relevant_skills,
        "required_skill_match_percent": required_match_percent,
        "match_formula": (
            f"{len(matched_required)} matched required skills / "
            f"{len(role.required_skills)} required skills × 100"
        ),
        "strengths": strengths,
        "improvement_suggestions": improvements,
        "learning_plan": gap["recommended_next_skills"],
        "sections_not_found": sections_not_found,
        "uncertain_skill_note": (
            "Uncertain skills are catalogue terms mentioned outside a skills section without clear evidence "
            "of use; they are not counted as present or included in the match."
        ),
        "target_role_was_suggested": not bool(target_role and target_role != "suggest"),
        "target_role_id": selected_role_id,
    }
