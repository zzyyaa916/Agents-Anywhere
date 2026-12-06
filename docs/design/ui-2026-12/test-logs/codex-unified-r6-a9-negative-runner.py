"""Run new real-PG/HTTP regression against archived preceding Server source."""
import json,sys
from pathlib import Path
base=Path(__file__).resolve().parents[5]/'.ui-unified-r6-tools/a9-baseline/server'
sys.path.insert(0,str(base))
import agent_server.services.task_board as board
import agent_server.infra.repositories.review_loop as repository
assert Path(board.__file__).is_relative_to(base)
assert Path(repository.__file__).is_relative_to(base)
print(json.dumps({'baseline':'281054520790d030e0f6d66a5951ad40eab8f3f6','boardSource':board.__file__,'progressSource':repository.__file__}),flush=True)
import pytest
raise SystemExit(pytest.main(['-o','pythonpath='+str(base),'tests/test_board_review_integration.py','-k','other_candidate_durable_queue','-q','--tb=short']))
