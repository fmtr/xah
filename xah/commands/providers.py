from xah.auth import AuthCard

from pydantic_acp import SlashCommandResult
from pydantic_settings import CliSubCommand

from xah.commands.base import Command


class Login(Command):
    """Start or resume browser sign-in."""

    async def run(self):
        auth = self.component.Auth
        card = AuthCard(self.request.session, self.component.name)
        message = await auth.auth_flow.start(card, self.deps)
        return SlashCommandResult(text=message)


class Status(Command):
    """Check the current login status."""

    async def run(self):
        message = await self.component.Auth.auth_flow.status()
        return SlashCommandResult(text=message)


class Auth(Login):
    """Sign in or check connection status."""

    login: CliSubCommand[Login]
    status: CliSubCommand[Status]

    async def run(self):
        result = await self.run_subs()
        if result.ran:
            return result.result
        return await super().run()


class ServiceCommand(Command):
    async def run(self):
        result = await self.run_subs()
        if result.ran:
            return result.result
        return SlashCommandResult(text=f'Use /{self.command_name} --help to list commands.')


class Models(Command):
    """Refresh the catalogue for this session."""

    async def run(self):
        await self.deps.refresh_models(self.component)
        return SlashCommandResult(text=f'Refreshed {self.component.name} models.')


class ProviderCommand(ServiceCommand):
    models: CliSubCommand[Models]

    @property
    def component(self):
        return self.deps.providers.name[self.command_name]
