from xah.harness.deps import Feedback


def test_late_actions_preserve_keyed_passive_updates():
    feedback = Feedback()
    feedback.enqueue_action('a1')
    feedback.notify('p1', key='k')
    feedback.enqueue_action('a1')
    feedback.enqueue_action('a2')
    assert feedback.ready.is_set()
    assert feedback.take_actions().split() == ['a1', 'a2']
    feedback.notify('p2', key='k')
    assert len(feedback) == 1
    assert 'p2' in feedback[0].content
    assert feedback.ready.is_set()


def test_delivered_actions_are_not_replayed():
    feedback = Feedback()
    feedback.enqueue_action('a1')
    feedback.clear()
    assert not feedback.actions
    assert not feedback.ready.is_set()
    feedback.enqueue_action('a2')
    assert feedback.take_actions() == 'a2'
    assert not feedback.ready.is_set()
