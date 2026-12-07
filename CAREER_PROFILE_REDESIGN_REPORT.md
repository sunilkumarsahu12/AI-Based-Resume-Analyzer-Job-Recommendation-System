# Career Profile Redesign Report

## Files changed

- `templates/profile.html` — rebuilt the form with compact education/context fields, a unified accessible skills picker, selectable career categories, searchable target roles, and one prominent submit action.
- `static/css/style.css` — added profile-scoped layout, form, chip, suggestion, focus, and responsive styles.
- `static/js/main.js` — added catalogue-backed skill and role autocomplete, keyboard navigation, custom skills, duplicate prevention, chip removal, and category selection.
- `app.py` — accepts the unified repeated `profile_skills` field, preserves support for the legacy skill field names, and passes the actual role catalogue to the page.
- `templates/base.html` — adds a Profile-only body class to allow the form to fit a 320px viewport without changing other pages.
- `tests/test_app.py` — updated profile page assertions and added integration/regression coverage for unified and legacy profile submissions.
- `CAREER_PROFILE_REDESIGN_REPORT.md` — this report.

## Design decisions

- Followed the Career Compass palette: `#F4F7FB` page surface, white form surface, `#142338` main text, `#475569` secondary text, `#155EEF` primary action, and `#D7E0EA` borders.
- Centered the form in a reasonably wide single surface with three clear steps: education and experience, skills, and career interests.
- Replaced the always-visible skill multiselect and separate skill-category inputs with one text input and a compact dynamic listbox sourced from the server-provided catalogue.
- Selected skills appear as removable chips. Catalogue skills are canonicalized; custom skills are clearly labelled in suggestions. Duplicate selection is blocked case-insensitively in the interface and normalized server-side.
- Replaced the long target-role dropdown with autocomplete over the existing role catalogue.
- Kept preferred career category because the recommender uses it as a ranking signal. Rendered it as optional, single-select chips. Kept free-text interests because they are a separate recommender input.
- Kept education level, degree, graduation year, and experience level optional, using their existing field names and accepted values.
- Removed the repeated large results sidebar. A concise note clarifies that at least one skill supports personalized matches and that match scores are not hiring probabilities.
- Empty profiles remain submittable: the existing recommender returns an “insufficient skills” result for an empty skill list. No new required-field policy was added.

## Field mapping and recommendation flow

| Page input | Submitted field | Server handling |
|---|---|---|
| Selected catalogue or custom skill chips | Repeated `profile_skills` | Validates text/count/length, then normalizes with the existing `normalize_user_skills` helper |
| Existing catalogue multiselect clients | `catalogue_skills` | Still validated against the catalogue and merged with unified values |
| Existing language/technical/tools/custom fields | `programming_languages`, `technical_skills`, `tools_frameworks`, `additional_skills` | Still parsed as comma-separated values for backwards compatibility, then merged and normalized |
| Education and specialization | `education_level`, `degree`, `graduation_year` | Existing optional validation and stored education context |
| Experience level | `experience_level` | Existing accepted values and stored recommender context |
| Areas of interest | `interests` | Existing recommender text context; target role continues to be appended as before |
| Preferred category chips | `preferred_category` | Existing catalogue validation and category-ranking context |
| Searchable role picker | `target_role` | Existing role-ID validation and profile/recommendation context |

The form still posts to `/profile`; valid submissions keep the existing redirect to `/recommendations`. The recommendation service input structure and session keys remain unchanged.

## Tests run and results

- `python -m pytest tests/test_app.py -q` — **25 passed**.
- `python -m pytest -q` — **118 passed, 0 failed**.
- The final full suite emitted **8 existing Joblib/NumPy deprecation warnings** from tests that load/build the recommendation artifact.
- Added tests exercise unified catalogue and custom values through the actual recommender, check case-insensitive duplicate normalization, preserve legacy field submission, retain selected values on validation errors, enforce the existing 20-skill session limit, and verify empty-skill behavior.
- Empty profile POST still redirects to `/recommendations`; the page shows the recommender’s existing “Add one or more technical skills” message.

## Browser checks

- Verified catalogue suggestions appear while typing, Arrow Down + Enter selects a catalogue skill, Escape closes the listbox, and duplicate entry reports that the skill is already selected without adding it again.
- Verified a no-match term offers a clearly labelled custom-skill option and can be added by keyboard.
- Verified mouse selection of a skill, target-role autocomplete selection (`Data Analyst` → `data-analyst`), and preferred-category chip selection.
- Submitted selected skills through the browser and confirmed navigation to `/recommendations`.
- Checked responsive widths **1440, 900, 768, 390, and 320px**. The form changes to one column on mobile; no horizontal overflow was measured, and the suggestion control stayed within the viewport.
- No live external service or AI request is involved in this page.

## Remaining issues

- Users must enable JavaScript to use the interactive autocomplete and chip controls. The server still accepts legacy form submissions, but the new profile picker is a JavaScript-enhanced interface.
- Empty skill selection remains allowed to preserve the existing flow; without skills, the existing recommendation page explains that no personalized role matches can be produced.
- The eight Joblib/NumPy deprecation warnings are unrelated to this redesign.
