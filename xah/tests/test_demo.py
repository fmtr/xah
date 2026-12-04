from types import SimpleNamespace

import pytest

from xah.examples.m04.e04_gallery import Demo, GalleryWorkshop
from xah.harness.base import Harness


@pytest.mark.asyncio
async def test_demo_menu_and_samples():
    assert Demo not in Harness.Commands
    assert Demo in GalleryWorkshop.Commands
    menu = await Demo(request=SimpleNamespace(argument='')).run()
    assert not menu.updates
    assert '/demo all' in menu.text
    samples = await Demo(request=SimpleNamespace(argument='all')).run()
    *messages, start, done = samples.updates
    assert {m.content.type for m in messages} == {'text', 'image', 'audio', 'resource_link', 'resource'}
    assert start.tool_call_id == done.tool_call_id
    assert done.status == 'completed'
    assert {c.type for c in done.content} == {'diff', 'content'}
