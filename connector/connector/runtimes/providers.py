from __future__ import annotations

from connector.runtime_protocol import RuntimeProvider
from connector.runtimes.acp.profiles.pi.provider import pi_acp_provider
from connector.runtimes.claude.provider import ClaudeProvider
from connector.runtimes.codex.provider import CodexProvider
from connector.runtimes.dsh.provider import DshProvider


def default_runtime_providers() -> tuple[RuntimeProvider, ...]:
    from connector.runtimes.custom_cli import configured_providers
    native=(CodexProvider(), ClaudeProvider(), DshProvider(), pi_acp_provider())
    return (*native,*configured_providers({p.runtime_type for p in native}))
