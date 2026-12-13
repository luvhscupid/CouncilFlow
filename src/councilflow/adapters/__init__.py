"""Host adapters; the core never imports host code except through this registry."""
from .claude_code import ClaudeCode

ADAPTERS = {ClaudeCode.host_id: ClaudeCode}
