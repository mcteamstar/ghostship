# Tasks

## 1. Extend the credential store

- [x] 1.1 Add optional `base_url` parameter to `CredentialStore.put()` in `transport/credentials.py`. Persist it in the JSON envelope only when non-empty. Update `get()` docstring to document the field. Add unit tests covering: store with URL, store without URL, round-trip, URL not leaked by status.

## 2. Update route resolution

- [x] 2.1 Update `resolve_route()` in `transport/inference_routes.py` to accept an optional `credential: dict | None` argument. When the credential carries a non-empty `base_url`, use it in place of the config profile URL. Update `check_route()` to load the credential via `_cred_store.get()` and pass it to `resolve_route()`. Add unit tests for credential-URL wins, config-URL fallback, neither-URL fallback, and immutability check still fires when credential URL changes.

## 3. Accept URL in login HTTP endpoints

- [x] 3.1 Update `_handle_login_claude_api_key_post` and `_handle_login_codex_api_key_post` (or their shared helper) in `transport/login.py` to read an optional `url` field from the request body and pass it to `cred_store.put()`. Reject `url` on OAuth and setup-token paths with 400. Add unit tests for: URL stored on api-key login, URL rejected on non-api-key path, missing URL preserves existing behavior.

## 4. Add `--url` to the CLI and update `auth status`

- [x] 4.1 Add `--url <endpoint>` flag to `ghostship auth login` in `bin/ghostship` (or the `ghostship` CLI file). Pass it in the POST body. Reject `--url` when `--method` is `identity-center` or `builder-id` with an error message. Update `ghostship auth status` output to print the stored URL (if any) for each profile. Update the usage string and any relevant docs.
