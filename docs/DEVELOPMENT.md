# Development guide

## Prerequisites

- Python 3.9 or newer for the parser, model, and Business Plan API.
- Node.js 22.13 or newer for the dashboard.
- Git and an SSH key associated with your GitHub account for signed commits.

## Install and verify

Run the following from the repository root.

```bash
# Parser smoke test
python3 parser/mis_to_json.py parser/input/MIS_Filled_Sample.xlsx --output /tmp/forecast-studio-parser.json

# Forecasting engine tests
(cd model && python3 -m unittest discover -s tests -v)

# Business Plan API tests
(cd outline && python3 -m unittest discover -s tests -v)

# Dashboard checks
(cd website && npm ci && npm test && npm run lint)
```

The root `.gitignore` excludes workbooks by default, except for the deliberate
non-confidential fixtures. Do not override it to commit customer data or local
forecast runs.

## Making a change

1. Open or create an issue for any material change to data compatibility,
   accounting logic, fiscal calendars, forecast policy, or confidence handling.
2. Keep the change within the smallest appropriate component.
3. Add or update focused tests.
4. Update the affected README and component changelog/formal-check document.
5. Run the component checks above and state the results in the pull request.

## Commit and pull-request expectations

- Use clear, imperative commit subjects.
- Sign commits with an SSH or GPG key registered to your GitHub account.
- Keep commits free of generated workbooks, local output folders, credentials,
  and personal data.
- Use the pull-request template and request review from the code owner.

## Release notes

Use [CHANGELOG.md](../CHANGELOG.md) for user-visible repository-wide changes.
Continue using component changelogs for detailed implementation history.
