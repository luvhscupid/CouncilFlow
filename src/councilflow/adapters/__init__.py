"""Host adapters; the core never imports host code except through this registry."""
from .claude_code import ClaudeCode
from .codex import Codex

ADAPTERS = {ClaudeCode.host_id: ClaudeCode, Codex.host_id: Codex}
