"""Historical review labels must not conceal actual execution or uncertainty."""
from types import SimpleNamespace

import pytest

from agent_server.services.task_board import group_column


@pytest.mark.parametrize('phase,status,own_review,group_review,recovering,expected', [
    ('dispatching','idle',None,'reviewing',False,'doing'),
    # AI review is active work. Only a human decision enters the inbox.
    ('dispatching','idle','reviewing','reviewing',False,'doing'),
    ('dispatching','waiting_approval','reviewing','reviewing',False,'review'),
    ('sent','error','decision_required','reviewing',True,'review'),
    ('unknown','idle',None,'reviewing',False,'doing'),
    ('unknown','idle',None,None,False,'todo'),
    ('unknown','running','reviewing','reviewing',False,'doing'),
    ('sent','error','reviewing','reviewing',True,'todo'),
    ('sent','error','reviewing','reviewing',False,'doing'),
])
def test_dispatch_priority(phase,status,own_review,group_review,recovering,expected):
    group={'phase':'ready','reviewState':group_review,'candidates':[{'sessionId':'s','phase':phase}]}
    sessions={'s': SimpleNamespace(status=status,reviewState=own_review)}
    assert group_column(group,sessions,{'s':{'recovering':recovering}})==expected
