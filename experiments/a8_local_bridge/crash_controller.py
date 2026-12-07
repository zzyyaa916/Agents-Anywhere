"""Disposable Connector-role controller: SIGKILL tests inherited-pipe death, not production Connector."""
import asyncio
import json
import sys
from pathlib import Path

from experiments.a8_local_bridge.crash import ProcessBridge
from experiments.a8_local_bridge.native import Native


async def main():
    directory, origin = Path(sys.argv[1]), sys.argv[2]
    async with await ProcessBridge.launch(origin) as bridge, Native(directory, origin, bridge) as native:
        thread = await native.thread()
        await bridge.barrier()
        await native.start(thread)
        print(json.dumps({'native_pid': native.process.pid, 'bridge_pid': bridge.process.pid}), flush=True)
        await asyncio.Event().wait()


if __name__ == '__main__':
    asyncio.run(main())
