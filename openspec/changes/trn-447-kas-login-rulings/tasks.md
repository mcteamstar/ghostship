# Tasks

## 1. Start URL rule (I1, D4)

- [x] 1.1 Validate the start URL in `_handle_login_kiro_identity_center_post` (`transport/login.py`, around lines 1812 to 1845). Require the `https` scheme and a host of `awsapps.com` or a subdomain of it. Return HTTP 400 before any container starts (D4).
- [x] 1.2 Apply the same check to the configured `KIRO_IDENTITY_PROVIDER` value on that route, so a bad configured value is refused the same way.
- [x] 1.3 Check whether any other route accepts a start URL on its own (`transport/kas_login_api.py`, and the Kiro branch of `_handle_login_post`). If one does, apply the same rule there.
  Result: `kas_login_api.py` has no request-facing route. `begin_device` now applies the rule before it sends anything. The Kiro branch of `_handle_login_post`, which the bare `/login` route uses, applies it to the configured `KIRO_IDENTITY_PROVIDER` before any container starts.
- [x] 1.4 Add unit tests in `tests/unit/test_kas_login_api.py`: a valid https awsapps.com URL is accepted; an `http://` URL is rejected; another host is rejected; a host that only contains `awsapps.com` as part of its name is rejected; a bad configured value is rejected; and no container is created on any rejection.

## 2. Poll failure regression (M3, D3)

- [x] 2.1 Add a unit test: a poll that returns `expired` or `error` removes the login container and clears the pending state (`transport/login.py`, `_handle_kas_login_get`).
- [x] 2.2 Add a unit test: a poll call that raises a transport error takes the same cleanup path as 2.1.

## 3. Changelog correction (N1, D2)

- [x] 3.1 In `CHANGELOG.md`, in the v0.17.0 section (line 12), replace "An empty Identity Center region is derived from the start URL." with "Identity Center sign-in needs both a start URL and a region."

## 4. GovCloud host check (D4 risk)

- [x] 4.1 Confirm the Identity Center start URL host form for the GovCloud partition before the rule ships. If it is not `awsapps.com`, add the verified host to the rule in task 1.1 and to its tests.
  Result: the classic GovCloud portal, `start.us-gov-home.awsapps.com`, already passes the `awsapps.com` rule. The new GovCloud access portal, `<instance>.portal.<region>.app.aws`, did not, so the rule now accepts it for `us-gov-west-1` and `us-gov-east-1`. Source: AWS GovCloud (US) IAM Identity Center guide, `docs.aws.amazon.com/govcloud-us/latest/UserGuide/govcloud-sso.html`.

## 5. Verify

- [x] 5.1 Run the unit and integration suites and record the counts in the change notes.
- [x] 5.2 Run `scripts/security_scan.py`.
- [x] 5.3 Run `openspec validate trn-440-kirocrew-017-upgrade --strict` and `openspec validate trn-447-kas-login-rulings --strict`.
- [x] 5.4 Grep `CHANGELOG.md` and the TRN-440 artifacts for "empty region" and "reported profile region", and confirm that no statement of current behavior still says an empty region is allowed.

## Notes

- Unit suite: 2413 passed, 4 skipped (`./.venv/bin/python -m pytest tests/unit -q`). Integration `tests/integration/test_kiro_profile_login.py`: 1 passed. Security scan: pass.
- `openspec validate trn-447-kas-login-rulings --strict`: valid.
- Open question, not decided here: commercial access portal hosts in the `<instance>.portal.<region>.app.aws` form, and regional `<instance>.<region>.portal.amazonaws.com` hosts, are refused. The rule covers `awsapps.com` and the GovCloud form only.
- TRN-440 design, KiroCrew 0.17.1 delta review: the line about an empty region describes upstream. It says ghostship still requires a region, so it stays as written.
- Added scope, needed for 5.3: the seven MODIFIED requirements in TRN-440 were over the 500-character limit. Each statement now holds the normative text, and the detail moved into scenarios. The credential requirement now records the start URL and requested region only, which matches ruling 5b. Its old text still said the profile's region and account were recorded.
- Added scope, needed for the GovCloud check: the rule also accepts `<instance>.portal.us-gov-<region>.app.aws`. The spec delta and the tests were updated to match.
