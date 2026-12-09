from pydantic import SecretStr

from corio import dm


class Trello(dm.Base):
    """

    Trello connection settings.

    """

    url: str = "https://api.trello.com"
    key: SecretStr | None = None
    token: SecretStr | None = None
