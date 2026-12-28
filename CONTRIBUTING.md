# Contributing to IIF Transaction Converter

This personal portfolio project is designed for reproducible, narrowly scoped feedback. Read the [project overview](README.md), then the [design and code walkthrough](docs/PROJECT_GUIDE.md). Licensing and public contribution settings depend on the final approved repository; the draft does not grant a license.

## Reproduce and communicate

1. Review the existing code and test coverage.
2. Generate a fictional dataset using the README. Never use employer or client records.
3. Describe the problem, exact command, expected behavior, actual behavior, and environment. Share only redacted counts or locally generated non-sensitive fixtures.
4. For a proposed change, keep the diff focused and add tests for successful and rejected inputs. Run `python -m unittest discover -s tests -v`.
5. Explain any effects on controls, input/output schemas, failure handling, data retention and downstream compatibility. Do not claim production support without authorized evidence.

## Review criteria

- Financial control correctness and exact decimal handling
- Clear, reproducible setup and test coverage
- No hidden external writes or silent financial corrections
- No confidential, proprietary, credential, or identifying information
- Respectful and constructive communication

Follow the [security and data guidance](SECURITY.md). Suggestions are welcome, but no review or response-time promise is made.
