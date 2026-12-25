"""Сборщик ошибок для пакетной обработки.

Сравнение с подходом из ДЗ к лекциям 6-7 (список ``errors``):
список хранит только ``(line_num, stripped)`` -- тип и текст
исключения теряются, ``bool``/агрегация отсутствуют, а вызывающий код
должен сам перебирать список. ErrorCollector хранит сами исключения
с заметкой ``add_note`` и парой ``(item, исключение)``, умеет
``bool()`` и ``raise_if_any()`` через ``ExceptionGroup``/``except*``,
а подавление перехватываемых типов централизовано в ``catch``.
"""


class _Catch:
    def __init__(self, collector, item):
        self._collector = collector
        self._item = item

    def __enter__(self):
        return self._collector

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None and issubclass(exc_type, self._collector._exc_types):
            exc.add_note(f'при обработке {self._item!r}')
            self._collector.errors.append((self._item, exc))
            return True
        return False


class ErrorCollector:
    def __init__(self, *exc_types):
        self._exc_types = exc_types if exc_types else (Exception,)
        self.errors = []

    def __bool__(self):
        return bool(self.errors)

    def catch(self, item):
        return _Catch(self, item)

    def raise_if_any(self, message='ошибки при пакетной обработке'):
        if not self.errors:
            return
        raise ExceptionGroup(message, [exc for _, exc in self.errors])


def read_sales(path, collector=None, errors=None):
    """Генератор заказов из CSV; битые строки идут в коллектор.

    ``collector`` -- ErrorCollector (по умолчанию создаётся новый
    ``ErrorCollector(ValueError, IndexError)``). Для совместимости
    со старым API, если передан список ``errors``/``collector``,
    битые строки добавляются в него как ``(line_num, stripped)``.
    """
    legacy_errors = None
    if isinstance(collector, list):
        legacy_errors = collector
        collector = None
    elif isinstance(errors, list):
        legacy_errors = errors
    collector_obj = collector
    if collector_obj is None and legacy_errors is None:
        collector_obj = ErrorCollector(ValueError, IndexError)

    header_skipped = False
    with open(path, encoding='utf-8') as f:
        for line_num, raw_line in enumerate(f, start=1):
            stripped = raw_line.strip()
            if not stripped or stripped.startswith('#'):
                continue
            if not header_skipped:
                header_skipped = True
                continue
            row = None
            if legacy_errors is not None:
                try:
                    parts = stripped.split(',')
                    row = {
                        'date': parts[0],
                        'category': parts[1],
                        'product': parts[2],
                        'qty': int(parts[3]),
                        'price': float(parts[4]),
                    }
                except (ValueError, IndexError):
                    legacy_errors.append((line_num, stripped))
                    continue
            else:
                with collector_obj.catch((line_num, stripped)):
                    parts = stripped.split(',')
                    row = {
                        'date': parts[0],
                        'category': parts[1],
                        'product': parts[2],
                        'qty': int(parts[3]),
                        'price': float(parts[4]),
                    }
            if row is not None:
                yield row


if __name__ == '__main__':
    def process(x):
        if x < 0:
            raise ValueError(f'отрицательное число {x}')
        if x == 0:
            raise ZeroDivisionError('деление на ноль')
        return 10 / x

    collector = ErrorCollector(ValueError, ZeroDivisionError)
    assert not bool(collector)
    results = []
    for x in [5, -1, 2, 0, -7]:
        with collector.catch(x):
            results.append(process(x))

    assert results == [2.0, 5.0] and bool(collector)
    assert [item for item, _ in collector.errors] == [-1, 0, -7]
    assert collector.errors[0][1].__notes__ == ['при обработке -1']
    assert [type(e).__name__ for _, e in collector.errors] == [
        'ValueError', 'ZeroDivisionError', 'ValueError']

    try:
        with ErrorCollector(ValueError).catch('x'):
            raise TypeError('не наш тип')
        assert False
    except TypeError:
        pass

    # По умолчанию перехватываются Exception, но не BaseException.
    try:
        with ErrorCollector().catch('x'):
            raise KeyboardInterrupt
        assert False
    except KeyboardInterrupt:
        pass

    got = {}
    try:
        collector.raise_if_any()
    except* ValueError as eg:
        got['value'] = len(eg.exceptions)
    except* ZeroDivisionError as eg:
        got['zero'] = len(eg.exceptions)
    assert got == {'value': 2, 'zero': 1}

    ErrorCollector().raise_if_any()  # ошибок нет, ничего не происходит

    # Сообщение raise_if_any сохраняется в ExceptionGroup.
    try:
        collector.raise_if_any('custom message')
    except ExceptionGroup as eg:
        assert eg.message == 'custom message'
        assert len(eg.exceptions) == 3

    # read_sales через ErrorCollector.
    import os
    import tempfile

    SAMPLE = '''# выгрузка продаж
date,category,product,qty,price

2026-10-01,books,Dune,2,500
2026-10-01,food,tea,3,120.5
2026-10-02,books,Solaris,1,450
# комментарий посреди файла
2026-10-02,food,coffee,много,300
2026-10-02,toys,ball,4,250
2026-10-03,food,tea,10,120.5
2026-10-03,books,Dune
'''
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'sales_sample.csv')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(SAMPLE)

        sales_collector = ErrorCollector(ValueError, IndexError)
        rows = list(read_sales(path, sales_collector))
        assert len(rows) == 5
        assert rows[1] == {'date': '2026-10-01', 'category': 'food',
                           'product': 'tea', 'qty': 3, 'price': 120.5}
        assert [item for item, _ in sales_collector.errors] == [
            (8, '2026-10-02,food,coffee,много,300'),
            (11, '2026-10-03,books,Dune'),
        ]
        assert bool(sales_collector)
        assert sales_collector.errors[0][1].__notes__ == [
            "при обработке (8, '2026-10-02,food,coffee,много,300')"
        ]

        # Старый API со списком errors по-прежнему работает.
        legacy_errors = []
        assert len(list(read_sales(path, errors=legacy_errors))) == 5
        assert legacy_errors == [
            (8, '2026-10-02,food,coffee,много,300'),
            (11, '2026-10-03,books,Dune'),
        ]

        # Без коллектора битые строки просто пропускаются.
        assert len(list(read_sales(path))) == 5
