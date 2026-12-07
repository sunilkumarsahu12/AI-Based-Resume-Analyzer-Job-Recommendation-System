"""Flask web application for career recommendations and skill-gap analysis."""

import logging
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for

from config import load_config
from database.db import DEFAULT_DATABASE_PATH, connect_database
from database.seed_data import JobRole
from services.career_recommender import recommend_jobs
from services.career_assistant import (
    AssistantError,
    CareerAssistant,
    ConversationStore,
    OllamaModelUnavailableError,
    OllamaResponseError,
    OllamaUnavailableError,
)
from services.job_data import load_job_catalog, normalize_user_skills
from services.resume_analyzer import (
    MAX_RESUME_UPLOAD_BYTES,
    ResumeAnalysisError,
    ResumeInputError,
    analyze_resume,
)
from services.skill_gap_analyzer import analyze_skill_gap

logger = logging.getLogger(__name__)

EXPERIENCE_LEVELS = ("Fresher", "Internship Experience", "Experienced")
EDUCATION_LEVELS = (
    "High School",
    "Diploma",
    "Bachelor's",
    "Master's",
    "Doctorate",
    "Other",
)
MAX_FORM_TEXT_LENGTH = 500
MAX_SKILL_COUNT = 50
MAX_SKILL_LENGTH = 80
MAX_SESSION_SKILLS = 20


def _catalogue_options(roles: list[JobRole]) -> dict[str, Any]:
    skill_names = set()
    categories = set()
    for role in roles:
        categories.add(role.category)
        skill_names.update(role.required_skills)
        skill_names.update(role.optional_skills)
        for _, alternatives in role.alternative_skill_groups:
            skill_names.update(alternatives)
    return {
        "skills": sorted(skill_names, key=str.casefold),
        "categories": sorted(categories, key=str.casefold),
        "roles": roles,
    }


def _form_value(name: str, *, default: str = "") -> str:
    value = request.form.get(name, default)
    return value.strip() if isinstance(value, str) else default


def _form_skills(
    field_name: str,
    allowed_skills: set[str] | None = None,
) -> list[str]:
    values = request.form.getlist(field_name)
    if len(values) > MAX_SKILL_COUNT:
        raise ValueError(f"Please enter no more than {MAX_SKILL_COUNT} skills in each field.")
    skills = []
    for value in values:
        if not isinstance(value, str):
            raise ValueError("Skill values must be text.")
        cleaned = " ".join(value.split())
        if len(cleaned) > MAX_SKILL_LENGTH:
            raise ValueError(f"Each skill must be {MAX_SKILL_LENGTH} characters or fewer.")
        if cleaned and allowed_skills is not None and cleaned not in allowed_skills:
            raise ValueError("Select skills from the provided catalogue.")
        if cleaned:
            skills.append(cleaned)
    return skills


def _text_input(name: str) -> str:
    value = _form_value(name)
    if len(value) > MAX_FORM_TEXT_LENGTH:
        raise ValueError(f"{name.replace('_', ' ').capitalize()} must be {MAX_FORM_TEXT_LENGTH} characters or fewer.")
    return value


def _comma_separated_skills(field_name: str) -> list[str]:
    skills = [
        " ".join(skill.split())
        for skill in _text_input(field_name).split(",")
        if skill.strip()
    ]
    if len(skills) > MAX_SKILL_COUNT:
        raise ValueError(f"Please enter no more than {MAX_SKILL_COUNT} skills in each field.")
    if any(len(skill) > MAX_SKILL_LENGTH for skill in skills):
        raise ValueError(f"Each skill must be {MAX_SKILL_LENGTH} characters or fewer.")
    return skills


def _parse_year(value: str) -> int | None:
    if not value:
        return None
    if not value.isdecimal():
        raise ValueError("Graduation year must be a four-digit year.")
    year = int(value)
    if not 1950 <= year <= 2100:
        raise ValueError("Graduation year must be between 1950 and 2100.")
    return year


def _session_profile() -> dict[str, Any]:
    profile = session.get("career_profile")
    if not isinstance(profile, dict):
        return {}
    skills = profile.get("skills")
    if not isinstance(skills, list) or any(not isinstance(skill, str) for skill in skills):
        session.pop("career_profile", None)
        return {}
    return profile


def _run_recommendations(app: Flask, profile: dict[str, Any]) -> dict[str, Any]:
    artifact_path = Path(app.config["MODEL_ARTIFACT_PATH"])
    if not artifact_path.is_file():
        raise FileNotFoundError(
            "The recommendation model artifact is missing. Build it with "
            "'python -m models.train_model' from the project directory."
        )
    return recommend_jobs(
        user_skills=profile.get("skills", []),
        education=profile.get("education") or None,
        experience_level=profile.get("experience_level") or None,
        interests=profile.get("interests") or None,
        preferred_category=profile.get("preferred_category") or None,
        top_n=5,
    )


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the career recommendation Flask application."""
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_mapping(load_config())
    if test_config:
        app.config.update(test_config)

    try:
        assistant = CareerAssistant(
            ollama_url=app.config["OLLAMA_BASE_URL"],
            model=app.config["OLLAMA_MODEL"],
        )
    except ValueError as error:
        raise RuntimeError(f"Invalid local Ollama configuration: {error}") from error
    app.extensions["career_assistant"] = assistant
    app.extensions["assistant_conversations"] = ConversationStore()

    try:
        roles = load_job_catalog()
        catalogue = _catalogue_options(roles)
    except (OSError, ValueError) as error:
        logger.exception("Could not load the job catalogue.")
        raise RuntimeError(f"Could not load the job catalogue: {error}") from error
    valid_skills = set(catalogue["skills"])

    @app.context_processor
    def inject_navigation_data():
        return {"navigation_categories": catalogue["categories"]}

    @app.get("/")
    def index():
        return render_template("index.html", title="Career Compass")

    @app.get("/health")
    def health():
        try:
            with closing(
                connect_database(app.config.get("DATABASE_PATH", DEFAULT_DATABASE_PATH))
            ) as connection:
                connection.execute("SELECT 1").fetchone()
        except OSError:
            logger.exception("Health check could not access the database.")
            return jsonify({"status": "unavailable", "database": "unreachable"}), 503
        except sqlite3.Error:
            logger.exception("Health check failed.")
            return jsonify({"status": "unavailable", "database": "unreachable"}), 503
        return jsonify({"status": "ok"})

    @app.route("/profile", methods=["GET", "POST"])
    def profile():
        form_values = request.form if request.method == "POST" else {}
        selected_profile_skills = []
        if request.method == "POST":
            submitted_skills = (
                request.form.getlist("profile_skills")
                + request.form.getlist("catalogue_skills")
            )
            for field_name in (
                "programming_languages",
                "technical_skills",
                "tools_frameworks",
                "additional_skills",
            ):
                submitted_skills.extend(
                    request.form.get(field_name, "").split(",")
                )
            selected_profile_skills = normalize_user_skills(submitted_skills, roles)

        if request.method == "POST":
            try:
                profile_skills = _form_skills("profile_skills")
                catalogue_skills = _form_skills("catalogue_skills", valid_skills)
                programming_languages = _comma_separated_skills("programming_languages")
                technical_skills = _comma_separated_skills("technical_skills")
                tools_frameworks = _comma_separated_skills("tools_frameworks")
                additional_skills = _comma_separated_skills("additional_skills")
                all_skills = normalize_user_skills(
                    profile_skills
                    + catalogue_skills
                    + programming_languages
                    + technical_skills
                    + tools_frameworks
                    + additional_skills,
                    roles,
                )
                if len(all_skills) > MAX_SESSION_SKILLS:
                    raise ValueError(
                        f"Choose no more than {MAX_SESSION_SKILLS} total skills for your profile."
                    )

                education_level = _text_input("education_level")
                if education_level and education_level not in EDUCATION_LEVELS:
                    raise ValueError("Choose a valid education level.")
                degree = _text_input("degree")
                _parse_year(_text_input("graduation_year"))
                experience_level = _text_input("experience_level")
                if experience_level and experience_level not in EXPERIENCE_LEVELS:
                    raise ValueError("Choose a valid experience level.")
                interests = _text_input("interests")
                preferred_category = _text_input("preferred_category")
                if preferred_category and preferred_category not in catalogue["categories"]:
                    raise ValueError("Choose a career category from the list.")
                target_role = _text_input("target_role")
                valid_role_ids = {role.role_id for role in roles}
                if target_role and target_role not in valid_role_ids:
                    raise ValueError("Choose a job role from the list.")
            except ValueError as error:
                flash(str(error), "error")
            else:
                session.clear()
                session.permanent = True
                session["career_profile"] = {
                    "skills": all_skills,
                    "education": " ".join(value for value in (education_level, degree) if value),
                    "experience_level": experience_level,
                    "interests": " ".join(
                        value for value in (interests, target_role) if value
                    ),
                    "preferred_category": preferred_category,
                }
                return redirect(url_for("recommendations"))

        return render_template(
            "profile.html",
            title="Career Profile",
            skills=catalogue["skills"],
            categories=catalogue["categories"],
            roles=roles,
            education_levels=EDUCATION_LEVELS,
            experience_levels=EXPERIENCE_LEVELS,
            form_values=form_values,
            selected_profile_skills=selected_profile_skills,
            role_options=[
                {"role_id": role.role_id, "title": role.title, "category": role.category}
                for role in roles
            ],
        )

    @app.get("/recommendations")
    def recommendations():
        profile_data = _session_profile()
        if not profile_data:
            flash("Add a career profile to view recommendations.", "info")
            return redirect(url_for("profile"))
        try:
            result = _run_recommendations(app, profile_data)
        except FileNotFoundError as error:
            logger.warning("Recommendation artifact unavailable: %s", error)
            flash(str(error), "error")
            return render_template(
                "recommendations.html",
                title="Career Recommendations",
                recommendations=[],
                message=str(error),
            ), 503
        except (RuntimeError, OSError, ValueError) as error:
            logger.exception("Career recommendation service failed.")
            message = (
                "The recommendation service could not load its model. "
                "Run 'python -m models.train_model' and try again."
            )
            flash(message, "error")
            return render_template(
                "recommendations.html",
                title="Career Recommendations",
                recommendations=[],
                message=message,
            ), 503

        if result.get("status") != "ok":
            message = result.get("message") or "Add one or more skills to receive recommendations."
            return render_template(
                "recommendations.html",
                title="Career Recommendations",
                recommendations=[],
                message=message,
            )
        return render_template(
            "recommendations.html",
            title="Career Recommendations",
            recommendations=result.get("recommendations", []),
            message=result.get("message"),
        )

    @app.get("/jobs/<role_id>")
    def job_details(role_id: str):
        role = next((item for item in roles if item.role_id == role_id), None)
        if role is None:
            abort(404)
        profile_data = _session_profile()
        skills = profile_data.get("skills", [])
        try:
            gap = analyze_skill_gap(skills, role.role_id)
        except ValueError:
            abort(404)
        return render_template(
            "job_details.html",
            title=role.title,
            role=role,
            gap=gap,
            has_profile=bool(profile_data),
        )

    @app.route("/skill-gap", methods=["GET", "POST"])
    def skill_gap():
        selected_role = (
            _form_value("job_role")
            if request.method == "POST"
            else request.args.get("job_role", "").strip()
        )
        result = None
        user_skills = []
        profile_data = _session_profile()
        selected_skills = (
            request.form.getlist("gap_skills")
            + request.form.getlist("current_skills")
            if request.method == "POST"
            else profile_data.get("skills", [])
        )
        if request.method == "POST":
            selected_skills.extend(
                request.form.get("additional_skills", "").split(",")
            )
        selected_skills = normalize_user_skills(selected_skills, roles)

        if request.method == "POST":
            try:
                if selected_role not in {role.role_id for role in roles}:
                    raise ValueError("Choose a valid job role.")
                gap_skills = _form_skills("gap_skills")
                catalogue_skills = _form_skills("current_skills", valid_skills)
                additional_skills = _comma_separated_skills("additional_skills")
                user_skills = normalize_user_skills(
                    gap_skills + catalogue_skills + additional_skills,
                    roles,
                )
                if not user_skills:
                    raise ValueError("Add at least one current skill to analyze your skill gap.")
                result = analyze_skill_gap(user_skills, selected_role)
            except ValueError as error:
                flash(str(error), "error")

        return render_template(
            "skill_gap.html",
            title="Skill-Gap Analysis",
            roles=roles,
            skills=catalogue["skills"],
            selected_role=selected_role,
            selected_skills=selected_skills,
            user_skills=user_skills,
            result=result,
            role_options=[
                {"role_id": role.role_id, "title": role.title, "category": role.category}
                for role in roles
            ],
        )

    @app.route("/resume-analyzer", methods=["GET", "POST"])
    def resume_analyzer():
        report = None
        uploaded_filename = None
        selected_role = "suggest"
        if request.method == "POST":
            selected_role = request.form.get("target_role", "suggest")
            valid_role_ids = {role.role_id for role in roles}
            if selected_role != "suggest" and selected_role not in valid_role_ids:
                flash("Choose a valid IT role from the catalogue.", "error")
            else:
                resume = request.files.get("resume")
                if resume is None or not resume.filename:
                    flash("Choose a PDF or DOCX resume to analyze.", "error")
                else:
                    suffix = Path(resume.filename).suffix.casefold()
                    mime_types_by_suffix = {
                        ".pdf": {"application/pdf", "application/octet-stream"},
                        ".docx": {
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            "application/octet-stream",
                            "application/zip",
                            "application/x-zip-compressed",
                        },
                    }
                    if suffix not in mime_types_by_suffix:
                        flash(
                            "Unsupported file type. Please upload a PDF or DOCX resume.",
                            "error",
                        )
                    elif resume.mimetype not in mime_types_by_suffix[suffix]:
                        flash(
                            "The uploaded file type does not match a supported PDF or DOCX.",
                            "error",
                        )
                    else:
                        file_data = resume.stream.read(MAX_RESUME_UPLOAD_BYTES + 1)
                        try:
                            report = analyze_resume(
                                file_data,
                                resume.filename,
                                roles,
                                selected_role,
                                recommender=recommend_jobs,
                            )
                            uploaded_filename = resume.filename
                            selected_role = report["target_role_id"]
                        except ResumeInputError as error:
                            flash(str(error), "error")
                        except ResumeAnalysisError as error:
                            flash(str(error), "error")
                        except ValueError as error:
                            flash(str(error), "error")
                        except (OSError, RuntimeError) as error:
                            logger.error(
                                "Resume analysis failed while processing an upload (%s).",
                                type(error).__name__,
                            )
                            flash(
                                "The resume could not be analyzed. Check the file and try again.",
                                "error",
                            )
                        except Exception as error:
                            logger.error(
                                "Unexpected resume analysis failure (%s).",
                                type(error).__name__,
                            )
                            flash(
                                "The resume analyzer encountered an unexpected error. Please try again.",
                                "error",
                            )

        return render_template(
            "resume_analyzer.html",
            title="Resume Analyzer",
            roles=roles,
            report=report,
            uploaded_filename=uploaded_filename,
            selected_role=selected_role,
        )

    @app.get("/assistant")
    def assistant_page():
        session.permanent = True
        conversation_id = session.get("assistant_conversation_id")
        if not isinstance(conversation_id, str) or not conversation_id:
            conversation_id = secrets.token_urlsafe(24)
            session["assistant_conversation_id"] = conversation_id
        conversation = app.extensions["assistant_conversations"].read(conversation_id)
        return render_template(
            "assistant.html",
            title="AI Career Assistant",
            history=conversation["history"],
        )

    @app.post("/api/assistant/chat")
    def assistant_chat():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(
                {"error": "Send a JSON object with a message field.", "code": "invalid_request"}
            ), 400
        message = payload.get("message")
        if not isinstance(message, str):
            return jsonify(
                {"error": "The message field must contain text.", "code": "invalid_request"}
            ), 400
        if not message.strip():
            return jsonify(
                {"error": "Enter a message before sending.", "code": "invalid_request"}
            ), 400
        if len(message) > 1200:
            return jsonify(
                {"error": "Messages must be 1200 characters or fewer.", "code": "invalid_request"}
            ), 400

        conversation_id = session.get("assistant_conversation_id")
        if not isinstance(conversation_id, str) or not conversation_id:
            conversation_id = secrets.token_urlsafe(24)
            session["assistant_conversation_id"] = conversation_id
        session.permanent = True
        conversations = app.extensions["assistant_conversations"]
        conversation = conversations.read(conversation_id)

        if not conversation["history"] and not conversation["context"]:
            if not session.get("assistant_profile_context_initialized"):
                profile_data = _session_profile()
                skills = profile_data.get("skills", [])
                if isinstance(skills, list) and all(isinstance(skill, str) for skill in skills):
                    conversation["context"]["user_skills"] = skills
                session["assistant_profile_context_initialized"] = True

        try:
            result = assistant.chat(
                message=message,
                history=conversation["history"],
                context=conversation["context"],
            )
        except ValueError as error:
            return jsonify({"error": str(error), "code": "invalid_request"}), 400
        except AssistantError as error:
            if isinstance(error, OllamaModelUnavailableError):
                code = "model_unavailable"
                logger.warning("Configured local Ollama model is unavailable.")
            elif isinstance(error, OllamaResponseError):
                code = "invalid_ollama_response"
                logger.warning("Local Ollama returned an invalid response.")
            elif isinstance(error, OllamaUnavailableError):
                code = "ollama_unavailable"
                logger.warning("Local Ollama service is unavailable.")
            else:
                code = "assistant_error"
                logger.warning("Career assistant returned a service error: %s", type(error).__name__)
            return jsonify({"error": error.public_message, "code": code}), 503
        except Exception:
            logger.exception("Unexpected career assistant error.")
            return jsonify(
                {
                    "error": "The local career assistant encountered an unexpected error. Please try again.",
                    "code": "assistant_error",
                }
            ), 500

        conversations.write(conversation_id, result["history"], result["context"])
        return jsonify(
            {
                "reply": result["reply"],
                "intent": result["intent"],
                "scope": result["scope"],
                "history": result["history"],
            }
        )

    @app.post("/api/assistant/new")
    def assistant_new_chat():
        old_conversation_id = session.get("assistant_conversation_id")
        if isinstance(old_conversation_id, str):
            app.extensions["assistant_conversations"].delete(old_conversation_id)
        session["assistant_conversation_id"] = secrets.token_urlsafe(24)
        session["assistant_profile_context_initialized"] = True
        session.permanent = True
        return jsonify({"status": "ok", "history": []})

    @app.errorhandler(404)
    def not_found(error):
        logger.debug("Handled not-found request: %s", error)
        return render_template("404.html", title="Page not found"), 404

    @app.errorhandler(413)
    def request_too_large(error):
        logger.info("Rejected oversized request: %s", error)
        if request.path == url_for("resume_analyzer"):
            flash("The upload request is too large. Resume files are limited to 5 MB.", "error")
            return render_template(
                "resume_analyzer.html",
                title="Resume Analyzer",
                roles=roles,
                report=None,
                selected_role="suggest",
            ), 413
        flash("The submitted form is too large. Reduce the number or length of entries and try again.", "error")
        return redirect(url_for("profile")), 413

    @app.errorhandler(500)
    def server_error(error):
        logger.error("Unhandled application error: %s", error)
        return render_template("500.html", title="Server error"), 500

    return app


app = create_app()


if __name__ == "__main__":
    is_production = os.environ.get("APP_ENV", "development").strip().lower() == "production"
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=not is_production,
    )
