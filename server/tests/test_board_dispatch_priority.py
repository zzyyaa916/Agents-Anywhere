"""Historical review labels must not conceal actual execution or uncertainty."""
from types import SimpleNamespace

import pytest

from agent_server.services.task_board import group_column


@pytest.mark.parametrize('phase,status,own_review,group_review,recovering,expected', [
    ('dispatching','idle',None,'reviewing',False,'doing'),
    ('dispatching','idle','reviewing','reviewing',False,'review'),
    ('unknown','idle',None,'reviewing',False,'review'),
    ('unknown','idle',None,None,False,'review'),
    ('unknown','running','reviewing','reviewing',False,'doing'),
    ('sent','error','reviewing','reviewing',True,'doing'),
    ('sent','error','reviewing','reviewing',False,'review'),
])
def test_dispatch_priority(phase,status,own_review,group_review,recovering,expected):
    group={'phase':'ready','reviewState':group_review,'candidates':[{'sessionId':'s','phase':phase}]}
    sessions={'s': SimpleNamespace(status=status,reviewState=own_review)}
    assert group_column(group,sessions,{'s':{'recovering':recovering}})==expected
