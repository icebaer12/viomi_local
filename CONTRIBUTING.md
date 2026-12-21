# Contributing

Thanks for helping! Bug reports, test results with other firmware versions and pull requests are welcome.

## Issues

Use the templates. Never post your token, IP address, Wi-Fi name or the *Map Card (YAML)* (it contains your
floor plan, room names and saved zones and spots). For bugs, attach the debug log and the `data` block of the diagnostics.
Security problems: see [SECURITY.md](SECURITY.md).

## Pull requests

- Open an issue first for larger changes, so we can agree on the approach.
- One topic per pull request; keep changes small and focused.
- Code, comments, logs and docstrings in English. User-facing texts go into `translations/en.json` and
  `translations/de.json` with the same keys (no `strings.json`, this is a custom integration).
- The integration talks only to the robot: no other network connections, no telemetry, no third-party
  packages.
- Privacy: logs, diagnostics and error messages must not contain IP or MAC addresses, tokens, room names,
  positions or file paths. Tests use made-up values only (IPs from 192.0.2.0/24, locally administered
  MAC addresses, dummy tokens built at runtime) and no recordings or screenshots of a real home.
- Follow the [Home Assistant developer documentation](https://contributors.home-assistant.io/) and the
  integration quality scale (see `custom_components/viomi_local/quality_scale.yaml`).

## Development

Tests use [`pytest-homeassistant`](https://pypi.org/project/pytest-homeassistant/) with Python 3.14:

```bash
pip install -r requirements_test.txt
pytest
```

The GitHub checks (tests, hassfest, HACS validation, gitleaks) run on every push and pull request. Pull
requests from first-time contributors run after approval.

By contributing you agree that your contribution is released under the [MIT License](LICENSE).
