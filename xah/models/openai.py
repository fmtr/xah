from functools import cached_property

import httpx2
from pydantic_ai import ModelSettings
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIResponsesModel
from pydantic_ai.providers.openai import OpenAIProvider

from xah.commands.providers import ProviderCommand
from xah.models.base import CatalogueModel, Provider


class OpenAICommand(ProviderCommand):
    """Manage OpenAI models."""

    NAME = 'openai'


class StrataCommand(ProviderCommand):
    """Manage Strata models."""

    NAME = 'strata'


class CatalogueBackend(OpenAIProvider):
    def __init__(self, name: str, **options):
        super().__init__(**options)
        self.catalogue_name = name

    @property
    def name(self) -> str:
        return self.catalogue_name


class OpenAICompatible(Provider):
    model_type = OpenAIResponsesModel
    model_settings = ModelSettings(openai_reasoning_summary='detailed')
    compaction_threshold = 2 / 3

    @cached_property
    def client_options(self):
        return {}

    @cached_property
    def backend(self) -> CatalogueBackend:
        options = dict(self.client_options)
        retries = self.settings.providers.connection.retries
        if retries and 'http_client' not in options:
            options['http_client'] = httpx2.AsyncClient(transport=httpx2.AsyncHTTPTransport(retries=retries))
        return CatalogueBackend(self.name, **options)

    @cached_property
    def context_windows(self) -> dict[str, int]:
        return {}

    def build(self, name: str) -> CatalogueModel:
        profile = {}
        if name in self.context_windows:
            profile['context_window'] = self.context_windows[name]
        model = self.model_type(name, provider=self.backend, settings=self.model_settings, profile=profile)
        return CatalogueModel(
            model_id=model.model_id,
            name=model.model_id,
            override=model,
            CONTEXT_COMPACTION_THRESHOLD=self.compaction_threshold,
        )

    async def discover(self) -> list[str]:
        catalogue = self.backend.client.models.list()
        names = [model.id async for model in catalogue]
        return names


class OpenAI(OpenAICompatible):
    Command = OpenAICommand
    name = 'openai'
    seeds = ('gpt-6-luna',)

    @property
    def is_available(self) -> bool:
        return bool(self.settings.providers.openai.api_key or self.settings.providers.openai.base_url)

    @cached_property
    def client_options(self):
        settings = self.settings.providers.openai
        api_key = settings.api_key.get_secret_value() if settings.api_key else 'api-key-not-set'
        return {'api_key': api_key, 'base_url': settings.base_url or 'https://api.openai.com/v1'}


class Strata(OpenAICompatible):
    Command = StrataCommand
    name = 'strata'
    # Strata's /v1/models does not advertise reasoning levels. Deployments
    # can declare them for known models without probing the on-demand server.
    reasoning_levels = {}

    @cached_property
    def thinking_options(self):
        from acp.schema import SessionConfigSelectOption
        from xah.options.thinking import ThinkingEffort

        return {
            name: ThinkingEffort.from_choices([SessionConfigSelectOption(value=v, name=v) for v in levels])
            for name, levels in self.reasoning_levels.items()
        }

    def thinking_option(self, name):
        return self.thinking_options.get(name)
    seeds = ()
    model_type = OpenAIChatModel
    model_settings = ModelSettings()
    compaction_threshold = 0.8
