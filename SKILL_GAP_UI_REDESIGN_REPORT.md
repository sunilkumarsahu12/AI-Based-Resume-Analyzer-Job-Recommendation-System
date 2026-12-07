# Skill Gap Analysis UI Redesign Report

## Root causes

- The form rendered the complete skill catalogue in a permanently visible multi-select and then offered a second, overlapping additional-skills field.
- The role and skills controls competed with a large help panel, leaving the analysis action crowded and the workflow unclear.
- Results appeared below the form without a result-specific scroll target, and the previous presentation made coverage, skill matches, alternatives, and learning priorities harder to scan.
- The existing route renders successful analysis in the same response. It did not persist submitted form data in the session or prefill the form from an existing Career Profile.

## Changes made

- `templates/skill_gap.html`
  - Replaced the form with two guided steps: target-role selection and unified skill entry.
  - Added accessible role and skill comboboxes, removable selected-skill chips, a concise help note, and one primary action.
  - Prefills the selected skills from validated session profile data on GET, and preserves POST selections after validation errors.
  - Reorganized the result section into role/coverage, required-skill matches, missing essential requirements, alternative groups, optional skills, and the existing ordered learning plan.
  - Added verified next actions to role details and the AI Career Assistant.
- `static/js/main.js`
  - Added Skill Gap page-scoped catalogue-backed role and skill suggestions.
  - Supports keyboard and pointer selection, custom skill entry, case-insensitive duplicate prevention, removal, and client-side role/skill validation.
  - Scrolls to successful results only, respecting `prefers-reduced-motion`.
- `static/css/style.css`
  - Added page-scoped responsive styling for the form, suggestions, selected chips, results, metrics, and learning list.
- `templates/base.html`
  - Added a Skill Gap-specific body class to scope viewport-width behavior.
- `app.py`
  - Prefills skills from the validated session profile on GET.
  - Maps new repeated `gap_skills` values to the existing normalizer and analyzer while retaining support for legacy `current_skills` and `additional_skills` form submissions.
  - Validates the role and requires at least one skill for this form submission; the analysis service and its calculation behavior remain unchanged.
- `tests/test_app.py`
  - Updated the route rendering assertions and added coverage for custom/multiple skills, duplicate normalization, session-profile prefill, empty manual state, and missing role/skill validation.

## Field mapping and preserved behavior

- `job_role` remains the catalogue role ID expected by the `/skill-gap` route and analyzer.
- New UI selections submit as repeated `gap_skills` values. Catalogue values and custom skills are passed through `normalize_user_skills` before calling the existing `analyze_skill_gap`.
- Legacy `current_skills` catalogue submissions and comma-separated `additional_skills` remain accepted for compatibility.
- Skills in `session["career_profile"]["skills"]` prefill the form on GET only. Skill Gap edits do not mutate the stored profile.
- Essential coverage, alternative-group handling, optional-skill results, and learning-priority ordering continue to come from the existing analyzer.
- Empty-skill validation is applied at the Skill Gap form route/UI. The analyzer’s existing empty-input behavior is unchanged.

## Tests and checks

- `python -m pytest tests/test_app.py -q` — **30 passed**, 4 existing Joblib/NumPy deprecation warnings.
- `python -m pytest -q` — **121 passed**, 8 existing Joblib/NumPy deprecation warnings.
- `node --check static/js/main.js` — passed.
- Local Flask page check — `GET /skill-gap` returned HTTP 200.
- Integrated browser flow — selected a catalogue role and skill using keyboard controls, added a custom skill, submitted successfully, and observed the generated analysis with the report heading positioned about 95px from the viewport top.
- Browser behavior — duplicate case-insensitive skill entry remained a single chip; removing the final skill and submitting produced the required “Add at least one current skill…” validation message without submission.
- Responsive browser checks — inspected the form and generated results at 1440, 1024, 768, 390, and 320 CSS-pixel viewport widths. No horizontal overflow was observed.

## Remaining issues

- Automated pytest coverage verifies the route/session/data behavior; browser interaction checks were performed manually in the integrated browser rather than added as an automated browser-test suite.
- The pre-existing Joblib/NumPy deprecation warnings remain unrelated to this UI change.
