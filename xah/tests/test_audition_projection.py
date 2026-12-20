import pytest

from xah.toolsets.audition.toolset import Audition


@pytest.mark.parametrize('name, arguments, marker', [
    ('Launch', dict(project='iris'), 'iris'),
    ('Configure', dict(id='a77', options={'mode': 'lime'}), 'lime'),
    ('Prompt', dict(id='a77', message='violet'), 'violet'),
    ('Respond', dict(id='a77', request=17, option_id='amber'), 'amber'),
    ('Inspect', dict(id='a77', view='tools', turn=2, cursor=41), '41'),
    ('Cancel', dict(id='a77'), 'a77'),
    ('Close', dict(id='a77'), 'a77'),
])
def test_start(name, arguments, marker):
    projection = Audition.project_start(f'Audition-{name}', raw_input=arguments)
    assert projection.content
    assert marker in projection.title + projection.content[0].content.text
    if 'id' in arguments:
        assert arguments['id'] in projection.title
