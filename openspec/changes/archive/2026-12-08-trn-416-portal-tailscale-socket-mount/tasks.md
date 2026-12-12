# Tasks

## 1. Fix compose.py

- [x] 1.1 In `bin/lib/compose.py`, extract the ga-portal volumes into a local list and conditionally append `/var/run/tailscale/tailscaled.sock:/var/run/tailscale/tailscaled.sock` when `config.ga_portal_tls_mode == "tailscale"`. Verify by running the compose generation with `tls_mode: "tailscale"` and confirming the socket mount appears in the output `compose.yml`.

## 2. Fix health check for tailscale TLS mode

- [x] 2.1 In `bin/lib/install_main.py`, update the probe URL construction so that when `ga_portal_tls_mode == "tailscale"` the probe uses `ga_portal_domain` as the host rather than `127.0.0.1`. The cert is issued for the domain; a localhost probe causes a TLS name mismatch. Same fix in `bin/lib/start_main.py`. Verify by running `ghostship install` with `tls_mode: tailscale` and confirming health check passes.

## 3. Test on <deploy-host>

- [x] 3.1 Set `portal.tls_mode: "tailscale"` in the deploy repo's `hyperv/<deploy-host>/ghostship.yaml`, deploy <deploy-host> (`./deploy.sh <deploy-host>`), and confirm: (a) ga-portal starts and passes health check, (b) `curl -v https://<deploy-host>.your-tailnet.ts.net/mcp` returns 401 with a valid Let's Encrypt cert, (c) kiro v3 carrier tools load in the resource catalogue.

## Workflow follow-up

- Once merged, update the deploy repo `hyperv/<deploy-host>/ghostship.yaml` to `tls_mode: "tailscale"` and deploy to complete the prerequisite enablement task.
