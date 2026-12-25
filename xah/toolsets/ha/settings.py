from pydantic import SecretStr

from corio import dm


class HomeAssistant(dm.Base):
    """

    Home Assistant connection settings.

    """

    url: str | None = None
    token: SecretStr | None = None
