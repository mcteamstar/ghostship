# Proposal

## Why

`portal.tls_mode: "tailscale"` is a supported ghostship config option that generates Caddy's `get_certificate: via: tailscale` config. However, the ga-portal compose block (`compose.py`) does not mount the host Tailscale daemon socket into the container. Without the socket, Caddy cannot call the Tailscale daemon to request or renew certificates. The portal starts, waits for HTTPS, and the health check times out. This was confirmed when attempting to enable carrier MCP HTTPS for kiro v3 (PRO-37).

## What Changes

- In `compose.py`, when `ga_portal_tls_mode == "tailscale"`, add `/var/run/tailscale/tailscaled.sock:/var/run/tailscale/tailscaled.sock` to the ga-portal volumes list. The Caddy Tailscale module uses the standard socket path.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
None.

## Impact

- `bin/lib/compose.py`: portal volumes block gains a conditional socket mount
- Installations using `tls_mode: "tailscale"` will now work correctly
- Installations using `tls_mode: "off"`, `"internal"`, or `"acme"` are unaffected
