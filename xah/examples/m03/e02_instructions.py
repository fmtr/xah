import asyncio

from xah import classes
from xah.examples.m03.e01_skeleton import Workshop
from xah.instructions.static import Static


class GuidedWorkshop(Workshop):
    instructions = 'Answer in one sentence.'  # (1)!

    @classes
    def Instructions(cls):
        return [Static]  # (2)!


if __name__ == '__main__':
    for source in GuidedWorkshop.Instructions:
        instruction = source(ctx=None, harness_type=GuidedWorkshop)
        print(asyncio.run(instruction.run()))  # (3)!
