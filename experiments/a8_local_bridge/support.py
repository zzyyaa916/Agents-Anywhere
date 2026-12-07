"""Local synthetic supplier and server lifecycle for isolated prototype tests only."""
from __future__ import annotations

import asyncio
import base64
import json
import socket
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse

from experiments.a8_local_bridge.bridge import MAX_BODY, decode_payload


def fake_tokens(label='A'):
    def encode(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip('=')
    claims = {'https://api.openai.com/profile': {'email': label + '@example.invalid'},
              'https://api.openai.com/auth': {'chatgpt_account_id': 'workspace-' + label,
                                             'chatgpt_user_id': 'user-' + label, 'chatgpt_plan_type': 'pro'},
              'exp': 4102444800}
    return {'access_token': encode({'alg': 'RS256'}) + '.' + encode(claims) + '.synthetic-signature',
            'account_id': 'workspace-' + label}


@asynccontextmanager
async def serve(app, *, port=0):
    sock = socket.socket()
    sock.bind(('127.0.0.1', port))
    sock.listen(32)
    sock.setblocking(False)
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, access_log=False,
        log_level='critical', timeout_graceful_shutdown=1, limit_concurrency=40, proxy_headers=False,
        ws_max_size=MAX_BODY, ws_max_queue=1))
    task = asyncio.create_task(server.serve(sockets=[sock]))
    async with asyncio.timeout(5):
        while not server.started:
            if task.done():
                await task
            await asyncio.sleep(0.005)
    try:
        yield f'http://127.0.0.1:{port}', port
    finally:
        server.should_exit = True
        await asyncio.wait_for(task, 5)
        sock.close()


class Supplier:
    def __init__(self):
        self.app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        self.usage_gate = asyncio.Event()
        self.usage_gate.set()
        self.model_gate = asyncio.Event()
        self.model_gate.set()
        self.model_delay = 0.01
        self.failures = 0
        self.redirect = False
        self.disconnects = 0
        self.requests = 0
        self.usage_requests = 0
        self.closed_streams = 0
        self.tool = False
        self.tool_sent = False
        self.tool_output_observed = False
        self.turns = []
        self.paths = []
        @self.app.middleware('http')
        async def record_path(request, call_next):
            self.paths.append(request.url.path)
            return await call_next(request)
        self.app.add_api_route('/responses', self.model, methods=['POST'])
        self.app.add_api_route('/usage', self.usage, methods=['GET'])
        self.app.add_api_route('/models', lambda: {'data': []}, methods=['GET'])
        self.app.add_api_route('/api/codex/accounts/check', lambda: {
            'accounts': [{'id': 'workspace-A', 'plan_type': 'pro', 'can_access_with_session': True,
                          'workspace_backend_origin': 'https://chatgpt.com',
                          'account_routing_override': 'NO_CONSTRAINT'}],
            'account_ordering': ['workspace-A'], 'default_account_id': 'workspace-A'}, methods=['GET'])

    async def usage(self, request: Request):
        self.usage_requests += 1
        await self.usage_gate.wait()
        for label in ('A', 'B'):
            if (request.headers.get('authorization') == 'Bearer ' + fake_tokens(label)['access_token']
                    and request.headers.get('chatgpt-account-id') == 'workspace-' + label):
                return {'account_id': 'workspace-' + label, 'user_id': 'user-' + label}
        return JSONResponse({'error': 'synthetic rejected credential'}, status_code=401)

    async def model(self, request: Request):
        self.requests += 1
        body = decode_payload(await request.body(), request.headers.get('content-encoding'))
        metadata = json.loads(request.headers.get('x-codex-turn-metadata', '{}'))
        self.turns.append((metadata.get('thread_id'), metadata.get('turn_id')))
        if self.redirect:
            return RedirectResponse('http://127.0.0.1:1/forbidden', status_code=307)
        if self.failures:
            self.failures -= 1
            return JSONResponse({'error': {'message': 'synthetic retryable failure'}}, status_code=503)
        tool_request = None
        if self.tool and not self.tool_sent:
            tools = body.get('tools', [])
            names = []
            for tool in tools:
                if tool.get('type') == 'function':
                    names.append(tool.get('name'))
                if tool.get('type') == 'namespace':
                    names.extend(tool['name'] + '.' + entry['name'] for entry in tool.get('tools', []))
            for name in names:
                if name in {'exec_command', 'functions.exec_command', 'shell_command', 'functions.shell_command'}:
                    tool_request = name
                    break
        self.tool_output_observed |= any(item.get('type') == 'function_call_output' for item in body.get('input', []))
        if tool_request:
            self.tool_sent = True
            key = 'command' if tool_request.endswith('shell_command') else 'cmd'
            item = {'type': 'function_call', 'id': 'fc_fixture', 'call_id': 'call_fixture',
                    'name': tool_request, 'arguments': json.dumps({key: 'printf A8_TOOL_FIXTURE'})}
        else:
            item = {'id': 'msg_fixture', 'type': 'message', 'status': 'completed', 'role': 'assistant',
                    'content': [{'type': 'output_text', 'text': 'synthetic stream reply', 'annotations': []}]}
        response = {'id': 'resp_fixture', 'object': 'response', 'status': 'completed', 'model': body.get('model'),
                    'output': [item], 'usage': {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}}

        async def chunks():
            def event(kind, **values):
                return ('event: ' + kind + '\ndata: ' + json.dumps({'type': kind, **values}) + '\n\n').encode()
            try:
                yield event('response.created', response={'id': 'resp_fixture', 'status': 'in_progress', 'output': []})
                await self.model_gate.wait()
                yield event('response.output_item.added', output_index=0, item=item)
                if item['type'] == 'message':
                    for text in ('synthetic ', 'stream ', 'reply'):
                        await asyncio.sleep(self.model_delay)
                        yield event('response.output_text.delta', output_index=0, content_index=0,
                                    item_id=item['id'], delta=text)
                yield event('response.output_item.done', output_index=0, item=item)
                if self.disconnects:
                    self.disconnects -= 1
                    return  # EOF before response.completed, never a false normal completion.
                yield event('response.completed', response=response)
            finally:
                self.closed_streams += 1
        return StreamingResponse(chunks(), media_type='text/event-stream')
