import asyncio
from types import SimpleNamespace

from xah import classes
from xah.commands.test import Test
from xah.examples.m03.e04_toolsets import LookupWorkshop


class DemoWorkshop(LookupWorkshop):
    @classes
    def Commands(cls):
        return [Test]  # (1)!


if __name__ == '__main__':
    command, = DemoWorkshop.Commands
    menu = command(request=SimpleNamespace(argument=''))  # (2)!
    print(asyncio.run(menu.run()).text)
