"""Canonical container-side infrastructure constants.

A zero-dependency leaf module: the single home for the infrastructure
constants that were previously duplicated across lifecycle.py, server.py,
podman.py, captain.py, and monitors.py.

This module MUST NOT import from any other ``transport.*`` module. Its purpose
is to be safe to import from anywhere in the transport package — including
podman.py and captain.py, which cannot import lifecycle.py without creating a
load-time cycle — without dragging in a heavyweight module just to reach a
plain integer or string constant.

Config fields and env-var names deliberately do NOT live here; they belong in
config.py.
"""

from __future__ import annotations

# ── Crew gateway ──────────────────────────────────────────────────────────────
# KiroCrew gateway port — fixed by upstream, not configurable from this transport.
CREW_GATEWAY_PORT = 5476

# ── Container / volume naming prefixes ────────────────────────────────────────
CREW_CONTAINER_PREFIX = "gs-"
CREW_VOLUME_PREFIX = "gs-vol-"
CREW_HOME_VOLUME_PREFIX = "gs-home-"

# ── Podman networks ───────────────────────────────────────────────────────────
GA_PORTSIDE_NETWORK = "ga-portside"
GA_STARBOARD_NETWORK = "ga-starboard"

# glibc resolver options for every container the transport creates on a
# bridge network. "no-aaaa" resolves IPv4 only. On macOS, Podman's DNS
# forwarder (gvproxy) answers AAAA queries with SERVFAIL after ~4s, so each
# dual-stack lookup stalls 5-20s; kiro-cli's Kiro profile fetch then times out
# and login stores no profile. ga-starboard has IPv6 disabled, so nothing is lost.
CONTAINER_DNS_OPTIONS: tuple[str, ...] = ("no-aaaa",)

# ── Worker personas ───────────────────────────────────────────────────────────
PERSONA_NAMES = ("ghost", "spectre", "banshee", "wraith", "reaper", "raven")

# ── Container-side helper scripts ─────────────────────────────────────────────
# Helper scripts baked into the crew image at /scripts/ by the Containerfile
# (see transport/container_scripts/).
SCRIPTS_DIR = "/scripts"

# ── Admiral public key ────────────────────────────────────────────────────────
# Mount point for the Admiral Ed25519 public key, delivered as a read-only
# Podman secret at container_create time.
#
# This MUST stay outside the home and workspace volumes. Podman creates the
# intermediate directories for a secret mount target as root:root, so a target
# under /home/kirocrew leaves the crew unable to write its own config.json and
# the entrypoint dies before the gateway binds.
#
# crews/_base/admission/verify-admiral-sig hardcodes this same path; the two
# must be changed together.
ADMIRAL_PUBKEY_PATH = "/run/secrets/.admiral_public_key"
