## 1. Configure and resolve routes

- [x] 1.1 Add validated Claude and Codex profile settings to the YAML loader, config examples and runtime configuration. Distinguish absent, explicit native and custom endpoints.
- [x] 1.2 Add a shared route resolver. Preserve profile selection and model precedence, validate credential method compatibility, and reject unsafe combinations before credential use.

## 2. Apply route selection throughout crew operations

- [x] 2.1 Use the resolver for login helpers and crew creation, applying the backend's endpoint and key together to the selected container.
- [x] 2.2 Record route identity and check it during wake, credential refresh, dispatch and recovery. Cover legacy registry records and report recreation requirements without exposing keys.

## 3. Validate and document

- [x] 3.1 Add regression coverage for both backends, simultaneous hosted and custom profiles, implicit and explicit selection, legacy fallback, model precedence, login isolation and route drift.
- [x] 3.2 Document profile routing, native endpoint selection, API-key login, model defaults and recreation. Hand off environment-specific Supply configuration and live smoke tests to TRN-395.
- [x] 3.3 Verify a fresh Corsair Codex crew uses the selected Responses endpoint and model. Initialize its native API-key store via stdin and test the generated provider configuration and error redaction. Record Supply-specific inference compatibility findings for TRN-395.

Corsair verification on `9d9f4333` used the Codex Supply profile with Qwen. The disposable crew ran a task before and after a cold wake. Its managed provider route and unrelated MCP settings survived the wake.
