# Tasks

## 1. Start URL rule (I1, D4)

- [ ] 1.1 Validate the start URL in `_handle_login_kiro_identity_center_post` (`transport/login.py`, around lines 1812 to 1845). Require the `https` scheme and a host of `awsapps.com` or a subdomain of it. Return HTTP 400 before any container starts (D4).
- [ ] 1.2 Apply the same check to the configured `KIRO_IDENTITY_PROVIDER` value on that route, so a bad configured value is refused the same way.
- [ ] 1.3 Check whether any other route accepts a start URL on its own (`transport/kas_login_api.py`, and the Kiro branch of `_handle_login_post`). If one does, apply the same rule there.
- [ ] 1.4 Add unit tests in `tests/unit/test_kas_login_api.py`: a valid https awsapps.com URL is accepted; an `http://` URL is rejected; another host is rejected; a host that only contains `awsapps.com` as part of its name is rejected; a bad configured value is rejected; and no container is created on any rejection.

## 2. Poll failure regression (M3, D3)

- [ ] 2.1 Add a unit test: a poll that returns `expired` or `error` removes the login container and clears the pending state (`transport/login.py`, `_handle_kas_login_get`).
- [ ] 2.2 Add a unit test: a poll call that raises a transport error takes the same cleanup path as 2.1.

## 3. Changelog correction (N1, D2)

- [ ] 3.1 In `CHANGELOG.md`, in the v0.17.0 section (line 12), replace "An empty Identity Center region is derived from the start URL." with "Identity Center sign-in needs both a start URL and a region."

## 4. GovCloud host check (D4 risk)

- [ ] 4.1 Confirm the Identity Center start URL host form for the GovCloud partition before the rule ships. If it is not `awsapps.com`, add the verified host to the rule in task 1.1 and to its tests.

## 5. Verify

- [ ] 5.1 Run the unit and integration suites and record the counts in the change notes.
- [ ] 5.2 Run `scripts/security_scan.py`.
- [ ] 5.3 Run `openspec validate trn-440-kirocrew-017-upgrade --strict` and `openspec validate trn-447-kas-login-rulings --strict`.
- [ ] 5.4 Grep `CHANGELOG.md` and the TRN-440 artifacts for "empty region" and "reported profile region", and confirm that no statement of current behavior still says an empty region is allowed.
