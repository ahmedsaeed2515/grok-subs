# Security policy

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's
[private vulnerability reporting](https://github.com/ahmedsaeed2515/grok-subs/security/advisories/new)
rather than a public issue. You should get a response within a week.

## Scope and handling of secrets

- The xAI API key is read only from the `XAI_API_KEY` environment variable and is never logged,
  printed or stored by this tool.
- If you accidentally exposed a key (in an issue, log or commit), revoke it in the xAI console
  immediately.
- The repository is scanned for secrets in CI and by the `pre-commit` configuration.
