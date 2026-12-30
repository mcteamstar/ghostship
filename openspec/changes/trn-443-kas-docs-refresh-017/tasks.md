# Tasks

## 1. Architecture

- [ ] 1.1 Replace the step 7 text in `docs/architecture.md` (line 69). The Kiro sign-in is injected as the KAS vault bundle, which has shipped (H4).
- [ ] 1.2 Replace the seed sentence in `docs/architecture.md` (line 15). The seed was retired with 0.17.x, and there is no kiro-cli database. Remove the pending v0.16.1 text (H5).
- [ ] 1.3 Add the dispatch readiness guard to the dispatch section of `docs/architecture.md` (H7).

## 2. Auth and troubleshooting

- [ ] 2.1 Add `### Upgrading from KiroCrew 0.16.x` under `## Kiro auth` in `docs/auth.md` (H6, D2).
- [ ] 2.2 Add `### Dispatch readiness` under `## Kiro auth` in `docs/auth.md` (H7, D3).
- [ ] 2.3 Add the `kas_api_key_first` precedence note under the api-key method in `docs/auth.md` (L11).
- [ ] 2.4 Add a "Kiro dispatch blocked" entry to `docs/troubleshooting.md` with the symptom, cause and login command (H7).
- [ ] 2.5 Correct the removal claim in `docs/troubleshooting.md` lines 355 to 363 (M11, D4).

## 3. Configuration and README

- [ ] 3.1 Change the `KIRO_IDENTITY_PROVIDER` description in `docs/configuration.md` line 27 to "IAM Identity Center start URL for Kiro logins", and state that Identity Center sign-in needs both a start URL and a region (M10; KAS login rulings decision 2).
- [ ] 3.2 Change the pinned image reference in `docs/configuration.md` line 584 from 0.14.2 to 0.17.1 (M12).
- [ ] 3.3 Replace the kiro-cli-chat memory wording in `docs/configuration.md` lines 572 and 608 with generic terms (M13, D5).
- [ ] 3.4 Replace the kiro-cli model wording in `docs/configuration.md` lines 149 to 150 and 194 (L8).
- [ ] 3.5 Verify, then reword, the mcpServers format wording in `docs/configuration.md` line 474 (L9, D6).
- [ ] 3.6 Change `README.md` line 47 to "A Kiro account, signed in through the KAS login flow" (L10).

## 4. Manual procedure

- [ ] 4.1 In `tests/manual/MANUAL_TEST_DEDICATED_MACHINE.md` lines 138 and 141, state that the legacy `data/ga-kiro-auth` is ignored and kept, and is not used (M9).
- [ ] 4.2 Add Test 8: Kiro sign-in on KiroCrew 0.17.x through Identity Center, covering the open TRN-440 task 8.3 scenarios. It needs a human sign-in (M9).

## 5. Verify

- [ ] 5.1 Grep `docs/` and `README.md` for `kiro-cli`, `0.14.2`, `not yet built` and pending TRN-431 text. Each remaining hit is either history or deliberate.
