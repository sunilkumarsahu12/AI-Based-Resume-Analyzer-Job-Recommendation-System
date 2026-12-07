# Machine Learning-Based Career Prediction and Job Recommendation System with an AI Career Assistant

Stage 1 created the initial career catalogue and SQLite seed database. Stage 2 added content-based career recommendations and skill-gap analysis. Stage 3 added the Flask profile, recommendations, job details, and skill-gap pages. Stage 4 adds a local-Ollama AI Career Assistant. Stage 5 adds private, deterministic resume text extraction and role-skill comparison.

## Stage 1 files

- `data/job_roles.csv` — the 27-role source catalogue.
- `database/schema.sql` — relational tables and constraints.
- `database/db.py` — SQLite connection and initialization helpers.
- `database/seed_data.py` — validates the CSV and seeds the database.
- `tests/test_stage1.py` — dataset and database checks.

## Dataset format

The CSV has one row per role. Its columns store the role ID, title, category, description, required and optional skills, alternative-skill groups, entry-level guidance, and beginner/intermediate/advanced learning recommendations.

Skill lists use `|` between skill names. Alternative groups use `group name=Skill|Skill`; use `;` to add another group. This allows alternatives such as `AWS`, `Azure`, or `GCP` to be stored as one group rather than treating every provider as mandatory. Skill display names use consistent capitalization; comparisons in the validator and database are case-insensitive and ignore repeated whitespace.

The required/optional division is an initial learning catalogue, not a claim that every employer has identical requirements. No vacancies, salaries, companies, or hiring statistics are included.

## Stage 2: Recommendations and skill gaps

### Recommendation method

The engine uses content-based retrieval rather than supervised classification. It fits a scikit-learn `TfidfVectorizer` on catalogue documents assembled from each role's title, category, description, required and optional skills, alternatives, entry-level guidance, and learning roadmap. A user's skills are transformed with that same vectorizer and compared with role documents using cosine similarity.

The catalogue has 27 role records but no labeled user-profile training examples. Therefore, a supervised classifier and classification accuracy claim would not be justified. The saved TF-IDF representation is fitted on job descriptions and is a similarity model, not an employment predictor.

Skills are compared case-insensitively with repeated whitespace collapsed. Known labels use the catalogue's display capitalization. Duplicate user skills are removed; unknown skills are retained but cannot count as a catalogue skill match. Required skills and optional skills are scored separately. A group such as `Cloud platform=AWS|Azure|GCP` is one essential requirement: knowing any one of its listed alternatives satisfies that group.

For each role:

- Essential coverage = `(matched required skills + satisfied alternative groups) / (required skills + alternative groups)`.
- Optional coverage = `matched optional skills / optional skills`, or zero when there are no optional skills.
- Skill-match score = the weighted average of essential coverage (0.70) and optional coverage (0.10), renormalized over skill signals present for the role.
- Overall recommendation score = weighted average of essential coverage (0.70), optional coverage (0.10 when defined), TF-IDF cosine similarity (0.15), and preference context (0.05 when supplied). Available weights are renormalized to total 1. Preference context may include a preferred-category match, interest similarity, and similarity between education/experience text and entry-level guidance.

Scores are bounded from 0 to 100 and rounded to two decimals. A score describes similarity to the catalogue and its stated skills, not the probability of getting hired. Interest/category context can influence the overall score, but does not change the separate essential skill coverage. The weights are practical defaults, not scientifically optimized values.

`services/career_recommender.py` exposes `CareerRecommender.recommend_jobs(...)` and a convenience `recommend_jobs(...)` function. It returns a stable dictionary with a status, message, artifact status, and ranked recommendation dictionaries. The default result contains up to five roles. Empty skills return an actionable response with no recommendations rather than misleading scores.

`services/skill_gap_analyzer.py` exposes `analyze_skill_gap(user_skills, job_role)`. It reports required-skill coverage separately from recommendation score, matched and missing essential skills, alternative groups, optional skills, suggested next skills, and explanations grounded in the catalogue description. One known alternative is sufficient; other alternatives are not reported as missing.

### Build model artifact

The model artifact contains the fitted TF-IDF vectorizer, catalogue role IDs, role documents, and their feature matrix. It is generated from the CSV; this is the fitting step for content-based retrieval, not supervised model training. The recommender loads a matching artifact when available. If absent or stale, it creates an in-memory representation for the current process; run the build command to save the artifact.

### Windows install, build, and test

Run from the project directory.

PowerShell:

```powershell
Set-Location "C:\Users\asuto\Desktop\Pyspider\Machine Learning\ML_Project\Job_Recommendaion_System"
python -m pip install -r requirements.txt
python -m database.seed_data
python -m models.train_model
python -m pytest -q
```

Command Prompt:

```bat
cd /d "C:\Users\asuto\Desktop\Pyspider\Machine Learning\ML_Project\Job_Recommendaion_System"
python -m pip install -r requirements.txt
python -m database.seed_data
python -m models.train_model
python -m pytest -q
```

The output is `models/recommendation_model.joblib`. You can override the input and output paths with `python -m models.train_model --csv path\to\job_roles.csv --output path\to\recommendation_model.joblib`.

### Adding roles

Add a unique role row to `data/job_roles.csv` using the existing columns, non-empty required skills, normalized skill display names, and all three roadmap stages. Use the existing pipe-separated skill lists and `group=Alternative|Alternative` syntax for alternatives. The recommendation loader accepts a catalogue with more than 27 rows and reports invalid fields. To reseed a larger catalogue, use the Python function `seed_database(expected_role_count=None)` or update its default expected count deliberately. Rebuild the model artifact after changing the catalogue so its role documents match.

### Limitations

The results rank similarity to this small, manually curated catalogue. Catalogue completeness and the initial required/optional classifications constrain recommendations. They do not measure hiring probability, employer demand, or real-world career outcomes. More diverse, reviewed catalogue entries and appropriately labeled user-profile data would be needed before evaluating a supervised predictor.

Stage 2 files also include `services/job_data.py`, `services/career_recommender.py`, `services/skill_gap_analyzer.py`, `models/train_model.py`, `requirements.txt`, and focused tests in `tests/test_recommendations.py` and `tests/test_skill_gap.py`.

## Stage 3: Flask web application

The Stage 3 application lives in `app.py` and uses the existing recommendation service and skill-gap analyzer. It reads role/skill options from the CSV-backed catalogue; it does not duplicate that dataset or implement a second recommendation algorithm. SQLite is checked by the health route. The user profile is kept in a short-lived signed Flask session cookie and contains only the skills and recommendation context needed to revisit results. Do not put sensitive data in this session.

Implemented routes:

- `/` — project landing page.
- `/profile` — profile form; validates input and saves session context.
- `/recommendations` — requests up to five ranked results from Stage 2.
- `/jobs/<role_id>` — role details, existing skill-gap results, and the CSV roadmap.
- `/skill-gap` — dedicated role and skills form backed by the existing analysis service.
- `/resume-analyzer` — extracts PDF/DOCX text in memory and compares explicit catalogue skills with a selected role.
- `/assistant` — local-Ollama Career Compass chat.
- `/health` — checks SQLite connectivity and returns JSON status.

### Configure and start on Windows

Install dependencies, seed the database, and build the model artifact:

PowerShell:

```powershell
Set-Location "C:\Users\asuto\Desktop\Pyspider\Machine Learning\ML_Project\Job_Recommendaion_System"
python -m pip install -r requirements.txt
python -m database.seed_data
python -m models.train_model
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
python app.py
```

Command Prompt:

```bat
cd /d "C:\Users\asuto\Desktop\Pyspider\Machine Learning\ML_Project\Job_Recommendaion_System"
python -m pip install -r requirements.txt
python -m database.seed_data
python -m models.train_model
for /f %i in ('python -c "import secrets; print(secrets.token_hex(32))"') do set SECRET_KEY=%i
python app.py
```

Open `http://127.0.0.1:5000/`. In local development, the application generates a temporary session secret if `SECRET_KEY` is not set; sessions reset when the process restarts. For production, set both `APP_ENV=production` and a strong `SECRET_KEY` in the environment. The application refuses production startup when the key is missing and disables debug mode in production. Never commit a real secret. Optional `DATABASE_PATH` and `MODEL_ARTIFACT_PATH` environment variables can override the default SQLite and model artifact paths.

To check app status, browse to `http://127.0.0.1:5000/health`. It returns `{"status":"ok"}` when SQLite is reachable. The model artifact is `models/recommendation_model.joblib`; rebuild it after modifying the role catalogue.

### Stage 3 tests

Run the full test suite from the project directory:

```powershell
python -m pytest -q
```

This includes app route tests, service tests, and Stage 1 database/dataset tests. Flask route tests mock the recommender where the route contract is under test.

### Common application issues

- **Model artifact missing:** Run `python -m models.train_model`, then retry recommendations.
- **Database health returns 503:** Run `python -m database.seed_data` and check that `database\career_recommendations.db` can be created.
- **Flask import missing:** Run `python -m pip install -r requirements.txt` in the active environment.
- **Production startup complains about `SECRET_KEY`:** Configure a unique secret in the hosting environment; never use the development fallback in production.

## Stage 4: Local AI Career Assistant

The `/assistant` page and `/api/assistant/chat` endpoint provide an IT-career-focused conversation powered by Ollama's local `POST /api/chat` endpoint. The app defaults to `http://localhost:11434` and `llama3.2:3b`, configurable through `OLLAMA_BASE_URL` and `OLLAMA_MODEL`. No AI API key, hosted model, subscription, or paid service is used. Configuration rejects non-loopback hosts so the app will not send chat messages to a remote AI endpoint.

Python checks scope before any model request. Clear unrelated requests (including vehicle specifications, sports results, recipes, and jokes) are redirected locally before career terms or conversation context can route the message to Ollama. IT roles, catalogue skills, career planning, technical questions, job preparation, and relevant follow-up questions are in scope. Unclear short requests receive a clarification prompt without calling the model; other unmatched requests are redirected. The system prompt reinforces this backend rule. There is no code execution or tool-calling path.

When useful, the assistant retrieves actual role requirements and learning recommendations from `data/job_roles.csv`, calls the existing Stage 2 `recommend_jobs` function, and calls `analyze_skill_gap` for selected roles. These project results are passed as factual context separately from generated explanatory text. A role selected in one answer is retained for follow-up questions such as “what am I missing for the first role?” or “make a roadmap for it.” Roadmaps use the dataset's beginner/intermediate/advanced recommendations and gap-analysis priorities; the model can explain and adapt this guidance but cannot claim guaranteed timelines or hiring outcomes.

Conversation history is stored in bounded process memory under a random browser-session identifier, not in URLs or the signed session cookie. Up to 10 user/assistant messages are included in a prompt, each clipped to a bounded size. Conversations expire after 30 minutes of inactivity, are limited to 256 active sessions, and are cleared on **New chat** or server restart. This is temporary session context, not persistent memory across browser restarts. The app only sends messages to the loopback Ollama endpoint. Avoid entering passwords, secrets, or information you do not want included in a local model prompt.

### Ollama prerequisites and run instructions

Ollama must be installed separately from Python. Official Windows installer: <https://ollama.com/download/windows>. Start the Ollama Windows application and verify its local API:

```powershell
curl.exe http://localhost:11434/api/tags
```

In this environment, the API confirmed `llama3.2:3b` is installed and a local chat request returned HTTP 200. The `ollama` CLI was not available on PATH during verification, so use the Windows app to start/serve Ollama; no new model download is needed for this verified setup. If your Ollama installation does not yet include the default model, `ollama pull llama3.2:3b` downloads it and requires internet access and disk space. Then `ollama run llama3.2:3b` can be used to try it interactively when the CLI is available.

Start the web application in one terminal:

PowerShell:

```powershell
Set-Location "C:\Users\asuto\Desktop\Pyspider\Machine Learning\ML_Project\Job_Recommendaion_System"
python -m pip install -r requirements.txt
python -m database.seed_data
python -m models.train_model
$env:SECRET_KEY = (python -c "import secrets; print(secrets.token_hex(32))")
$env:OLLAMA_BASE_URL = "http://localhost:11434"
$env:OLLAMA_MODEL = "llama3.2:3b"
python app.py
```

Command Prompt:

```bat
cd /d "C:\Users\asuto\Desktop\Pyspider\Machine Learning\ML_Project\Job_Recommendaion_System"
python -m pip install -r requirements.txt
python -m database.seed_data
python -m models.train_model
for /f %i in ('python -c "import secrets; print(secrets.token_hex(32))"') do set SECRET_KEY=%i
set OLLAMA_BASE_URL=http://localhost:11434
set OLLAMA_MODEL=llama3.2:3b
python app.py
```

Browse to `http://127.0.0.1:5000/assistant`. Ollama remains bound to loopback by default; do not configure it to listen on a public interface. If the model or server is unavailable, the chat endpoint returns a clear local-service error and does not fall back to a hosted provider.

### Stage 4 tests and troubleshooting

Run all tests, including mocked Ollama interactions and the existing Stage 1–3 coverage:

```powershell
python -m pytest -q
```

- **`ollama` is not recognized:** The CLI is not on PATH. Start the Ollama Windows app and use the local API check above. The Flask integration calls HTTP directly and does not require the CLI executable to be on PATH.
- **Connection refused / assistant unavailable:** Start or restart Ollama; verify `curl.exe http://localhost:11434/api/tags` responds.
- **Configured model unavailable:** Check the model names in the tags response and set `OLLAMA_MODEL` to an installed name. Pulling a model is a separate, internet-using download.
- **Slow or timed-out response:** Ensure the local model has finished loading; the assistant uses a bounded request timeout and asks you to retry on failure.
- **A career fact is unavailable:** Check and update the project CSV, then rebuild the Stage 2 artifact if you changed catalogue content. The assistant does not invent missing role data.

## Run on Windows

Use Python 3.10 or later. The dataset seed uses only the Python standard library; the recommendation, Flask, and local Ollama HTTP stages use packages listed in `requirements.txt`.

### PowerShell

```powershell
Set-Location "C:\Users\asuto\Desktop\Pyspider\Machine Learning\ML_Project\Job_Recommendaion_System"
python -m database.seed_data
python -m unittest discover -s tests -v
```

### Command Prompt

```bat
cd /d "C:\Users\asuto\Desktop\Pyspider\Machine Learning\ML_Project\Job_Recommendaion_System"
python -m database.seed_data
python -m unittest discover -s tests -v
```

The seed command validates the CSV before writing to `database\career_recommendations.db`. It is safe to run more than once: each run synchronizes the role catalogue, skill relationships, and roadmaps from the CSV.

## Verify the database

The test suite checks that the CSV contains 27 complete roles, skill groups do not overlap, normalization handles capitalization and whitespace, alternative technologies are represented, the seed is repeatable, all 81 roadmap-stage entries exist, and SQLite foreign keys are valid.

You can inspect the seeded role count with Python:

```powershell
python -c "import sqlite3; c=sqlite3.connect('database/career_recommendations.db'); print(c.execute('SELECT COUNT(*) FROM job_roles').fetchone()[0]); c.close()"
```

Expected output: `27`.

## Stage 5: Resume Analyzer

Open `/resume-analyzer` to upload a PDF or DOCX resume, select one of the existing catalogue roles, or ask the existing Stage 2 recommender to suggest roles from confidently extracted skills. No additional job-role list is maintained.

PyMuPDF (`PyMuPDF`) extracts selectable PDF text and `python-docx` extracts DOCX paragraphs and table text. Both are installed by `python -m pip install -r requirements.txt`. Supported uploads are limited to **5 MB** and up to 200 PDF pages. Invalid, encrypted, empty, macro-bearing, embedded-file DOCX, and unreadable files are rejected. Scanned PDFs with no selectable text are not processed because OCR is not implemented.

Skill extraction matches terms from the existing career catalogue. A match in a resume skills section, or in affirmative experience/use wording, is classified as explicit. Other mentions are listed as uncertain and are not counted toward the role match. Limited unambiguous aliases (for example `JS` → `JavaScript` and `sklearn` → `Scikit-learn`) are normalized to catalogue names; distinct skills such as Java and JavaScript remain separate.

**Required-skill match** is calculated as:

```text
matched required skills / total required skills × 100
```

The report also uses the existing skill-gap analyzer for missing skills and learning priorities. Alternative skill groups are listed separately. This measure is not an ATS score, probability of being hired, or proof of ability; an absent skill only means it was not identified in extracted resume text.

When the target role is set to “Suggest from my resume skills,” the existing Stage 2 recommender receives only explicitly identified catalogue skills and returns up to three role suggestions. No Ollama request is made for resume analysis, so the feature remains available when Ollama is stopped. Resume text is treated as untrusted input, never executed, and is not sent to an AI service.

Uploads are read and parsed in memory; no resume or extracted text is saved to disk, placed in the Flask session, or logged. The parser does not execute macros or inspect embedded files. Extracted section text is escaped by the template before display. The app allows a little multipart request overhead but independently enforces the 5 MB file limit.

If a PDF is rejected as unreadable, export it again as a text-based PDF or upload a DOCX. For scanned/image-only PDFs, use a text-based export; OCR is not supported. If an upload exceeds 5 MB, reduce the file size. If role suggestions are unavailable or no catalogue skills were confidently identified, choose a target role manually.

Resume analyzer tests use generated in-memory PDF and DOCX fixtures. Run all Stage 1–5 tests using:

```powershell
python -m pytest -q
```
