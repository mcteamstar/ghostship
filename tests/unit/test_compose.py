"""Unit tests for bin/lib/compose.py.

Tests run without Podman or any live container infrastructure.

Coverage:
(a) Minimal config produces all three services.
(b) With GA_API_KEY set the secret mount appears.
(c) Without GA_API_KEY no ga-api-key secret is declared.
(d) Missing required field raises ValueError.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Ensure the vendored PyYAML is on the path for the import
REPO_ROOT = Path(__file__).resolve().parents[2]
VENDOR = REPO_ROOT / "bin" / "lib" / "vendor"
if str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

from bin.lib.compose import ComposeConfig, _config_from_env, generate_compose  # noqa: E402

import yaml  # noqa: E402 (vendored)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _minimal_config(**overrides) -> ComposeConfig:
    """Return a minimal valid ComposeConfig with optional overrides."""
    base = dict(
        data_dir="/data/ghost-academy",
        podman_sock="/run/user/1000/podman/podman.sock",
        port="64057",
        host="127.0.0.1",
        portal_bind="127.0.0.1",
        ga_host_url="http://localhost:64057",
        dashboard_port_range_start="64058",
        dashboard_port_range_end="64121",
    )
    base.update(overrides)
    return ComposeConfig(**base)


def _parsed(config: ComposeConfig) -> dict:
    """Return the generated YAML parsed back to a dict."""
    return yaml.safe_load(generate_compose(config))


# ---------------------------------------------------------------------------
# (a) Minimal config — three services, both networks
# ---------------------------------------------------------------------------

class TestMinimalConfig:
    def test_all_three_services_present(self) -> None:
        doc = _parsed(_minimal_config())
        services = doc["services"]
        assert "ga-transport" in services
        assert "ga-portal" in services
        assert "ga-radar" in services

    def test_both_networks_declared(self) -> None:
        doc = _parsed(_minimal_config())
        networks = doc.get("networks", {})
        assert "ga-portside" in networks
        assert "ga-starboard" in networks

    def test_transport_on_both_networks(self) -> None:
        doc = _parsed(_minimal_config())
        transport_nets = doc["services"]["ga-transport"]["networks"]
        assert "ga-portside" in transport_nets
        assert "ga-starboard" in transport_nets

    def test_radar_on_portside_only(self) -> None:
        doc = _parsed(_minimal_config())
        radar_nets = doc["services"]["ga-radar"]["networks"]
        assert "ga-portside" in radar_nets
        assert "ga-starboard" not in radar_nets

    def test_portal_on_portside_only(self) -> None:
        doc = _parsed(_minimal_config())
        portal_nets = doc["services"]["ga-portal"]["networks"]
        assert "ga-portside" in portal_nets
        assert "ga-starboard" not in portal_nets

    def test_transport_bearer_secret_present(self) -> None:
        doc = _parsed(_minimal_config())
        assert "ga-transport-secret" in doc["services"]["ga-transport"]["secrets"]
        assert "ga-transport-secret" in doc["secrets"]

    def test_ga_portal_data_volume_present(self) -> None:
        doc = _parsed(_minimal_config())
        assert "ga-portal-data" in doc["volumes"]

    def test_admin_socket_volume_is_mounted_only_by_portal_and_transport(self) -> None:
        doc = _parsed(_minimal_config())
        services = doc["services"]
        portal_mounts = services["ga-portal"]["volumes"]
        transport_mounts = services["ga-transport"]["volumes"]

        assert "ga-portal-admin:/run/ga-portal-admin:rw" in portal_mounts
        assert "ga-portal-admin:/run/ga-portal-admin:ro" in transport_mounts
        assert all(
            not mount.startswith("ga-portal-admin:")
            for mount in services["ga-radar"].get("volumes", [])
        )
        assert "ga-portal-admin" in doc["volumes"]
        assert all("2019" not in port for port in services["ga-portal"]["ports"])

    def test_transport_secret_bind_guard_defaults_to_false(self) -> None:
        doc = _parsed(_minimal_config())
        env = doc["services"]["ga-transport"]["environment"]
        assert env["GA_REQUIRE_SECRET_ON_EXTERNAL_BIND"] == "false"

    def test_transfer_budgets_are_passed_to_transport(self) -> None:
        doc = _parsed(_minimal_config(
            ga_max_upload_bytes="1234",
            ga_max_archive_bytes="2345",
            ga_max_archive_members="3456",
            ga_max_bundle_storage_bytes="4567",
        ))
        env = doc["services"]["ga-transport"]["environment"]
        assert env["GA_MAX_UPLOAD_BYTES"] == "1234"
        assert env["GA_MAX_ARCHIVE_BYTES"] == "2345"
        assert env["GA_MAX_ARCHIVE_MEMBERS"] == "3456"
        assert env["GA_MAX_BUNDLE_STORAGE_BYTES"] == "4567"

    def test_service_order(self) -> None:
        """Service insertion order must be ga-transport, ga-radar, ga-portal."""
        doc = _parsed(_minimal_config())
        keys = list(doc["services"].keys())
        assert keys == ["ga-transport", "ga-radar", "ga-portal"]

    def test_trusted_proxy_cidr_is_passed_through_when_empty_or_configured(self) -> None:
        for cidr in ("", "10.0.0.0/8,2001:db8::/32"):
            doc = _parsed(_minimal_config(ga_trusted_proxy_cidr=cidr))
            env = doc["services"]["ga-transport"]["environment"]
            assert env["GA_TRUSTED_PROXY_CIDR"] == cidr


# ---------------------------------------------------------------------------
# (b) With GA_API_KEY — secret mount appears
# ---------------------------------------------------------------------------

class TestWithApiKey:
    def test_api_key_secret_in_transport(self) -> None:
        doc = _parsed(_minimal_config(ga_api_key="test-secret-key"))
        assert "ga-api-key" in doc["services"]["ga-transport"]["secrets"]

    def test_api_key_secret_in_portal(self) -> None:
        doc = _parsed(_minimal_config(ga_api_key="test-secret-key"))
        assert "ga-api-key" in doc["services"]["ga-portal"]["secrets"]

    def test_api_key_in_top_level_secrets(self) -> None:
        doc = _parsed(_minimal_config(ga_api_key="test-secret-key"))
        assert "ga-api-key" in doc["secrets"]
        assert doc["secrets"]["ga-api-key"] == {"external": True}


# ---------------------------------------------------------------------------
# (c) Without GA_API_KEY — no ga-api-key secret declared
# ---------------------------------------------------------------------------

class TestWithoutApiKey:
    def test_no_api_key_secret_in_transport(self) -> None:
        doc = _parsed(_minimal_config(ga_api_key=""))
        assert "ga-api-key" not in doc["services"]["ga-transport"]["secrets"]

    def test_no_api_key_secret_in_portal(self) -> None:
        doc = _parsed(_minimal_config(ga_api_key=""))
        assert "ga-api-key" not in doc["services"]["ga-portal"]["secrets"]

    def test_no_api_key_in_top_level_secrets(self) -> None:
        doc = _parsed(_minimal_config(ga_api_key=""))
        assert "ga-api-key" not in doc["secrets"]

    def test_resource_prefix_is_scoped_without_changing_service_dns(self) -> None:
        doc = _parsed(_minimal_config(
            resource_prefix="e2e-run-123", ga_api_key="test-api-key"
        ))
        assert doc["services"]["ga-transport"]["container_name"] == "e2e-run-123-transport"
        assert doc["services"]["ga-portal"]["container_name"] == "e2e-run-123-portal"
        assert "e2e-run-123-portside" in doc["networks"]
        assert "e2e-run-123-starboard" in doc["networks"]
        assert "e2e-run-123-transport-secret" in doc["secrets"]
        assert {
            "source": "e2e-run-123-transport-secret",
            "target": "ga-transport-secret",
        } in doc["services"]["ga-transport"]["secrets"]
        assert {
            "source": "e2e-run-123-api-key",
            "target": "ga-api-key",
        } in doc["services"]["ga-transport"]["secrets"]
        assert {
            "source": "e2e-run-123-transport-secret",
            "target": "ga-transport-secret",
        } in doc["services"]["ga-radar"]["secrets"]
        assert (
            doc["services"]["ga-radar"]["environment"]["TRANSPORT_URL"]
            == "http://ga-transport:64057"
        )
        assert (
            doc["services"]["ga-transport"]["environment"]["GA_RESOURCE_PREFIX"]
            == "e2e-run-123"
        )


# ---------------------------------------------------------------------------
# (d) Missing required field raises ValueError
# ---------------------------------------------------------------------------

class TestRequiredFields:
    def test_empty_data_dir_raises(self) -> None:
        with pytest.raises(ValueError, match="data_dir"):
            ComposeConfig(data_dir="", podman_sock="/run/user/1000/podman/podman.sock")

    def test_empty_podman_sock_raises(self) -> None:
        with pytest.raises(ValueError, match="podman_sock"):
            ComposeConfig(data_dir="/data", podman_sock="")


# ---------------------------------------------------------------------------
# Conditional sections
# ---------------------------------------------------------------------------

class TestConditionalSections:
    def test_orders_dir_bind_mount_present(self) -> None:
        doc = _parsed(_minimal_config(ga_orders_dir="/host/orders"))
        volumes = doc["services"]["ga-transport"]["volumes"]
        assert "/host/orders:/mnt/orders:ro" in volumes

    def test_orders_dir_bind_mount_absent(self) -> None:
        doc = _parsed(_minimal_config(ga_orders_dir=""))
        volumes = doc["services"]["ga-transport"]["volumes"]
        assert all(":mnt/orders" not in v for v in volumes)

    def test_tls_bind_mount_present(self) -> None:
        doc = _parsed(_minimal_config(
            ga_tls_certfile="/certs/server.crt",
            ga_tls_keyfile="/certs/server.key",
        ))
        volumes = doc["services"]["ga-transport"]["volumes"]
        assert "/certs:/mnt/tls:ro" in volumes

    def test_tls_bind_mount_absent(self) -> None:
        doc = _parsed(_minimal_config())
        volumes = doc["services"]["ga-transport"]["volumes"]
        assert all(":mnt/tls" not in v for v in volumes)

    def test_tls_env_vars_set_when_certfile_provided(self) -> None:
        doc = _parsed(_minimal_config(
            ga_tls_certfile="/certs/server.crt",
            ga_tls_keyfile="/certs/server.key",
        ))
        env = doc["services"]["ga-transport"]["environment"]
        assert env["GA_TLS_CERTFILE"] == "/mnt/tls/server.crt"
        assert env["GA_TLS_KEYFILE"] == "/mnt/tls/server.key"

    def test_tls_env_vars_empty_without_certfile(self) -> None:
        doc = _parsed(_minimal_config())
        env = doc["services"]["ga-transport"]["environment"]
        assert env["GA_TLS_CERTFILE"] == ""
        assert env["GA_TLS_KEYFILE"] == ""

    def test_orders_dir_env_var_set(self) -> None:
        doc = _parsed(_minimal_config(ga_orders_dir="/host/orders"))
        env = doc["services"]["ga-transport"]["environment"]
        assert env["GA_ORDERS_DIR"] == "/mnt/orders"

    def test_orders_dir_env_var_empty(self) -> None:
        doc = _parsed(_minimal_config())
        env = doc["services"]["ga-transport"]["environment"]
        assert env["GA_ORDERS_DIR"] == ""


class TestTransportSecretBindGuard:
    def test_enabled_guard_is_serialized_for_transport(self) -> None:
        doc = _parsed(_minimal_config(ga_require_secret_on_external_bind="true"))
        env = doc["services"]["ga-transport"]["environment"]
        assert env["GA_REQUIRE_SECRET_ON_EXTERNAL_BIND"] == "true"

    def test_standalone_generator_reads_guard_setting_from_environment(
        self, monkeypatch
    ) -> None:
        monkeypatch.setenv("DATA_DIR", "/data/ghost-academy")
        monkeypatch.setenv("PODMAN_SOCK", "/run/user/1000/podman/podman.sock")
        monkeypatch.setenv("GA_REQUIRE_SECRET_ON_EXTERNAL_BIND", "true")

        doc = _parsed(_config_from_env())

        env = doc["services"]["ga-transport"]["environment"]
        assert env["GA_REQUIRE_SECRET_ON_EXTERNAL_BIND"] == "true"


# ---------------------------------------------------------------------------
# Portal port range
# ---------------------------------------------------------------------------

class TestPortalPorts:
    def test_default_host_publishes_only_loopback(self) -> None:
        doc = _parsed(_minimal_config())
        ports = doc["services"]["ga-portal"]["ports"]
        assert "127.0.0.1:64057:64057" in ports
        assert "127.0.0.1:64058-64121:64058-64121" in ports

    def test_main_port_binding(self) -> None:
        doc = _parsed(_minimal_config(
            host="127.0.0.1",
            portal_bind="127.0.0.1",
            port="64057",
            dashboard_port_range_start="64058",
            dashboard_port_range_end="64121",
        ))
        ports = doc["services"]["ga-portal"]["ports"]
        assert "127.0.0.1:64057:64057" in ports

    def test_dashboard_port_range_binding(self) -> None:
        doc = _parsed(_minimal_config(
            portal_bind="127.0.0.1",
            dashboard_port_range_start="64058",
            dashboard_port_range_end="64121",
        ))
        ports = doc["services"]["ga-portal"]["ports"]
        assert "127.0.0.1:64058-64121:64058-64121" in ports

    @pytest.mark.parametrize("host", ["192.168.1.10", "0.0.0.0"])
    def test_custom_host_changes_only_published_port_bindings(self, host: str) -> None:
        doc = _parsed(_minimal_config(host=host, portal_bind=host))
        portal = doc["services"]["ga-portal"]
        transport = doc["services"]["ga-transport"]

        assert f"{host}:64057:64057" in portal["ports"]
        assert f"{host}:64058-64121:64058-64121" in portal["ports"]
        assert transport["environment"]["GA_TRANSPORT_BIND"] == "0.0.0.0"
        assert transport["environment"]["GA_PORTAL_HOST"] == host


def test_config_from_env_reads_trusted_proxy_cidr(monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", "/data/ghost-academy")
    monkeypatch.setenv("PODMAN_SOCK", "/run/user/1000/podman/podman.sock")
    monkeypatch.setenv("GA_TRUSTED_PROXY_CIDR", "10.0.0.0/8")
    assert _config_from_env().ga_trusted_proxy_cidr == "10.0.0.0/8"
