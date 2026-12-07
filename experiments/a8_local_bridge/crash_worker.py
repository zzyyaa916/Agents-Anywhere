"""Disposable bridge process; private inherited stdio control, never a network control API."""
import asyncio
import json
import sys

from experiments.a8_local_bridge.bridge import LocalBridge
from experiments.a8_local_bridge.native import BINARY
from experiments.a8_local_bridge.support import serve


async def main():
    origin = sys.argv[1]
    bridge = LocalBridge(BINARY, test_targets=(origin, origin + '/usage'))
    async with serve(bridge.app, port=int(sys.argv[2]) if len(sys.argv) > 2 else 0) as (_, port):
        bridge.port = port
        print(json.dumps({'port': port, 'nonce': bridge.nonce, 'epoch': bridge.epoch}), flush=True)
        reader = asyncio.StreamReader(limit=65536)
        await asyncio.get_running_loop().connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin)
        while line := await reader.readline():
            row = json.loads(line)
            method, args = row['method'], row['args']
            if method == 'started':
                bridge.started(*args[:3], attempt=args[3])
            elif method == 'reset_host':
                await bridge.reset_host()
            elif method == 'barrier':
                print(json.dumps({'port': port, 'epoch': bridge.epoch, 'nonce': bridge.nonce}), flush=True)
            elif method in {'register_host', 'authorize_thread', 'waiting', 'finished', 'revoke_thread', 'invalidate_identity'}:
                getattr(bridge, method)(*args)
            else:
                raise ValueError('unknown private control operation')


if __name__ == '__main__':
    asyncio.run(main())
