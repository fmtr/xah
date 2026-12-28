from __future__ import annotations

from typing import TYPE_CHECKING

from xah.auth import AuthCard

from pydantic_acp import SlashCommandResult
from pydantic_settings import CliSubCommand

from xah.commands.base import Command

if TYPE_CHECKING:
    from xah.models.base import Provider


class Login(Command):
    """

    Start or resume browser sign-in.

    """

    async def run(self) -> SlashCommandResult:
        """

        Start or resume the provider's browser sign-in.

        """
        auth = self.component.Auth
        card = AuthCard(self.request.session, self.component.name)
        message = await auth.auth_flow.start(card, self.deps)
        return SlashCommandResult(text=message)


class Status(Command):
    """

    Check the current login status.

    """

    async def run(self) -> SlashCommandResult:
        """

        Report the provider's current sign-in state.

        """
        message = await self.component.Auth.auth_flow.status()
        return SlashCommandResult(text=message)


class Auth(Login):
    """

    Sign in or check connection status.

    """

    login: CliSubCommand[Login]
    status: CliSubCommand[Status]

    async def run(self) -> SlashCommandResult:
        """

        Run the login or status subcommand, defaulting to login.

        """
        result = await self.run_subs()
        if result.ran:
            return result.result
        return await super().run()


class ServiceCommand(Command):
    """

    Slash-command group that delegates work to its subcommands.

    """

    async def run(self) -> SlashCommandResult:
        """

        Delegate to a subcommand, or ask for --help when none is given.

        """
        result = await self.run_subs()
        if result.ran:
            return result.result
        return SlashCommandResult(text=f'Use /{self.command_name} --help to list commands.')


class Models(Command):
    """

    Refresh the catalogue for this session.

    """

    async def run(self) -> SlashCommandResult:
        """

        Refresh this provider's model catalogue.

        """
        await self.deps.refresh_models(self.component)
        return SlashCommandResult(text=f'Refreshed {self.component.name} models.')


class ProviderCommand(ServiceCommand):
    """

    Manage one model provider and refresh its catalogue.

    """

    models: CliSubCommand[Models]

    @property
    def component(self) -> Provider:
        """

        The provider named by this command.

        """
        return self.deps.providers.name[self.command_name]
