from xah import classes
from xah.examples.m03.e02_instructions import GuidedWorkshop
from xah.models.openai import OpenAI


class ConnectedWorkshop(GuidedWorkshop):
    @classes
    def Providers(cls):
        return [OpenAI]  # (1)!


if __name__ == '__main__':
    for provider in ConnectedWorkshop.Providers:
        for model_name in provider.seeds:  # (2)!
            print(f'{provider.name}: {model_name}')
