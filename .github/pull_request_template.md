## Summary

Describe the change and why it is needed.

## Verification

- [ ] `ruff check repopilot tests validation research`
- [ ] `ruff format --check repopilot tests validation research`
- [ ] `mypy repopilot`
- [ ] `pytest tests/ -q`
- [ ] `python -m validation.runner` (if analyzer behavior changed)
