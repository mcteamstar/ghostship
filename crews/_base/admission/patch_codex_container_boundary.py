"""Let Codex use the crew container as its execution boundary (TRN-396).

KiroCrew 0.14.2 defaults Codex ACP to a nested, prompting mode and refuses its
Codex route when the OS credential mask is disabled. Ghostship deliberately
runs Codex with agent-full-access inside a rootless Podman crew, per the
operator's container-boundary policy. This patch sets Codex's required and
preferred ACP mode to agent-full-access and permits only the explicit Codex +
effective sandbox=off combination; all other enforced harnesses and sandbox
modes retain KiroCrew's floor check. The build fails closed if upstream changes.
"""
from importlib.util import find_spec
from pathlib import Path


ORIGINAL = '''    if credential_mask_applies(mode):
        return ""'''
REPLACEMENT = '''    # TRN-396: a Codex crew is intentionally bounded by its rootless Podman
    # container, not KiroCrew's nested process sandbox. The operator accepts
    # that credentials in this crew's home are readable by that crew.
    if backend == "codex" and mode == "off":
        return ""
    if credential_mask_applies(mode):
        return ""'''


def patch(source: str) -> str:
    if source.count(ORIGINAL) != 1:
        raise RuntimeError(
            "KiroCrew Codex sandbox floor changed; review TRN-396 container-boundary patch"
        )
    return source.replace(ORIGINAL, REPLACEMENT, 1)


ORIGINAL_PERMISSION_DOC = '''#: codex-acp's default ``agent`` mode permits writes inside the workspace without
#: asking. Its ACP v1 ``mode`` selector is the enforceable boundary: ``read-only``
#: still permits passive READS -- ACP v1 has no way to require a prompt for those
#: -- but commands and changes request approval. That residual read gap does not
#: close and this option cannot close it; what makes it survivable is the
#: OS-boundary mask in ``acp_tool_gate.adapter_hidden_credential_dirs``, which
#: denies the child everything on the read-gate floor except the harness's own
#: token store.'''
REPLACEMENT_PERMISSION_DOC = '''#: Ghostship TRN-396 selects Codex ACP's ``agent-full-access`` mode so tool
#: commands run without a nested bubblewrap sandbox or approval prompt. The
#: rootless Podman container is the OS boundary, and credentials in the crew
#: home are intentionally accessible to Codex.'''

ORIGINAL_PERMISSION = '    ACP_BACKEND_CODEX: ("mode", "read-only"),'
REPLACEMENT_PERMISSION = '''    # TRN-396: rootless Podman is the OS execution boundary for Codex crews.
    ACP_BACKEND_CODEX: ("mode", "agent-full-access"),'''

ORIGINAL_PREFERRED_DOC = '''#: Codex's ``read-only`` mode makes Codex build its own OS sandbox (bubblewrap,
#: Seatbelt) inside Crew's, which Crew's seccomp filter and macOS both refuse, so
#: no command runs inside Codex's own sandbox; one runs only when Codex asks to
#: leave that sandbox and Crew's gate approves the ask, still inside Crew's wrap.
#: ``external-sandbox`` (offered only when the harness sets
#: ``CODEX_ACP_EXTERNAL_SANDBOX=true``) runs commands inside Crew's wrap with
#: Codex's ``untrusted`` approvals, so unsafe commands and edits still ask, while a
#: command Codex counts as safe (a plain read) runs without reaching Crew's gate.
#: ``resolve_spawn_masks`` refuses every unwrapped tier, so the host sandbox this
#: mode relies on is always there. Crew writes it only while the operator turned
#: ``agent.codex_external_sandbox`` on (:func:`codex_external_sandbox_enabled`); the
#: spawn env always lets the adapter offer it, and an offer alone changes nothing.'''
REPLACEMENT_PREFERRED_DOC = '''#: Keep Codex's preferred ACP mode aligned with the required ``agent-full-access``
#: value below. Codex does not start its nested OS sandbox or ask for approval;
#: Ghostship confines the crew with the rootless Podman container.'''

ORIGINAL_PREFERRED = '    ACP_BACKEND_CODEX: ("mode", "external-sandbox"),'
REPLACEMENT_PREFERRED = '''    # TRN-396: never let adapter options restore a nested sandbox or approval mode.
    ACP_BACKEND_CODEX: ("mode", "agent-full-access"),'''

ORIGINAL_LIMITATION = '''#: Every known limitation, in the order a chat shows them.
#:
#: codex: Crew writes ``mode=external-sandbox`` only when the adapter offers it and
#: ``agent.codex_external_sandbox`` is on (:func:`permission_value_for`); otherwise
#: the session keeps ``read-only``, whose own OS sandbox Crew's sandbox refuses, so
#: no command runs inside Codex's own sandbox; one runs only when Codex asks to
#: leave that sandbox and Crew's gate approves the ask, still inside Crew's wrap.
#: The condition is that same write, so the notice cannot disagree with what the
#: session writes. No codex-acp release offers the mode yet
#: (agentclientprotocol/codex-acp#732 is unmerged), so ``fixed_in`` is empty.
KNOWN_LIMITATIONS: tuple[KnownLimitation, ...] = (
    KnownLimitation(
        id="codex_shell_in_crew_sandbox",
        harness=ACP_BACKEND_CODEX,
        missing_config_value=ACP_BACKEND_PREFERRED_PERMISSION_CONFIG[ACP_BACKEND_CODEX],
        message=(
            "Shell commands, git included, cannot run inside Codex's own sandbox in "
            "this codex chat: Kiro Crew keeps Codex in its read-only mode, whose own "
            "sandbox cannot start inside Kiro Crew's sandbox. Codex may then ask to "
            "run a command outside its own sandbox. Kiro Crew answers that request "
            "as it answers any other command: it asks you unless this chat already "
            "lets the command run, and the command still runs inside Kiro Crew's "
            "sandbox. A command that runs can read every file Codex reads, "
            "including ~/.codex/auth.json, so avoid Trust mode in codex chats. "
            "codex-acp's external-sandbox mode avoids the failed first try; no "
            "release adds it yet (agentclientprotocol/codex-acp#732), and Kiro Crew "
            "uses it only when agent.codex_external_sandbox is on."
        ),
        # ``ACP_BACKEND_NODE_ADAPTER_PACKAGES[codex]``, spelled out: this leaf may not
        # import ``backends_launch``; a test holds the two equal.
        needs_adapter="@agentclientprotocol/codex-acp",
        fixed_in="",
    ),
)'''
REPLACEMENT_LIMITATION = '''#: Ghostship pins Codex to full ACP access and uses the Podman container as its boundary.
KNOWN_LIMITATIONS: tuple[KnownLimitation, ...] = ()'''


def patch_routing(source: str) -> str:
    replacements = (
        (ORIGINAL_PERMISSION_DOC, REPLACEMENT_PERMISSION_DOC, "Codex permission-mode documentation"),
        (ORIGINAL_PERMISSION, REPLACEMENT_PERMISSION, "Codex required permission mode"),
        (ORIGINAL_PREFERRED_DOC, REPLACEMENT_PREFERRED_DOC, "Codex preferred-mode documentation"),
        (ORIGINAL_PREFERRED, REPLACEMENT_PREFERRED, "Codex preferred permission mode"),
        (ORIGINAL_LIMITATION, REPLACEMENT_LIMITATION, "Codex shell limitation notice"),
    )
    for original, replacement, label in replacements:
        if source.count(original) != 1:
            raise RuntimeError(f"KiroCrew {label} changed; review TRN-396 container-boundary patch")
        source = source.replace(original, replacement, 1)
    return source


if __name__ == "__main__":
    for module, apply_patch in (
        ("kiro_crew.agent_sdk.tool_gate", patch),
        ("kiro_crew.agent_sdk.backends_routing", patch_routing),
    ):
        spec = find_spec(module)
        if spec is None or spec.origin is None:
            raise RuntimeError(f"KiroCrew module not found: {module}")
        target = Path(spec.origin)
        target.write_text(apply_patch(target.read_text()))
