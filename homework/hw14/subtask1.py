"""Параллельный загрузчик (threading).

``fetch`` -- заготовка вместо реальной сети. ``download_all`` вызывает
его через ``ThreadPoolExecutor``; ошибка одной загрузки не роняет всю
функцию, а в результате для этого адреса лежит ``"error: <текст>"``.
"""

import random
import time
from concurrent.futures import ThreadPoolExecutor


def fetch(url):
    time.sleep(random.uniform(0.1, 0.5))
    if random.random() < 0.1:
        raise ConnectionError(f"не удалось загрузить {url}")
    return len(url) * 100  # «размер страницы»


def download_all(urls, max_workers=5):
    """Скачать все ``urls`` параллельно, вернуть ``{url: результат}``."""

    def _safe_fetch(url):
        try:
            return fetch(url)
        except Exception as e:
            return f"error: {e}"

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        results = list(pool.map(_safe_fetch, urls))
    return dict(zip(urls, results))


if __name__ == '__main__':
    original_fetch = fetch

    # Успешная загрузка: подменяем fetch, чтобы тесты не зависели
    # от случайности.
    def fake_success(url):
        return len(url) * 100

    fetch = fake_success
    urls = [
        'https://example.com/a',
        'https://example.com/b',
        'https://example.com/c',
    ]
    result = download_all(urls, max_workers=2)
    assert result == {url: len(url) * 100 for url in urls}

    def fake_with_error(url):
        if url.endswith('/bad'):
            raise ConnectionError('boom')
        return len(url) * 100

    fetch = fake_with_error
    urls = ['https://example.com/ok', 'https://example.com/bad']
    result = download_all(urls, max_workers=2)
    assert result['https://example.com/ok'] == len(
        'https://example.com/ok'
    ) * 100
    assert result['https://example.com/bad'] == 'error: boom'
    assert set(result) == set(urls)

    fetch = original_fetch

    # Замер для 50 адресов: результаты -- в README.
    urls = [f'https://example.com/page/{i}' for i in range(50)]
    for max_workers in (1, 5, 20, 50):
        start = time.perf_counter()
        result = download_all(urls, max_workers=max_workers)
        elapsed = time.perf_counter() - start
        assert set(result) == set(urls)
        print(f'max_workers={max_workers}: {elapsed:.2f} sec')
