"""Only the native Responses WebSocket endpoint; fixed upstream and private existing control plane."""
import asyncio
import hashlib
import json
import weakref
from urllib.parse import urlencode, urlsplit, urlunsplit

from connector.runtimes.codex.usage_protocol import consumption_tokens
from fastapi import WebSocket, WebSocketDisconnect
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

from experiments.a8_local_bridge.bridge import HOP, MAX_BODY, Candidate


class FixedUpstream(connect):
    def process_redirect(self, error):
        return error  # Even same-origin redirects fall outside the fixed native endpoint.


def install_websocket(bridge):
    async def relay(socket: WebSocket):
        if socket.path_params['nonce'] != bridge.nonce or not bridge.source_allowed(socket.client):
            bridge.metrics['rejected_source'] += 1
            await socket.close(code=1008)
            return
        if bridge.inflight >= 8 or socket.headers.get('sec-websocket-protocol'):
            await socket.close(code=1013)
            return
        epoch = bridge.epoch
        bridge.inflight += 1
        bridge.metrics['peak_inflight'] = max(bridge.metrics['peak_inflight'], bridge.inflight)
        current = None
        bound = {}
        pumps = []
        close_code = 1000
        try:
            parsed = urlsplit(bridge.model_origin + '/responses')
            target = urlunsplit(parsed._replace(scheme='wss' if parsed.scheme == 'https' else 'ws',
                                               query=urlencode(list(socket.query_params.multi_items()))))
            headers = {key: value for key, value in socket.headers.items()
                       if key.lower() not in HOP and not key.lower().startswith('sec-websocket-')}
            async with FixedUpstream(target, additional_headers=headers, proxy=None, compression=None,
                               max_size=MAX_BODY, max_queue=1, write_limit=65536,
                               open_timeout=5, close_timeout=1) as upstream:
                response_headers = [(key.encode('ascii'), value.encode('latin-1'))
                                    for key, value in upstream.response.headers.raw_items()
                                    if key.lower() not in HOP and not key.lower().startswith('sec-websocket-')]
                await socket.accept(headers=response_headers)
                bridge.metrics['ws_connections'] += 1

                async def to_supplier():
                    nonlocal current
                    while True:
                        message = await socket.receive()
                        if message['type'] == 'websocket.disconnect':
                            return
                        data = message.get('text') if message.get('text') is not None else message.get('bytes')
                        if (data is None or len(data.encode() if isinstance(data, str) else data) > MAX_BODY
                                or bridge.epoch != epoch or not bridge.source_allowed(socket.client)):
                            raise ValueError('stale host or oversized frame')
                        payload = json.loads(data)
                        if not isinstance(payload, dict):
                            raise TypeError('invalid native frame')
                        metadata = payload.get('client_metadata')
                        if payload.get('type') != 'response.create' or not isinstance(metadata, dict):
                            raise ValueError('unsupported native frame')
                        thread, turn = metadata.get('thread_id'), metadata.get('turn_id')
                        if (thread not in bridge.authorized or not isinstance(turn, str)
                                or (not turn and payload.get('generate') is not False)):
                            raise ValueError('unmanaged native frame')
                        turn_metadata = json.loads(metadata.get('x-codex-turn-metadata', '{}'))
                        if (not isinstance(turn_metadata, dict)
                                or any(key in turn_metadata and turn_metadata[key] != value
                                       for key, value in [('thread_id', thread), ('turn_id', turn)])):
                            raise ValueError('invalid turn metadata')
                        bearer = socket.headers.get('authorization', '')
                        account = socket.headers.get('chatgpt-account-id')
                        current = None
                        if payload.get('generate') is not False and bearer.startswith('Bearer ') and account:
                            tokens = consumption_tokens({'access_token': bearer[7:], 'account_id': account})
                            fingerprint = hashlib.sha256((bearer + '\0' + str(tokens['account_id'])).encode()).hexdigest()
                            previous = bridge.candidates.get(thread)
                            if previous is None or (previous.turn, previous.fingerprint) != (turn, fingerprint):
                                bridge._discard(thread)
                                bridge.candidates[thread] = Candidate(epoch, turn, fingerprint, tokens)
                            current = (thread, weakref.ref(bridge.candidates[thread]))
                            bound[thread] = current[1]
                            del tokens, previous
                        await upstream.send(data)  # Original native frame; no added retries or payload rewriting.
                        bridge.metrics['ws_requests'] += 1
                        del data, payload, metadata, turn_metadata, bearer, account

                async def to_native():
                    async for data in upstream:
                        event = json.loads(data)
                        if not isinstance(event, dict):
                            raise TypeError('invalid supplier frame')
                        if current and event.get('type') in {'response.created', 'response.output_text.delta'}:
                            thread, reference = current
                            candidate = reference()
                            if candidate is not None and bridge.epoch == epoch and bridge.candidates.get(thread) is candidate:
                                candidate.accepted = True
                                bridge._verify_when_bound(thread)
                            del candidate
                        elif current and event.get('type') == 'error':
                            thread, reference = current
                            candidate = reference()
                            if candidate is not None and bridge.candidates.get(thread) is candidate:
                                bridge._discard(thread)
                            del candidate
                        if isinstance(data, str):
                            await socket.send_text(data)
                        else:
                            await socket.send_bytes(data)

                pumps = [asyncio.create_task(to_supplier()), asyncio.create_task(to_native())]
                done, _ = await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
        except (ConnectionClosed, WebSocketDisconnect, InvalidHandshake, OSError, ValueError, TypeError, KeyError):
            bridge.metrics['upstream_errors'] += 1
            close_code = 1011
        finally:
            for task in pumps:
                task.cancel()
            await asyncio.gather(*pumps, return_exceptions=True)
            for thread, reference in bound.items():
                candidate = reference()
                if candidate is not None and bridge.candidates.get(thread) is candidate:
                    bridge._discard(thread)
            bridge.inflight -= 1
            try:
                await socket.close(code=close_code)
            except (RuntimeError, OSError):
                pass

    bridge.metrics.update(ws_connections=0, ws_requests=0)
    bridge.app.add_api_websocket_route('/aa/{nonce}/responses', relay)
