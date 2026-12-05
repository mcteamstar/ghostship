# Tasks

## 1. Enforce proxy trust

- [x] 1.1 Add shared verified client-source and scheme resolution. Exercise direct IPv4/IPv6 peers, valid configured proxies, bad or missing metadata, and the no-address fallback in auth middleware tests.
- [x] 1.2 Wire verified Portal metadata into the installer-generated routes and runtime dashboard routes that target Transport. Assert both sets overwrite those values and preserve route authorization. Verify the metadata and proof stay out of the crew HTTP and WebSocket proxy requests.
- [x] 1.3 Use verified attribution for bearer lockout and denied-request audits and verified scheme for HSTS and redirects. Assert separate Portal clients with empty custom CIDRs, stable peer fallback, HTTPS without redirect loops, and unchanged dashboard login and request-volume limits.

## 2. Verify ingress compatibility

- [x] 2.1 Run the auth, dashboard, Caddy, and proxy tests. Verify the standard Portal route and a configured custom proxy retain their expected address and scheme on a disposable stack.
