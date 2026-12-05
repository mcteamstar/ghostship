# Tasks

## 1. Correct Radar and mailbox documentation

- [x] 1.1 Update `docs/radar.md` to document the current mailbox-history endpoint, response fields, UI behavior, and continued exclusion of message bodies and attachments; verify every route and field against the current client, server, and Radar spec.
- [x] 1.2 Document the 64 MiB per-mailbox stopped-archive ceiling and unavailable result introduced by TRN-378; verify the stated limit and behavior match the implementation and avoid duplicating the explanation elsewhere.

## 2. Align packaged skills with current Ghostship capabilities

- [x] 2.1 Update `ghostship-command` and `ghostship-capability` skill instructions to remove retired privacy-order aliases, include `repo-hygiene-sweep`/Sweepy, describe scalar `backends.default`, and state that composition `mcpServers` is optional; verify every order and field against `academy/orders/`, `transport/tools.py`, and `transport/academy.py`.
- [x] 2.2 Clarify that catalogue substitution reads the Transport environment but generated Compose passes only allowlisted values, and state that the stock installer has no arbitrary environment passthrough; verify docs do not imply shell exports or arbitrary YAML keys are passed through or describe an unverified override as supported.

## 3. Correct operator configuration, install, and release guidance

- [x] 3.1 Document that `network.trusted_proxy_cidr` is parsed from config but is not passed through generated Compose, and that bearer-throttle overrides are process-level settings rather than installer options; verify against config parsing, Compose generation, and `transport/auth.py`, note that proxy pass-through is tracked in TRN-379, and leave the already-correct `machine.images.agents_ref` reference unchanged.
- [x] 3.2 Correct `docs/manual-install.md`'s claim that both apt and dnf commands are in the README; verify it points to the README for apt only and gives accurate, non-speculative guidance for Fedora/RHEL/CentOS.
- [x] 3.3 Add the missing `security-scan` invocation to `RELEASING.md`; verify its command against `.github/workflows/test.yml` and retain the existing `release-gate` guidance without duplicating it.
