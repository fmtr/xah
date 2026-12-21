from pydantic import SecretStr

from corio import dm


class GoogleWorkspace(dm.Base):
    """OAuth settings for Google Workspace MCP servers."""

    client_id: SecretStr | None = None
    client_secret: SecretStr | None = None
    token_encryption_key: SecretStr | None = None
    callback_port: int | None = None
    callback_timeout: float = 600
