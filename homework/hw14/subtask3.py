"""Надежный async-клиент (asyncio).

``fetch_with_retry`` ограничивает одновременные запросы
``asyncio.Semaphore``, ставит таймаут ``asyncio.wait_for`` на один
попытку и при ошибке/таймауте делает до 3 повторов с паузой
0.1, 0.2, 0.4 секунды. При исчерпании повторов возвращает ``None``,
чтобы ``main()`` мог посчитать окончательно упавшие запросы.
"""

import asyncio
import random
import time


async def fake_api(request_id):
    delay = random.uniform(0.1, 2.0)
    await asyncio.sleep(delay)
    if random.random() < 0.1:
        raise ConnectionError(f"запрос {request_id}: сервер вернул 500")
    return {"id": request_id, "delay": round(delay, 2)}


_shared_semaphore = None


def _get_shared_semaphore():
    global _shared_semaphore
    if _shared_semaphore is None:
        _shared_semaphore = asyncio.Semaphore(5)
    return _shared_semaphore


async def fetch_with_retry(request_id, semaphore=None, max_retries=3,
                           timeout=1.0, retries_tracker=None):
    """Один запрос с повторами. При успехе возвращает ответ ``fake_api``,
    при исчерпании повторов -- ``None``."""
    if semaphore is None:
        semaphore = _get_shared_semaphore()
    delays = [0.1, 0.2, 0.4]
    for attempt in range(max_retries + 1):
        try:
            async with semaphore:
                return await asyncio.wait_for(
                    fake_api(request_id), timeout=timeout
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            if attempt >= max_retries:
                return None
            if retries_tracker is not None:
                retries_tracker['retries'] += 1
            await asyncio.sleep(delays[attempt])
    return None


async def main(request_ids=None, semaphore=None, max_retries=3,
               timeout=1.0):
    """Отправить запросы (по умолчанию 50) и вывести статистику."""
    if request_ids is None:
        request_ids = list(range(50))
    if semaphore is None:
        semaphore = asyncio.Semaphore(5)
    retries_tracker = {'retries': 0}
    start = time.perf_counter()
    results = await asyncio.gather(*(
        fetch_with_retry(
            request_id,
            semaphore=semaphore,
            max_retries=max_retries,
            timeout=timeout,
            retries_tracker=retries_tracker,
        )
        for request_id in request_ids
    ))
    elapsed = time.perf_counter() - start
    successful = sum(1 for result in results if result is not None)
    failed = len(results) - successful
    stats = {
        'successful': successful,
        'failed': failed,
        'retries': retries_tracker['retries'],
        'elapsed': elapsed,
        'total_time': elapsed,
    }
    print(
        f"успешных: {successful}, упало окончательно: {failed}, "
        f"всего повторов: {stats['retries']}, "
        f"общее время: {elapsed:.2f} сек"
    )
    return stats


if __name__ == '__main__':
    original_fake_api = fake_api

    # Повторы работают: падает два раза, отвечает на третий.
    calls = {'count': 0}

    async def fake_retrying(request_id):
        calls['count'] += 1
        if calls['count'] <= 2:
            raise ConnectionError(f"запрос {request_id}: сервер вернул 500")
        return {"id": request_id, "delay": 0.01}

    fake_api = fake_retrying
    result = asyncio.run(fetch_with_retry(42))
    assert result == {"id": 42, "delay": 0.01}
    assert calls['count'] == 3

    # Ограничение соблюдается: максимум одновременных вызовов <= 5.
    state = {'current': 0, 'max': 0}

    async def fake_tracking(request_id):
        state['current'] += 1
        state['max'] = max(state['max'], state['current'])
        await asyncio.sleep(0.05)
        state['current'] -= 1
        return {"id": request_id, "delay": 0.05}

    fake_api = fake_tracking
    stats = asyncio.run(main(list(range(20))))
    assert state['max'] <= 5
    assert stats['successful'] == 20 and stats['failed'] == 0

    # Постоянная ошибка: после повторов возвращается None, а не
    # роняет main().
    async def fake_always_failing(request_id):
        raise ConnectionError(f"запрос {request_id}: сервер вернул 500")

    fake_api = fake_always_failing
    assert asyncio.run(fetch_with_retry(1)) is None
    stats = asyncio.run(main([1, 2]))
    assert stats['successful'] == 0 and stats['failed'] == 2
    assert stats['retries'] == 6  # 3 повтора на каждый запрос

    fake_api = original_fake_api
    print('задание 3: OK')
