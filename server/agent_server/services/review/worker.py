import asyncio

from loguru import logger


async def run_review_loops(state):
    # Worker wiring belongs to app/deps, not services; factory supplied by app.
    while True:
        try:
            for identifier, user_id in await state.store.review_loop_ids():
                await state.review_factory().step(identifier, user_id=user_id)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - isolate worker failure and retry durable state
            logger.exception("review loop worker failed")
        await asyncio.sleep(2)
