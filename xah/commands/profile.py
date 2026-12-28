from corio.strings import join_natural
from pydantic_acp import SlashCommandResult
from pydantic_settings import CliPositionalArg

from xah.commands.base import Command
from xah.options.profile import Profile


class ProfileCommand(Command):
    """

    List profiles or apply named profiles from left to right: /profile [names ...].

    """

    NAME = 'profile'
    names: CliPositionalArg[list[str]] = []

    async def run(self) -> SlashCommandResult:
        """

        List configured profiles or merge and apply the named ones.

        """
        profiles = self.deps.settings.profiles.name
        if not self.names:
            return SlashCommandResult(text=join_natural(profiles) or 'No profiles configured.')
        for name in self.names:
            if name not in profiles:
                return SlashCommandResult(text=f'Unknown profile: {name}')
        selected = [profiles[name] for name in self.names]
        profile = Profile.merge(*selected)
        self.deps.apply_profile(profile)
        self.request.agent.model = self.deps.model
        await self.deps.update_config()
        return SlashCommandResult(text=f'Applied profile: {profile.name}')
