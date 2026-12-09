"""Resolve the inference route that belongs to a crew's credential profile."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class InferenceRoute:
    base_url: str
    model_default: str | None

    def record(self) -> dict:
        return asdict(self)


def resolve_route(config, backend: str, profile: str, method: str | None,
                  credential: dict | None = None) -> InferenceRoute | None:
    if backend == "claude":
        profiles, default_url = config.ga_claude_profiles, config.anthropic_base_url
        if method != "api-key":
            default_url = ""
    elif backend == "codex":
        profiles, default_url = config.ga_codex_profiles, config.openai_base_url
    else:
        return None
    settings = profiles.get(profile, {})
    # Credential-stored URL wins over config, which wins over backend default.
    cred_url = (credential or {}).get("base_url") or ""
    config_url = settings.get("base_url", default_url) or ""
    base_url = cred_url or config_url
    if profiles and method and method != "api-key":
        if settings.get("base_url"):
            raise ValueError(f"{backend} profile {profile!r} requires API-key login for its custom endpoint.")
        base_url = ""
    model_default = settings.get("model", {}).get("default")
    return InferenceRoute(base_url, model_default)


def check_route(config, podman, crew: dict, method: str | None,
                credential: dict | None = None) -> InferenceRoute | None:
    backend = crew.get("acp_backend") or "kiro"
    profile = crew.get("acp_profile") or "default"
    route = resolve_route(config, backend, profile, method, credential=credential)
    if route is None:
        return None
    recorded = crew.get("inference_route")
    if recorded is None and getattr(config, f"ga_{backend}_profiles"):
        # Older records have no route. URL is immutable in the container env.
        key = "ANTHROPIC_BASE_URL" if backend == "claude" else "OPENAI_BASE_URL"
        env = podman.container_inspect(crew["container"]).get("Config", {}).get("Env") or []
        current_url = next((item.partition("=")[2] for item in env if item.startswith(key + "=")), "")
        recorded = InferenceRoute(current_url, None).record()
    if recorded is not None and recorded != route.record():
        raise ValueError(
            "Crew inference route changed. Restore the launch-time route and apply "
            "the configuration so you can save the workspace with evac. Then apply "
            "the new route, recreate the crew, and supply the saved workspace. "
            "See docs/configuration.md."
        )
    return route
