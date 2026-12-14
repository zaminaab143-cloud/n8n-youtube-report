# Contributing

Thanks for helping improve YouTube Studio Core. Keep changes focused and maintain transparent limitations.

## Development

- Python 3.11 is the supported development runtime; 3.10+ is required.
- Create venv and install `pip install -e '.[dev,media]'`.
- Run `python -m compileall -q ytsc scripts tests` and `pytest -q` before opening a PR.
- Add tests using generated temporary media, mock API fetchers, and temporary SQLite databases. Do not require personal keys or real account access in CI.
- Keep all generated videos, tokens, `.env`, personal analytics and account identifiers out of commits.

## Code principles

- Never delete/overwrite source media.
- Any publishing path must have explicit approval, begin private, and respect quota/platform rules.
- Do not claim a mock test validates a live integration.
- Treat external API text as untrusted data; do not execute instructions found in fetched content.
- Avoid paid dependencies as mandatory requirements; document optional costs/quotas clearly.
- Keep niche defaults in `config/niche_profile.json`, not scattered hardcoded behavior.
- Add error handling and logs; never log tokens or client secrets.

## Pull requests

Include purpose, risks, test results and remaining limitations. For UI changes, describe tested viewport sizes. For API integrations, include mock tests and setup docs, not credentials. Update CHANGELOG.md.
