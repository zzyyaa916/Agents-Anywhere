"""Isolated A-8 HTTP/SSE prototype. No product hooks, credential persistence or debit endpoint."""
from __future__ import annotations

import asyncio
import hashlib
import io
import ipaddress
import json
import secrets
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import psutil
import zstandard
from connector.runtimes.codex.usage_protocol import (
    consumption_identity,
    consumption_tokens,
)
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

MODEL_ORIGIN = 'https://chatgpt.com/backend-api/codex'
USAGE_URL = 'https://chatgpt.com/backend-api/wham/usage'
HOP = {'host', 'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
       'te', 'trailer', 'transfer-encoding', 'upgrade'}
MAX_BODY = 16 * 1024 * 1024


@dataclass(repr=False)
class Candidate:
    epoch: str
    turn: str
    fingerprint: str
    tokens: object = field(repr=False)
    captured_at: float = field(default_factory=time.monotonic)
    task: asyncio.Task | None = field(default=None, repr=False)
    accepted: bool = False
    identity: dict | None = None
    verified_at: float | None = None


def decode_payload(body, encoding):
    if encoding == 'zstd':
        with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(body)) as reader:
            decoded = reader.read(MAX_BODY + 1)
        if len(decoded) > MAX_BODY:
            raise ValueError('decompressed prototype request size limit')
    elif encoding in (None, 'identity'):
        decoded = body
    else:
        raise ValueError('unsupported prototype request compression')
    return json.loads(decoded)


class LocalBridge:
    def __init__(self, expected_binary: Path, *, test_targets: tuple[str, str] | None = None):
        self.expected_binary = expected_binary.resolve()
        self.model_origin, self.usage_url = test_targets or (MODEL_ORIGIN, USAGE_URL)
        if test_targets:
            for target in test_targets:
                parsed = urlsplit(target)
                if parsed.scheme != 'http' or not ipaddress.ip_address(parsed.hostname).is_loopback or parsed.username or parsed.password:
                    raise ValueError('test targets must be literal loopback HTTP addresses')
        self.epoch = secrets.token_hex(16)
        self.nonce = secrets.token_urlsafe(32)
        self.host = None
        self.port = None
        self.authorized = set()
        self.running = {}
        self.revoked_turns = {}
        self.candidates = {}
        self.client = None
        self.tasks = set()
        self.auth_slots = asyncio.Semaphore(4)
        self.inflight = 0
        self.metrics = {'requests': 0, 'rejected_source': 0, 'peak_inflight': 0, 'verified': 0,
                        'discarded': 0, 'upstream_errors': 0, 'cancelled_streams': 0,
                        'response_bytes': 0, 'peak_auth_tasks': 0}
        self.app = FastAPI(lifespan=self._lifespan, docs_url=None, redoc_url=None, openapi_url=None)
        self.app.add_api_route('/aa/{nonce}/responses', self.relay, methods=['POST'])
        self.app.add_api_route('/aa/{nonce}/models', self.relay, methods=['GET'])

    @asynccontextmanager
    async def _lifespan(self, app):
        async with httpx.AsyncClient(timeout=httpx.Timeout(30, read=120), follow_redirects=False,
                                     trust_env=False) as client:
            self.client = client
            try:
                yield
            finally:
                tasks = tuple(self.tasks)
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                self.candidates.clear()
                self.running.clear()
                self.revoked_turns.clear()
                self.client = None

    def register_host(self, pid: int):
        process = psutil.Process(pid)
        if Path(process.exe()).resolve() != self.expected_binary:
            raise ValueError('host executable does not match the trusted launch')
        if self.host is not None:
            raise ValueError('reset the epoch before registering a replacement host')
        self.host = (pid, process.create_time())

    async def reset_host(self):
        tasks = tuple(self.tasks)
        self.host = None
        self.authorized.clear()
        self.running.clear()
        self.revoked_turns.clear()
        self.candidates.clear()
        self.epoch = secrets.token_hex(16)
        self.nonce = secrets.token_urlsafe(32)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def authorize_thread(self, epoch: str, thread: str):
        if epoch != self.epoch or self.host is None or (thread not in self.authorized and len(self.authorized) >= 32):
            raise ValueError('host epoch or managed thread limit')
        self.authorized.add(thread)

    def started(self, epoch: str, thread: str, turn: str, *, attempt: str):
        if epoch != self.epoch or thread not in self.authorized:
            return
        if self.revoked_turns.get(thread) != turn:
            self.revoked_turns.pop(thread, None)
        self.running[thread] = (turn, attempt, True)
        candidate = self.candidates.get(thread)
        if candidate and candidate.turn != turn:
            self._discard(thread)
        self._verify_when_bound(thread)

    def waiting(self, epoch: str, thread: str, turn: str):
        if epoch == self.epoch and self.running.get(thread, (None,))[0] == turn:
            self.running[thread] = (*self.running[thread][:2], False)
            self._discard(thread)

    def resumed(self, epoch: str, thread: str, turn: str):
        if epoch == self.epoch and self.running.get(thread, (None,))[0] == turn:
            self.running[thread] = (*self.running[thread][:2], True)

    def finished(self, epoch: str, thread: str, turn: str):
        if epoch == self.epoch and self.running.get(thread, (None,))[0] == turn:
            self.running.pop(thread, None)
            self.revoked_turns.pop(thread, None)
            self._discard(thread)

    def invalidate_identity(self):
        self.revoked_turns.update((thread, run[0]) for thread, run in self.running.items())
        for thread in tuple(self.candidates):
            self._discard(thread)

    def revoke_thread(self, thread):
        self.authorized.discard(thread)
        self.revoked_turns.pop(thread, None)
        self.running.pop(thread, None)
        self._discard(thread)

    def _discard(self, thread):
        candidate = self.candidates.pop(thread, None)
        if candidate and candidate.task:
            candidate.task.cancel()

    def source_allowed(self, peer):
        if self.host is None or self.port is None or peer is None:
            return False
        try:
            process = psutil.Process(self.host[0])
            if process.create_time() != self.host[1] or Path(process.exe()).resolve() != self.expected_binary:
                return False
            return any(connection.laddr.ip == peer.host and connection.laddr.port == peer.port
                       and connection.raddr and connection.raddr.port == self.port
                       and ipaddress.ip_address(connection.raddr.ip).is_loopback
                       for connection in process.net_connections(kind='tcp'))
        except (psutil.Error, OSError):
            return False

    def _verify_when_bound(self, thread):
        candidate = self.candidates.get(thread)
        if (candidate is None or self.revoked_turns.get(thread) == candidate.turn or not candidate.accepted or candidate.task is not None or len(self.tasks) >= 32
                or self.running.get(thread, (None,))[0] != candidate.turn
                or not self.running[thread][2]):
            return
        candidate.task = asyncio.create_task(self._verify(thread, candidate))
        self.tasks.add(candidate.task)
        candidate.task.add_done_callback(self.tasks.discard)
        self.metrics['peak_auth_tasks'] = max(self.metrics['peak_auth_tasks'], len(self.tasks))

    async def _verify(self, thread, candidate):
        try:
            async with self.auth_slots:
                headers = {'Authorization': 'Bearer ' + candidate.tokens['access_token']}
                if candidate.tokens['account_id']:
                    headers['ChatGPT-Account-Id'] = candidate.tokens['account_id']
                response = await self.client.get(self.usage_url, headers=headers, timeout=5)
                response.raise_for_status()
                identity = consumption_identity(candidate.tokens, response.json())
            if (identity and self.candidates.get(thread) is candidate and self.epoch == candidate.epoch
                    and self.running.get(thread, (None,))[0] == candidate.turn and self.running[thread][2]):
                candidate.identity = identity
                candidate.verified_at = time.monotonic()
                self.metrics['verified'] += 1
            else:
                self.metrics['discarded'] += 1
        except (httpx.HTTPError, ValueError, TypeError):
            self.metrics['discarded'] += 1

    def consumption_snapshot(self, thread, turn, expected_identity):
        candidate = self.candidates.get(thread)
        run = self.running.get(thread)
        if (candidate is None or self.host is None or candidate.epoch != self.epoch
                or self.revoked_turns.get(thread) == turn
                or run is None or run[0] != turn or not run[2] or candidate.turn != turn
                or candidate.identity != expected_identity or candidate.verified_at is None
                or not 0 <= time.monotonic() - candidate.verified_at <= 120):
            return None
        try:
            process = psutil.Process(self.host[0])
            if process.create_time() != self.host[1] or Path(process.exe()).resolve() != self.expected_binary:
                return None
        except psutil.Error:
            return None
        return candidate.tokens  # Trusted in-process test controller only; no HTTP credential API.

    async def relay(self, request: Request):
        if request.path_params['nonce'] != self.nonce or not self.source_allowed(request.client):
            self.metrics['rejected_source'] += 1
            return JSONResponse({'error': 'unregistered native host'}, status_code=403)
        if self.inflight >= 8:
            return JSONResponse({'error': 'local bridge busy'}, status_code=503)
        self.inflight += 1
        self.metrics['peak_inflight'] = max(self.metrics['peak_inflight'], self.inflight)
        response = None
        streamed = False
        try:
            if request.headers.get('transfer-encoding') or sum(key.lower() == b'content-length' for key, _ in request.headers.raw) > 1:
                return JSONResponse({'error': 'unsupported body framing'}, status_code=400)
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_BODY:
                    return JSONResponse({'error': 'prototype request size limit'}, status_code=413)
                body.extend(chunk)
            candidate = None
            thread = None
            if request.method == 'POST':
                try:
                    metadata = json.loads(request.headers.get('x-codex-turn-metadata', '{}'))
                    payload = decode_payload(body, request.headers.get('content-encoding'))
                except (ValueError, TypeError, zstandard.ZstdError):
                    return JSONResponse({'error': 'invalid native request shape'}, status_code=400)
                thread = metadata.get('thread_id') if isinstance(metadata, dict) else None
                turn = metadata.get('turn_id') if isinstance(metadata, dict) else None
                if not isinstance(thread, str) or thread not in self.authorized or not isinstance(turn, str):
                    return JSONResponse({'error': 'thread is not managed'}, status_code=403)
                bearer = request.headers.get('authorization', '')
                if (metadata.get('request_kind') == 'turn' and isinstance(payload, dict)
                        and payload.get('generate') is not False and bearer.startswith('Bearer ')
                        and request.headers.get('chatgpt-account-id')):
                    tokens = consumption_tokens({'access_token': bearer[7:],
                                                 'account_id': request.headers.get('chatgpt-account-id')})
                    fingerprint = hashlib.sha256((bearer + '\0' + str(tokens['account_id'])).encode()).hexdigest()
                    previous = self.candidates.get(thread)
                    if previous is None or (previous.turn, previous.fingerprint) != (turn, fingerprint):
                        self._discard(thread)
                        self.candidates[thread] = Candidate(self.epoch, turn, fingerprint, tokens)
                    candidate = self.candidates[thread]
            headers = {key: value for key, value in request.headers.items() if key.lower() not in HOP}
            endpoint = '/responses' if request.method == 'POST' else '/models'
            target = self.model_origin + endpoint
            upstream = self.client.build_request(request.method, target, headers=headers, content=bytes(body),
                                                 params=list(request.query_params.multi_items()))
            response = await self.client.send(upstream, stream=True)
            self.metrics['requests'] += 1
            if 300 <= response.status_code < 400:
                self.metrics['upstream_errors'] += 1
                return JSONResponse({'error': 'upstream redirect is not permitted'}, status_code=502)
            if candidate is not None and self.candidates.get(thread) is candidate and response.is_success:
                candidate.accepted = True
                self._verify_when_bound(thread)
            response_headers = {key: value for key, value in response.headers.items() if key.lower() not in HOP}

            async def chunks():
                try:
                    async for chunk in response.aiter_raw():
                        self.metrics['response_bytes'] += len(chunk)
                        yield chunk
                except asyncio.CancelledError:
                    self.metrics['cancelled_streams'] += 1
                    raise
                finally:
                    await response.aclose()
                    self.inflight -= 1

            streamed = True
            return StreamingResponse(chunks(), status_code=response.status_code, headers=response_headers)
        except httpx.HTTPError:
            self.metrics['upstream_errors'] += 1
            return JSONResponse({'error': 'local bridge upstream unavailable'}, status_code=502)
        finally:
            if not streamed:
                if response is not None:
                    await response.aclose()
                self.inflight -= 1
