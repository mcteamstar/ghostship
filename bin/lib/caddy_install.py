#!/usr/bin/env python3
"""caddy_install.py — Generate Caddy initial-config.json for Ghost Academy.

Replaces the Caddy JSON heredoc in bin/install.sh.  Produces the full
initial-config.json as a Python dict serialised with json.dumps; no
string interpolation.

Usage (CLI):
    python3 bin/lib/caddy_install.py --output <path>

All config is read from environment variables when running as a CLI entry
point (mirroring install.sh's resolved environment).
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import stat
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Portal-token header injected on upstream requests that do not target
# ga-transport (the Radar upstream keeps the token only — its same-origin
# check compares the browser's Host/Origin unchanged).
# Caddy reads the secret from the mounted Podman secret file.
_PORTAL_TOKEN_HEADER = {
    "headers": {
        "request": {
            "set": {
                "X-Transport-Token": ["{file./run/secrets/ga-transport-secret}"]
            }
        }
    }
}

# Portal metadata injected on every upstream request to ga-transport. Caddy's
# set operation replaces any browser-supplied values with the client identity
# and scheme it observed (TRN-389). Transport consumes them only on traffic
# that also carries the validated portal secret.
_TRANSPORT_PORTAL_HEADERS = {
    "headers": {
        "request": {
            "set": {
                "X-Transport-Token": ["{file./run/secrets/ga-transport-secret}"],
                "X-Ghostship-Client-IP": ["{http.vars.ga_portal_client_ip}"],
                "X-Ghostship-Scheme": ["{http.vars.ga_portal_scheme}"],
            }
        }
    }
}

# Post-launch dashboard allocation endpoint on ga-transport
# (transport/server.py _handle_crew_dashboard_post/_delete).
_CREW_DASHBOARD_PATH = "/crews/*/dashboard"
_CREW_DASHBOARD_METHODS = ("POST", "DELETE")


# ---------------------------------------------------------------------------
# Dataclass
# ---------------------------------------------------------------------------

@dataclass
class CaddyConfig:
    """All fields needed to render initial-config.json."""

    port: str = "64057"
    tls_mode: str = "off"        # off | internal | file | acme
    acme_domain: str = ""        # required when tls_mode == "acme"
    certfile: str = ""           # host path to cert, required when tls_mode == "file"
    keyfile: str = ""            # host path to key, required when tls_mode == "file"
    ga_api_key: str = ""         # non-empty → gated routes + 401 handler
    trusted_proxy_cidrs: list[str] = field(default_factory=list)


def _validate_trusted_proxy_cidrs(entries: list[str]) -> list[str]:
    """Validate and normalise configured upstream proxy CIDRs."""
    cidrs = []
    for entry in entries:
        entry = entry.strip()
        if not entry:
            continue
        try:
            cidrs.append(str(ipaddress.ip_network(entry, strict=False)))
        except ValueError:
            raise ValueError(
                f"GA_TRUSTED_PROXY_CIDR contains invalid CIDR {entry!r}"
            ) from None
    return cidrs


def _normalise_trusted_proxy_cidrs(raw: str) -> list[str]:
    """Parse the comma-separated installer setting into canonical CIDRs."""
    if not raw or not raw.strip():
        return []
    return _validate_trusted_proxy_cidrs(raw.split(","))


def _portal_metadata_routes(trusted_proxy_cidrs: list[str]) -> list[dict]:
    """Set default request metadata, then accept forwarded scheme from trusted peers."""
    routes = [
        {
            "@id": "ga-portal-metadata-defaults",
            "handle": [
                {
                    "handler": "vars",
                    # `{client_ip}` is a Caddyfile shorthand; native JSON uses
                    # the underlying request variable placeholder.
                    "ga_portal_client_ip": "{http.vars.client_ip}",
                    "ga_portal_scheme": "{http.request.scheme}",
                }
            ],
            "terminal": False,
        }
    ]
    if trusted_proxy_cidrs:
        routes.append(
            {
                "@id": "ga-portal-metadata-trusted-proxy",
                "match": [{"remote_ip": {"ranges": trusted_proxy_cidrs}}],
                "handle": [
                    {
                        "handler": "vars",
                        "ga_portal_scheme": "{http.request.header.X-Forwarded-Proto}",
                    }
                ],
                "terminal": False,
            }
        )
    return routes


def _trusted_proxy_server_config(trusted_proxy_cidrs: list[str]) -> dict:
    """Caddy server settings needed to validate client IP forwarding headers."""
    if not trusted_proxy_cidrs:
        return {}
    return {
        "trusted_proxies": {"source": "static", "ranges": trusted_proxy_cidrs},
        "client_ip_headers": ["X-Forwarded-For"],
        # Proxies append hops on the right; ignore any client-forged left prefix.
        "trusted_proxies_strict": 1,
    }


# ---------------------------------------------------------------------------
# Generator
# ---------------------------------------------------------------------------

def generate_caddy_config(config: CaddyConfig) -> dict:
    """Return the initial-config.json structure as a Python dict."""

    trusted_proxy_cidrs = _validate_trusted_proxy_cidrs(
        config.trusted_proxy_cidrs
    )

    listen = f":{config.port}"

    # --- TLS stanza and automatic_https ---
    tls_mode = config.tls_mode or "off"
    auto_https: dict | None = None
    tls_stanza: dict

    if tls_mode == "off":
        tls_stanza = {}
        auto_https = {"disable": True}
    elif tls_mode == "tailscale":
        # NOTE: Does not work on rootless Podman — Tailscale daemon uses
        # SO_PEERCRED and denies non-root container processes.
        # Use tls_mode: "file" instead (pre-provision with sudo tailscale cert).
        tls_stanza = {
            "automation": {
                "policies": [
                    {"get_certificate": [{"via": "tailscale"}]}
                ]
            }
        }
    elif tls_mode == "file":
        # Use pre-provisioned cert files mounted into the container at /run/certs/.
        # Provision on the host with: sudo tailscale cert <domain>
        # The mount uses the certfile's parent directory; Caddy must reference
        # the actual filenames, not hardcoded names.
        from pathlib import Path as _Path
        _cert_name = _Path(config.certfile).name if config.certfile else "cert.crt"
        _key_name = _Path(config.keyfile).name if config.keyfile else "cert.key"
        tls_stanza = {
            "certificates": {
                "load_files": [
                    {
                        "certificate": f"/run/certs/{_cert_name}",
                        "key": f"/run/certs/{_key_name}",
                    }
                ]
            }
        }
    elif tls_mode == "acme":
        tls_stanza = {
            "automation": {
                "policies": [
                    {
                        "subjects": [config.acme_domain],
                        "issuers": [{"module": "acme"}],
                    }
                ]
            }
        }
    else:
        # "internal" or any unrecognised value → internal CA
        tls_stanza = {
            "automation": {
                "policies": [
                    {"issuers": [{"module": "internal"}]}
                ]
            }
        }

    # --- Auth routes (gated vs passthrough) ---
    if config.ga_api_key:
        auth_routes = _gated_auth_routes()
    else:
        auth_routes = _passthrough_auth_routes()

    # --- Radar route ---
    if config.ga_api_key:
        radar_route = _gated_radar_route()
    else:
        radar_route = _passthrough_radar_route()

    # --- Dashboard route ---
    dashboard_route = {
        "@id": "ga-transport-dashboard",
        "match": [{"path": ["/dashboard/*"]}],
        "handle": [
            {
                "handler": "reverse_proxy",
                "upstreams": [{"dial": "ga-transport:64057"}],
                **_TRANSPORT_PORTAL_HEADERS,
            }
        ],
    }

    # --- Misc route ---
    misc_route = {
        "@id": "ga-transport-misc",
        "match": [
            {
                "path": [
                    "/health",
                    "/version",
                    "/openapi.json",
                    "/login",
                    "/login*",
                    "/logout",
                    "/logout*",
                    "/crews/*/captain/stop",
                ]
            }
        ],
        "handle": [
            {
                "handler": "reverse_proxy",
                "upstreams": [{"dial": "ga-transport:64057"}],
                **_TRANSPORT_PORTAL_HEADERS,
            }
        ],
    }

    routes = (
        _portal_metadata_routes(trusted_proxy_cidrs)
        + auth_routes + [radar_route, dashboard_route, misc_route]
    )

    # --- Main server ---
    main_server: dict = {
        "listen": [listen],
        "routes": routes,
        **_trusted_proxy_server_config(trusted_proxy_cidrs),
    }
    if auto_https is not None:
        main_server["automatic_https"] = auto_https

    doc: dict = {
        "admin": {"listen": "unix//run/ga-portal-admin/admin.sock|0600"},
        "apps": {
            "http": {
                "servers": {
                    "ga-main": main_server,
                }
            },
            "tls": tls_stanza,
        },
    }

    return doc


# ---------------------------------------------------------------------------
# Route builders
# ---------------------------------------------------------------------------

def _gated_auth_routes() -> list[dict]:
    """Bearer-gated MCP/files routes + 401 handler when GA_API_KEY is set."""
    return [
        {
            "@id": "ga-transport-mcp",
            "match": [
                {
                    "path": ["/mcp*"],
                    "header": {
                        "Authorization": [
                            "Bearer {file./run/secrets/ga-api-key}"
                        ]
                    },
                }
            ],
            "handle": [
                {
                    "handler": "reverse_proxy",
                    "upstreams": [{"dial": "ga-transport:64057"}],
                    **_TRANSPORT_PORTAL_HEADERS,
                }
            ],
        },
        {
            "@id": "ga-transport-files-presigned",
            "match": [
                {
                    "path": ["/files/*"],
                    "query": {"sig": ["*"]},
                }
            ],
            "handle": [
                {
                    "handler": "reverse_proxy",
                    "upstreams": [{"dial": "ga-transport:64057"}],
                    **_TRANSPORT_PORTAL_HEADERS,
                }
            ],
        },
        {
            "@id": "ga-transport-files",
            "match": [
                {
                    "path": ["/files/*"],
                    "header": {
                        "Authorization": [
                            "Bearer {file./run/secrets/ga-api-key}"
                        ]
                    },
                }
            ],
            "handle": [
                {
                    "handler": "reverse_proxy",
                    "upstreams": [{"dial": "ga-transport:64057"}],
                    **_TRANSPORT_PORTAL_HEADERS,
                }
            ],
        },
        {
            # Post-launch dashboard allocation (POST/DELETE
            # /crews/{id}/dashboard). Same Bearer gate as /mcp; the transport
            # re-checks the key itself.
            "@id": "ga-transport-crew-dashboard",
            "match": [
                {
                    "path": [_CREW_DASHBOARD_PATH],
                    "method": list(_CREW_DASHBOARD_METHODS),
                    "header": {
                        "Authorization": [
                            "Bearer {file./run/secrets/ga-api-key}"
                        ]
                    },
                }
            ],
            "handle": [
                {
                    "handler": "reverse_proxy",
                    "upstreams": [{"dial": "ga-transport:64057"}],
                    **_TRANSPORT_PORTAL_HEADERS,
                }
            ],
        },
        {
            "@id": "ga-mcp-files-reject",
            "match": [{"path": ["/mcp*", "/files/*", _CREW_DASHBOARD_PATH]}],
            "handle": [
                {
                    "handler": "static_response",
                    "status_code": 401,
                    "headers": {"Www-Authenticate": ["Bearer"]},
                    "body": "Unauthorized",
                }
            ],
        },
    ]


def _passthrough_auth_routes() -> list[dict]:
    """Open passthrough routes when no GA_API_KEY (Tailscale-gated)."""
    return [
        {
            "@id": "ga-transport-mcp",
            "match": [{"path": ["/mcp*"]}],
            "handle": [
                {
                    "handler": "reverse_proxy",
                    "upstreams": [{"dial": "ga-transport:64057"}],
                    **_TRANSPORT_PORTAL_HEADERS,
                }
            ],
        },
        {
            "@id": "ga-transport-files",
            "match": [{"path": ["/files/*"]}],
            "handle": [
                {
                    "handler": "reverse_proxy",
                    "upstreams": [{"dial": "ga-transport:64057"}],
                    **_TRANSPORT_PORTAL_HEADERS,
                }
            ],
        },
        {
            "@id": "ga-transport-crew-dashboard",
            "match": [
                {
                    "path": [_CREW_DASHBOARD_PATH],
                    "method": list(_CREW_DASHBOARD_METHODS),
                }
            ],
            "handle": [
                {
                    "handler": "reverse_proxy",
                    "upstreams": [{"dial": "ga-transport:64057"}],
                    **_TRANSPORT_PORTAL_HEADERS,
                }
            ],
        },
    ]


def _gated_radar_route() -> dict:
    """Session-gated Radar route (forward-auth via reverse_proxy).

    Two properties here are load-bearing for Radar's one mutating route,
    ``POST /api/crews/{id}/auth/refresh`` (TRN-367):

    * The matcher deliberately has no ``method`` constraint, so every method
      goes through the forward-auth gate. Radar is reachable only as the second
      handler of this route, so a request without a valid ``gs_session`` is
      redirected to the login page and never reaches it.
    * The Radar upstream gets the browser's ``Host`` and ``Origin`` unchanged
      (only ``X-Transport-Token`` is set). Radar's same-origin check on that
      POST compares them, so do not override ``Host`` here.
    """
    return {
        "@id": "ga-radar",
        "match": [
            {
                "path": [
                    "/",
                    "/api/crews",
                    "/api/crews/*",
                    "/static/*",
                ]
            }
        ],
        "handle": [
            {
                "handler": "reverse_proxy",
                "upstreams": [{"dial": "ga-transport:64057"}],
                "rewrite": {"method": "GET", "uri": "/dashboard/auth"},
                "headers": {
                    "request": {
                        "set": {
                            "X-Forwarded-Method": ["{http.request.method}"],
                            "X-Forwarded-Uri": ["{http.request.uri}"],
                            "X-Transport-Token": [
                                "{file./run/secrets/ga-transport-secret}"
                            ],
                        }
                    }
                },
                "handle_response": [
                    {
                        "match": {"status_code": [2]},
                        "routes": [{"handle": [{"handler": "vars"}]}],
                    },
                    {
                        "match": {"status_code": [4]},
                        "routes": [
                            {
                                "handle": [
                                    {
                                        "handler": "static_response",
                                        "status_code": 302,
                                        "headers": {
                                            "Location": [
                                                "/dashboard/login?next={http.request.uri}"
                                            ]
                                        },
                                    }
                                ]
                            }
                        ],
                    },
                ],
            },
            {
                "handler": "reverse_proxy",
                "upstreams": [{"dial": "ga-radar:8080"}],
                **_PORTAL_TOKEN_HEADER,
            },
        ],
    }


def _passthrough_radar_route() -> dict:
    """Open passthrough Radar route (Tailscale-gated install)."""
    return {
        "@id": "ga-radar",
        "match": [
            {
                "path": [
                    "/",
                    "/api/crews",
                    "/api/crews/*",
                    "/static/*",
                ]
            }
        ],
        "handle": [
            {
                "handler": "reverse_proxy",
                "upstreams": [{"dial": "ga-radar:8080"}],
                **_PORTAL_TOKEN_HEADER,
            }
        ],
    }


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def _config_from_env() -> CaddyConfig:
    """Build a CaddyConfig from the current environment."""
    env = os.environ
    return CaddyConfig(
        port=env.get("PORT", "64057"),
        tls_mode=env.get("GA_PORTAL_TLS_MODE", "off"),
        acme_domain=env.get("GA_PORTAL_DOMAIN", ""),
        ga_api_key=env.get("GA_API_KEY", ""),
        trusted_proxy_cidrs=_normalise_trusted_proxy_cidrs(
            env.get("GA_TRUSTED_PROXY_CIDR", "")
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate Caddy initial-config.json for Ghost Academy"
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Path to write the generated initial-config.json",
    )
    args = parser.parse_args()

    config = _config_from_env()
    doc = generate_caddy_config(config)
    content = json.dumps(doc, indent=2)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")
    out.chmod(stat.S_IRUSR | stat.S_IWUSR)
    print(f"✓ Caddy initial-config.json written to {out}")


if __name__ == "__main__":
    main()
