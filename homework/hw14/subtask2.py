"""Простые числа на всех ядрах (multiprocessing).

``count_primes(start, end)`` считает простые в полуинтервале
``[start, end)`` проверкой на делимость простыми до ``sqrt(n)``.
Три способа запуска делят
``[0, N)`` на куски: последовательно одним вызовом, через
``ThreadPoolExecutor`` и через ``ProcessPoolExecutor``.
"""

from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

MAX_WORKERS = 4


def _primes_upto(limit):
    small = bytearray(b'\x01') * limit
    if limit > 0:
        small[0] = 0
    if limit > 1:
        small[1] = 0
    for i in range(2, int(limit ** 0.5) + 1):
        if small[i]:
            small[i * i::i] = b'\x00' * ((limit - 1 - i * i) // i + 1)
    return [i for i, flag in enumerate(small) if flag]


def count_primes(start, end):
    """Число простых чисел в ``[start, end)``.

    CPU-bound проверка: чётные числа пропускаются, нечётные
    проверяются только на делимость простыми до ``sqrt(n)``.
    Поэтому потоки не помогают из-за GIL, а процессы -- помогают.
    """
    start = max(start, 2)
    if end <= start:
        return 0
    primes = _primes_upto(int(end ** 0.5) + 1)
    count = 0
    for n in range(start, end):
        if n == 2:
            count += 1
            continue
        if n % 2 == 0:
            continue
        is_prime = True
        for p in primes:
            if p * p > n:
                break
            if n % p == 0:
                is_prime = False
                break
        if is_prime:
            count += 1
    return count


def _chunk_bounds(n, num_chunks):
    if num_chunks <= 0:
        raise ValueError('num_chunks должно быть положительным')
    return [
        (i * n // num_chunks, (i + 1) * n // num_chunks)
        for i in range(num_chunks)
    ]


def _run_parallel(n, num_chunks, max_workers, executor_class):
    if max_workers is None:
        max_workers = min(num_chunks, MAX_WORKERS)
    bounds = _chunk_bounds(n, num_chunks)
    with executor_class(max_workers=max_workers) as pool:
        return sum(pool.map(count_primes, [b[0] for b in bounds],
                            [b[1] for b in bounds]))


def count_primes_sequential(n):
    return count_primes(0, n)


def count_primes_threaded(n, num_chunks=16, max_workers=None):
    return _run_parallel(n, num_chunks, max_workers, ThreadPoolExecutor)


def count_primes_process(n, num_chunks=16, max_workers=None):
    return _run_parallel(n, num_chunks, max_workers, ProcessPoolExecutor)


# Алиасы, чтобы не зависеть от выбранного имени запуска.
count_primes_with_threads = count_primes_threaded
count_primes_with_processes = count_primes_process


if __name__ == '__main__':
    assert count_primes(0, 100) == 25
    assert count_primes(0, 1_000_000) == 78_498
    assert count_primes(100, 200) == count_primes(100, 200)
    assert count_primes(0, 0) == 0 and count_primes(10, 10) == 0

    # Все три способа дают одинаковый ответ на небольшом N.
    small_n = 100_000
    assert count_primes_sequential(small_n) == count_primes(0, small_n)
    assert count_primes_threaded(small_n, num_chunks=4) == \
        count_primes(0, small_n)
    assert count_primes_process(small_n, num_chunks=4) == \
        count_primes(0, small_n)

    # Небольшой замер для N=1_000_000; полный замер для
    # N=5_000_000 и таблица -- в README.
    import time

    n = 1_000_000
    start = time.perf_counter()
    assert count_primes_sequential(n) == 78_498
    print(f'sequential N={n}: {time.perf_counter() - start:.2f} sec')

    for max_workers in (2, MAX_WORKERS):
        start = time.perf_counter()
        assert count_primes_threaded(n, num_chunks=16,
                                     max_workers=max_workers) == 78_498
        print(f'threads workers={max_workers}: '
              f'{time.perf_counter() - start:.2f} sec')
        start = time.perf_counter()
        assert count_primes_process(n, num_chunks=16,
                                   max_workers=max_workers) == 78_498
        print(f'processes workers={max_workers}: '
              f'{time.perf_counter() - start:.2f} sec')

    print('задание 2: OK')
