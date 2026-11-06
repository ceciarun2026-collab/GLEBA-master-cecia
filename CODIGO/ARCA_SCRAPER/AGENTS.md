# Repository Guidelines

## Project Structure & Module Organization

This repository is a Python scraper that automates ARCA/AFIP downloads and uploads normalized invoices to Azure Table Storage.

- `app/`: application code.
  - `main.py`: entry point and orchestration.
  - `auth.py`: AFIP login flow.
  - `comprobantes.py`: navigation and download logic.
  - `files.py`: ZIP waiting and CSV extraction.
  - `table_storage.py`: CSV parsing, deduplication, and Azure upload.
  - `key_vault.py`: secret retrieval from Azure Key Vault.
- `test/`: executable test scripts and manual checks.
- `tmp/`: transient local artifacts such as downloaded CSV files.
- `Dockerfile`: container build definition.
- `README.md` and `README_DEPLOY.md`: usage and deployment notes.

## Build, Test, and Development Commands

Run commands from the repository root:

```bash
pip install -r requirements.txt
python app/main.py
python -m test.test_table_storage
python -m test.test_key_vault
docker build -t scraper-arca:latest .
docker run --rm --env-file .env scraper-arca:latest
```

- `python app/main.py`: runs the scraper locally.
- `python -m test.test_table_storage`: validates CSV loading and Azure Table upload flow against `tmp/comprobantes.csv`.
- `python -m test.test_key_vault`: checks Key Vault access.
- Docker commands mirror the deployment path used in Azure.

## Coding Style & Naming Conventions

- Use Python 3 style with 4-space indentation.
- Keep modules small and task-focused under `app/`.
- Prefer descriptive snake_case names for functions, variables, and files.
- Environment variables follow the project’s existing uppercase pattern, including hyphenated names such as `KEY-VAULT-URL` and `LOOKBACK-DAYS`.
- No formatter or linter is enforced in the repo, so keep changes consistent with surrounding code.

## Testing Guidelines

- Current tests are script-style checks rather than a full automated test suite.
- Add new verification scripts under `test/` and keep them runnable with `python -m test.<name>`.
- Use local fixtures in `tmp/` only for disposable test data.
- When changing CSV parsing or Azure upload behavior, verify both the console output and the resulting entities in Table Storage.

## Commit & Pull Request Guidelines

- Recent commits use short Spanish summaries with an initial capital letter, e.g. `Actualización requirements`.
- Keep commit messages focused on one change.
- Pull requests should describe the behavior change, list verification steps, and note any environment variables or Azure resources required.
- Include screenshots only if a UI or browser flow changes; otherwise, log output or command snippets are usually enough.

## Security & Configuration Notes

- Do not commit `.env` contents or Azure secrets.
- Confirm Key Vault access before deploying in Azure; the app expects secrets such as `ARCA-CUIT` and `ARCA-PASSWORD`.
- The scraper depends on browser automation and `webdriver-manager`, so network access may be required on first run.
