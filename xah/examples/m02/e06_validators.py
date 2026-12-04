from xah import classes
from xah.examples.m02.e01_tool import AgeTool
from xah.examples.m02.e02_toolset import UserFactsToolset
from xah.examples.m02.e03_harness import DemoHarness
from xah.toolsets.base.tool import ValidationAbort


class NamedUser(AgeTool):
    async def validate(self):
        if not self.user.strip():  # (1)!
            raise ValidationAbort('Supply a name for the lookup.')


class LookupMessages(AgeTool):
    async def validate(self):
        validation = self.validation  # (3)!
        messages = validation.messages
        if self.user.isdecimal():
            messages.errors.append('Use a name, not a numeric ID.')
        if self.user != self.user.strip():
            messages.warnings.append('Leave off surrounding spaces next time.')
        if self.user == '*':
            validation.approval = True  # (4)!
            messages.approval.append('Allow a wildcard lookup?')
            messages.decline.append('Ask for one person by name instead.')


class CheckedAge(AgeTool):
    @classes
    def Validators(cls):
        return [NamedUser, LookupMessages]  # (2)!


class CheckedFacts(UserFactsToolset):
    @classes
    def Tools(cls):
        return [CheckedAge]


class CheckedHarness(DemoHarness):
    @classes
    def Toolsets(cls):
        return [CheckedFacts]


if __name__ == '__main__':
    CheckedHarness.launch()
