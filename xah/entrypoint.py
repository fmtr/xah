

from xah.settings import Settings


def main() -> None:
    """

    Launch the harness ACP server from command-line settings.

    """
    Settings().launch()
    from xah.harness.base import HarnessAcp
    HarnessAcp.launch_sync()



if __name__ == "__main__":
    main()
