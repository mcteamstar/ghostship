# Design

One conditional addition to the `ga-portal` volumes list in `compose.py`:

```python
portal_volumes = [
    f"{config.data_dir}/caddy/initial-config.json:/config/initial-config.json:ro",
    f"{resource('portal-data')}:/data",
    f"{resource('portal-admin')}:/run/ga-portal-admin:rw",
]
if config.ga_portal_tls_mode == "tailscale":
    portal_volumes.append("/var/run/tailscale/tailscaled.sock:/var/run/tailscale/tailscaled.sock")
```

Then use `portal_volumes` in the `ga-portal` compose block instead of the inline list.

The socket path `/var/run/tailscale/tailscaled.sock` is the standard location on Linux. The Caddy Tailscale module (`get_certificate: via: tailscale`) uses this path by convention. The mount is read-only from Caddy's perspective but Podman requires `rw` for socket files — omit the `:ro` flag.
