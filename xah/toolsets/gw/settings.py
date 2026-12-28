from enum import StrEnum

from pydantic import Field, SecretStr

from corio import dm


class GmailScope(StrEnum):
    """

    Gmail authorization scopes requested during the OAuth flow.

    """

    READONLY = "https://www.googleapis.com/auth/gmail.readonly"
    MODIFY = "https://www.googleapis.com/auth/gmail.modify"
    LABELS = "https://www.googleapis.com/auth/gmail.labels"
    COMPOSE = "https://www.googleapis.com/auth/gmail.compose"
    SEND = "https://www.googleapis.com/auth/gmail.send"
    METADATA = "https://www.googleapis.com/auth/gmail.metadata"
    SETTINGS_BASIC = "https://www.googleapis.com/auth/gmail.settings.basic"
    SETTINGS_SHARING = "https://www.googleapis.com/auth/gmail.settings.sharing"
    FULL = "https://mail.google.com/"


class GoogleWorkspace(dm.Base):
    """

    OAuth settings for Google Workspace MCP servers.

    """

    client_id: SecretStr | None = None
    client_secret: SecretStr | None = None
    token_encryption_key: SecretStr | None = None
    callback_port: int | None = None
    callback_timeout: float = 600
    scopes: list[GmailScope] = Field(default_factory=lambda: [GmailScope.MODIFY], min_length=1)
