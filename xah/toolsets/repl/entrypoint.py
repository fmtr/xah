from xah.settings import Settings


def main() -> None:
    Settings().launch()
    from xah.toolsets.repl.harness import CodeHarness

    CodeHarness.launch()


if __name__ == "__main__":
    main()
