import random

import pytest
from acp.schema import SessionConfigSelectOption
from corio import Path
from corio.iterator import ilist

from xah.harness.deps import Feedback
from xah.options.base import Policies, Policy, Select
from xah.options.path import PathRead, PathWrite, SelectPath
from xah.options.profile import Profile
from xah.options.thinking import ThinkingEffort


def choice_values(option):
    return [choice.value for choice in option.options]


def test_thinking_from_catalogue_requires_levels_and_update_support():
    assert ThinkingEffort.from_catalogue({}) is None
    assert ThinkingEffort.from_catalogue({'supported_reasoning_levels': []}) is None
    assert ThinkingEffort.from_catalogue(
        {
            'supported_reasoning_levels': [{'effort': 'low'}],
            'supports_reasoning_effort_updates': False,
        }
    ) is None


def test_thinking_from_catalogue_builds_choices_and_default():
    option = ThinkingEffort.from_catalogue(
        {
            'supported_reasoning_levels': [
                {'effort': 'low', 'description': 'Quick'},
                {'effort': 'high'},
            ],
            'default_reasoning_level': 'medium',
        }
    )
    assert choice_values(option) == ['default', 'low', 'high']
    assert option.options[1].description == 'Quick'
    assert option.options[2].description is None
    assert option.value == 'default'
    assert option.id == option.name == 'ThinkingEffort'
    assert option.category == 'model'


def test_thinking_from_catalogue_carries_previous_only_when_supported():
    previous = ThinkingEffort.from_choices(
        [SessionConfigSelectOption(value='low', name='low'),
         SessionConfigSelectOption(value='high', name='high')],
        'high',
    )
    kept = ThinkingEffort.from_catalogue(
        {'supported_reasoning_levels': [{'effort': 'low'}, {'effort': 'high'}]},
        previous,
    )
    assert kept.value == 'high'
    dropped = ThinkingEffort.from_catalogue(
        {'supported_reasoning_levels': [{'effort': 'low'}], 'default_reasoning_level': 'low'},
        previous,
    )
    assert dropped.value == 'low'
    assert 'high' not in choice_values(dropped)


def test_thinking_from_choices_keeps_current_and_model_settings():
    option = ThinkingEffort.from_choices([SessionConfigSelectOption(value='low', name='low')], 'low')
    assert choice_values(option) == ['low']
    assert option.model_settings == {'openai_reasoning_effort': 'low'}
    default = ThinkingEffort.from_choices([SessionConfigSelectOption(value='low', name='low')], None)
    assert default.value == 'default'
    assert default.model_settings == {}


@pytest.mark.parametrize('seed', [7, 2024, 999331])
def test_thinking_invariants_under_seeded_fuzzing(seed):
    rng = random.Random(seed)
    for _ in range(60):
        efforts = rng.sample(['minimal', 'low', 'medium', 'high', 'xlarge'], rng.randint(1, 5))
        current = rng.choice([None, 'default', *efforts, 'absent'])
        option = ThinkingEffort.from_choices(
            [SessionConfigSelectOption(value=effort, name=effort) for effort in efforts],
            current,
        )
        values = choice_values(option)
        assert option.supports(option.value)
        assert ('default' in values) == (current not in efforts)
        assert option.value in values
        expected = {} if option.value == 'default' else {'openai_reasoning_effort': option.value}
        assert option.model_settings == expected


def test_select_set_value_support_and_notification():
    notified = []

    class Watched(Select):
        def notify(self, deps):
            notified.append(self.value)

    watched = Watched.from_values('watch', values=['a', 'b'], value='a', description=None)
    assert watched.supports('b') and not watched.supports('z')
    assert watched.set_value('z', None) is False
    assert watched.value == 'a'
    assert watched.set_value('b', None) is True
    assert watched.value == 'b' and notified == ['b']


def test_policy_values_enabled_and_approval_matrix():
    assert [policy.value for policy in Policies] == [
        'disabled', 'requestable', 'approval', 'auto', 'full',
    ]
    assert all(policy.description for policy in Policies)
    policy = Policy.from_value('sample')
    assert policy.id == 'sample/Policy' and policy.name == 'sample/Policy'
    assert policy.description == 'Tool access policy.'
    assert choice_values(policy) == ['disabled', 'requestable', 'approval', 'auto', 'full']
    assert policy.options[0].description == 'The tool is unavailable.'
    for value, (enabled, approval) in {
        'disabled': (False, False),
        'requestable': (True, True),
        'approval': (True, True),
        'auto': (True, False),
        'full': (True, False),
    }.items():
        policy.current_value = value
        assert policy.enabled is enabled
        assert policy.approval is approval


def test_select_get_name_and_from_values_descriptions():
    assert Select.get_name() == 'Select'
    assert Policy.get_name('tool') == 'tool/Policy'
    option = Select.from_values(
        None, values=list(Policies), value='auto', description='Pick one.',
    )
    assert option.id == 'Select'
    assert option.description == 'Pick one.'
    assert [choice.description for choice in option.options][:2] == [
        'The tool is unavailable.',
        'Approve the first call to switch this toolset to Auto for this session.',
    ]
    plain = Select.from_values(None, values=['raw'], value='raw', description=None)
    assert plain.options[0].description is None


def test_profile_keys_normalize_and_merge_without_mutating():
    first = Profile(name='one', options={'PathRead': '/x', 'todo/Policy': 'auto'})
    assert first.options == {'path_read': '/x', 'todo_policy': 'auto'}
    assert Profile.key('some_tool/PolicyName') == 'some_tool_policy_name'
    second = Profile(name='two', options={'path_read': '/y', 'extra': 'k'})
    before_first = dict(first.options)
    before_second = dict(second.options)
    merged = Profile.merge(first, second)
    assert merged.name == 'one two'
    assert merged.options == {'path_read': '/y', 'todo_policy': 'auto', 'extra': 'k'}
    assert dict(first.options) == before_first and dict(second.options) == before_second


@pytest.mark.parametrize('seed', [11, 5150])
def test_profile_merge_invariants_under_seeded_fuzzing(seed):
    rng = random.Random(seed)
    keys = ['path_read', 'path_write', 'todo_policy', 'model']
    for _ in range(40):
        profiles = [
            Profile(
                name=f'p{index}',
                options={key: f'{key}-{index}' for key in rng.sample(keys, rng.randint(1, 4))},
            )
            for index in range(rng.randint(1, 4))
        ]
        snapshots = [dict(profile.options) for profile in profiles]
        merged = Profile.merge(*profiles)
        expected = {}
        for profile in profiles:
            expected.update(profile.options)
        assert merged.options == expected
        assert merged.name == ' '.join(profile.name for profile in profiles)
        assert [dict(profile.options) for profile in profiles] == snapshots


def make_cwd(tmp_path):
    for name in ['b_dir', 'a_dir', 'a_dir/deep', '.hidden', '__pycache__', 'node_modules']:
        (tmp_path / name).mkdir(parents=True, exist_ok=True)
    # SelectPath.cwd is a corio Path; pytest hands out a pathlib.Path.
    return Path(tmp_path).resolve()


class PathDeps:
    """Minimal deps exposing options and the PathRead class for set_value."""

    PathRead = PathRead

    def __init__(self, options):
        self.options = options
        self.feedback = Feedback()


def test_select_path_from_cwd_skips_noise_and_sorts(tmp_path):
    cwd = make_cwd(tmp_path)
    option = SelectPath.from_cwd(cwd=cwd)
    values = choice_values(option)
    assert values[0] == '/'
    assert Path(values[1]).is_absolute()
    assert values[2] == '.'
    assert values[3:] == ['a_dir', 'a_dir/deep', 'b_dir']
    assert option.value == Path(cwd).resolve()
    assert option.current_value == SelectPath.DEFAULT


def test_select_path_delegation_grants_and_refuses(tmp_path):
    cwd = make_cwd(tmp_path)
    parent = PathRead.from_cwd(cwd=cwd)
    child = PathWrite.from_cwd(cwd=cwd)
    granted = cwd / 'a_dir'
    child.delegate(parent, granted)
    assert child.value == granted
    assert choice_values(child) == [str(granted)]
    child.current_value = str(cwd / 'b_dir')
    with pytest.raises(ValueError, match='outside the delegated'):
        child.value


def test_path_write_set_value_narrows_contained_read_root(tmp_path):
    cwd = make_cwd(tmp_path)
    read = PathRead.from_cwd(cwd=cwd)
    write = PathWrite.from_cwd(cwd=cwd)
    deps = PathDeps(ilist([read, write]))
    assert read.set_value('a_dir/deep', deps)
    write.set_value('a_dir', deps)
    assert read.value == (cwd / 'a_dir').resolve()
    assert write.value == (cwd / 'a_dir').resolve()


def test_path_write_set_value_leaves_outside_read_root(tmp_path):
    cwd = make_cwd(tmp_path)
    read = PathRead.from_cwd(cwd=cwd)
    write = PathWrite.from_cwd(cwd=cwd)
    deps = PathDeps(ilist([read, write]))
    write.set_value('b_dir', deps)
    assert read.value == Path(cwd).resolve()
    assert read.current_value == '.'
