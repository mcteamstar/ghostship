# Tasks

## 1. Stale error messages

- [ ] 1.1 In `bin/lib/agent_backends.py`, replace the four `GA_AGENT_BACKENDS`
  references in error strings with `GA_CREW_AGENT` (the current variable name).
  Verify: `grep -n "GA_AGENT_BACKENDS" bin/lib/agent_backends.py` returns nothing.

## 2. CI Actions SHA pinning

- [ ] 2.1 In `.github/workflows/test.yml`, replace the four `uses: actions/*@v7`
  references with pinned SHA digests. Use `gh api /repos/actions/<name>/git/refs/tags/v7`
  or the GitHub UI to get the current v7 SHA for each action.
  Verify: `grep "uses: actions/" .github/workflows/test.yml` shows only SHA-pinned refs.

## 3. Dashboard-delete KeyError guard

- [ ] 3.1 In `transport/dashboard_routes.py`, wrap the registry pop in the
  dashboard-delete handler with a try/except KeyError (or use `.pop(key, None)`)
  and return a 404 JSON response when the crew is missing.
  Verify: add a unit test asserting the endpoint returns 404 when the crew_id
  is absent from the registry.

## 4. Pyflakes cleanup

- [ ] 4.1 In `transport/lifecycle.py`: add `import socket` where the `socket.socket`
  annotation is used (line ~1833), or convert to a string annotation. Remove
  ineffective `global` declarations. Replace bare `except Exception as e:` with
  `except Exception:` where `e` is never used.
  Verify: `python3 -m pyflakes transport/lifecycle.py` exits 0.

## 5. Dead Radar exports

- [ ] 5.1 Identify the 5 unused exports in `radar/web/src/` (reviewer found 5 in
  `format.ts` and related files). Delete the unexported functions or remove the
  `export` keyword if they're needed internally.
  Verify: `npm run typecheck` passes from `radar/web` and no test references the removed exports.

## 6. Privacy scrub

- [ ] 6.1 In `openspec/changes/archive/`, replace the 21 occurrences of the string
  `starport` with `<deploy-host>` using sed or a targeted script. Verify count
  before and after: `grep -r "starport" openspec/changes/archive/ | wc -l` → 0.
  Also check `docs/` to confirm no production docs leaked it (should already be clean).

## 7. Verification

- [ ] 7.1 Run `bash scripts/run.sh --unit` and confirm it passes.

## Workflow follow-up

- Archive this change once all tasks are verified.
