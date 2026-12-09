## 1. Report available storage

- [x] 1.1 Build a bounded, cached Podman graph root capacity helper. Verify valid, zero, missing, malformed, inconsistent, and slow responses.
- [x] 1.2 Add the byte field to launch outcomes, MCP crews and internal fleet status. Verify Podman errors retain their original details and measurement failure leaves launch behavior intact.

## 2. Expose and verify in Radar

- [x] 2.1 Add the typed field and Free disk summary stat. Cover normal, low, zero, missing, and null readings.
- [x] 2.2 Document the graph root estimate and storage layout limits. With deployment approval, compare the API and Radar against Podman guest storage on Corsair and Podman host storage on Carrier.

Corsair Radar and Podman agreed at 52.2 GiB. Carrier Radar, MCP and the Linux Podman graph root agreed at 91.9 GiB. Both deployments used Ghostship commit `9d9f4333`.
