# Runbook: auth-provider production evidence

This runbook binds real external-identity evidence to
`TRANSLATION_AUTH_PROVIDER_EVIDENCE`. It cannot be completed until ADR-0001 is
accepted and the selected identity runtime is implemented.

## Current state

- `standalone_jwt` is local/test HMAC JWT auth, not external identity.
- `jwt_ldap` is retired; it never performed an LDAP bind.
- `oidc` is implemented for **API bearer** validation (RS256 + JWKS + issuer +
  audience). Configure `EDC_AUTH_MODE=oidc` and JWKS env; bad issuer/alg fail
  closed. Corporate IdP registration and production evidence packages remain
  operator-owned. Full browser authorization-code/PKCE login is not required
  for the API path and is tracked under ADR-0001 Option A if needed.
- `scripts/evidence-capture/capture_auth_provider.py --dry-run` may emit a
  shape-only sample. A real production capture still requires approved
  environment evidence bindings (see below); local OIDC is not a substitute
  for `TRANSLATION_AUTH_PROVIDER_EVIDENCE`.

Provider connectivity, a successful directory search, or mere presence of a
group claim cannot close this gate.

## Required accepted artifact

The strict validator accepts only `production` or `approved_staging` and
requires `mock=false` plus these bindings:

- provider family, matching implemented `auth_mode`, and accepted ADR option;
- immutable decision record reference and SHA-256;
- full source commit and proof the application runtime path was exercised;
- dependency/license approval reference and SHA-256, explicit `approved`
  status, approver identity, and approval authority;
- JWT signature, issuer, audience, expiration, `nbf`, token-use, and algorithm
  allowlist verification, including the concrete observed algorithm, configured
  allowlist, observed `exp`/`nbf`, and numeric observation time;
- access-controlled tenant/group mapping reference and SHA-256;
- positive allowlisted mapping, unknown-tenant rejection, and unknown-role
  no-scope behavior;
- `jwt_validation_enforced`, `external_identity_mapping_verified`, and
  `disabled_auth_rejected` command-backed controls.

Do not include tokens, passwords, private keys, tenant identifiers, directory
entries, or literal group mappings in the artifact. Store sensitive mappings in
the approved configuration system and bind them by immutable reference/hash.

## Shape inspection

```bash
python scripts/evidence-capture/capture_auth_provider.py \
  --dry-run --family oidc --out /tmp/auth-provider.json
```

The generated `*.sample.json` has `mock=true` and
`environment=local-staging-candidate`; the strict validator rejects it.

## After implementation and approval

1. Run the selected option's focused negative suite and approved-environment
   integration flow against the exact commit.
2. Capture the decision, implementation, JWT, mapping, and command bindings
   above with secrets redacted.
3. Independently review the artifact and scan it with
   `python scripts/scan_evidence_secrets.py`.
4. Set `TRANSLATION_AUTH_PROVIDER_EVIDENCE` to the reviewed artifact.
5. Run `python -m edc_translation.cli bhs-check` and `bhs-run`.

One valid auth artifact does not make the release claimable; every other
production gate and independent manual review remains required.
