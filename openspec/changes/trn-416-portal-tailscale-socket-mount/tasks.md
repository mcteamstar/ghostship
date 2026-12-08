# Tasks

## 1. Fix compose.py

- [x] 1.1 In `bin/lib/compose.py`, extract the ga-portal volumes into a local list and conditionally append `/var/run/tailscale/tailscaled.sock:/var/run/tailscale/tailscaled.sock` when `config.ga_portal_tls_mode == "tailscale"`. Verify by running the compose generation with `tls_mode: "tailscale"` and confirming the socket mount appears in the output `compose.yml`.

## 2. Test on starport

- [ ] 2.1 Set `portal.tls_mode: "tailscale"` in adjutant's `hyperv/starport/ghostship.yaml`, deploy starport (`./deploy.sh starport`), and confirm: (a) ga-portal starts and passes health check, (b) `curl -v https://starport.penguin-piano.ts.net/mcp` returns 401 with a valid Let's Encrypt cert, (c) kiro v3 carrier tools load in the resource catalogue.

## Workflow follow-up

- Once merged, update adjutant `hyperv/starport/ghostship.yaml` to `tls_mode: "tailscale"` and deploy to complete PRO-37.
