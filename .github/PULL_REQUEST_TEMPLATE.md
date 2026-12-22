## Summary

<!-- Briefly describe what this PR changes and why. -->

## Changes

-

## Verification Checklist

- [ ] `pnpm test` passes (Python engine tests, hygiene guard, and Vitest)
- [ ] `pnpm bench` passes the `< 50 ms` p95 retrieval budget (if touching indexing/search)
- [ ] `pnpm lint && pnpm format:check && pnpm typecheck` pass
- [ ] `gitleaks detect --source .` reports zero leaks
- [ ] No private paths, internal hostnames, or secrets were introduced
