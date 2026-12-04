from xah import classes
from xah.examples.m05.e01_options import Scope, ScopedNotes, ScopeWorkshop
from xah.instructions.base import Instruction


class Audience(Instruction):
    async def run(self):
        notes = self.ctx.deps.toolsets.all.cls[ScopedNotes]
        if notes.options.cls[Scope].value == 'everyone':  # (1)!
            return 'The notebook is set to everyone. Introduce multiple results as a list.'
        return 'The notebook is set to one person. Ask for a name if none was given.'


class GuidedNotes(ScopeWorkshop):
    @classes
    def Instructions(cls):
        return [*super().Instructions, Audience]  # (2)!


if __name__ == '__main__':
    GuidedNotes.launch()
