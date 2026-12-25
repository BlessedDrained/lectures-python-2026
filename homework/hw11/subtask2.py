"""Загрузчик конфига с понятными ошибками.

1. Для ConfigNotFoundError нужен ``from e``, а не ``from None``: исходная
   ошибка ОС (errno, путь) -- не деталь реализации, а полезная
   диагностика, и цепочка ``__cause__`` показывает, что именно не
   удалось открыть.

2. Если наследовать ConfigNotFoundError от FileNotFoundError/OSError и
   передать в ``super().__init__`` тройку ``(errno, strerror, filename)``,
   ``str(e)`` превращается в ``"[Errno 2] No such file or directory:
   'nope.cfg'"`` -- формат OSError, а не понятное сообщение модуля.
   Поэтому здесь передаётся один человекочитаемый аргумент:
   ``super().__init__(f"конфиг не найден: {path}")``. Тогда ``str(e)``
   равен ровно этому тексту, а ``errno``/``filename`` остаются ``None``.
"""


class ConfigError(Exception):
    """Базовое исключение для модуля загрузки конфига."""


class ConfigNotFoundError(ConfigError, FileNotFoundError):
    def __init__(self, path):
        self.path = path
        super().__init__(f"конфиг не найден: {path}")


class ConfigSyntaxError(ConfigError):
    def __init__(self, lineno, line):
        self.lineno = lineno
        self.line = line
        super().__init__(f"некорректная строка {lineno}: {line!r}")


class MissingKeyError(ConfigError):
    def __init__(self, key):
        self.key = key
        super().__init__(f"в конфиге отсутствует обязательный ключ {key!r}")


class InvalidValueError(ConfigError, ValueError):
    def __init__(self, key, value, expected):
        self.key = key
        self.value = value
        self.expected = expected
        super().__init__(
            f"некорректное значение для ключа {key!r}: "
            f"{value!r} (ожидался {expected.__name__})"
        )


_BOOL_TRUE = {'true', 'yes', '1'}
_BOOL_FALSE = {'false', 'no', '0'}


def _convert(key, value, expected):
    """Привести строку к типу ``expected``.

    При неудаче бросает InvalidValueError с исходным исключением
    в ``__cause__``.
    """
    if expected is bool:
        lowered = value.lower()
        if lowered in _BOOL_TRUE:
            return True
        if lowered in _BOOL_FALSE:
            return False
        # bool('false') == True -- поэтому не используем bool(value).
        cause = ValueError(f"некорректное bool значение: {value!r}")
        raise InvalidValueError(key, value, expected) from cause
    try:
        return expected(value)
    except Exception as e:
        raise InvalidValueError(key, value, expected) from e


def load_config(path, schema, strict=True):
    try:
        with open(path, encoding='utf-8') as f:
            raw_lines = f.readlines()
    except FileNotFoundError as e:
        raise ConfigNotFoundError(path) from e

    # Сначала синтаксис всего файла: в строгом режиме синтаксическая
    # ошибка приоритетнее ошибок значений и отсутствующих ключей.
    raw = {}
    syntax_errors = []
    for lineno, raw_line in enumerate(raw_lines, start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith('#'):
            continue
        if '=' not in stripped:
            syntax_errors.append(ConfigSyntaxError(lineno, stripped))
            continue
        key, _, value = stripped.partition('=')
        key = key.strip()
        value = value.strip()
        if not key:
            syntax_errors.append(ConfigSyntaxError(lineno, stripped))
            continue
        raw[key] = value

    if strict and syntax_errors:
        raise syntax_errors[0]

    result = {}
    errors = list(syntax_errors) if not strict else []
    # Ключи схемы -- в порядке их объявления.
    for key, expected in schema.items():
        if key not in raw:
            err = MissingKeyError(key)
            if strict:
                raise err
            errors.append(err)
            continue
        try:
            result[key] = _convert(key, raw[key], expected)
        except InvalidValueError as e:
            if strict:
                raise
            errors.append(e)

    if errors:
        raise ExceptionGroup(
            'несколько ошибок при загрузке конфига', errors
        )
    return result


if __name__ == '__main__':
    import os
    import tempfile

    SCHEMA = {'host': str, 'port': int, 'debug': bool, 'timeout': float}

    with tempfile.TemporaryDirectory() as tmp:
        good_path = os.path.join(tmp, 'good.cfg')
        with open(good_path, 'w', encoding='utf-8') as f:
            f.write('# сервер\nhost = localhost\nport = 8080\n\n'
                    'debug = yes\ntimeout = 2.5\nextra = ignored\n')
        assert load_config(good_path, SCHEMA) == {
            'host': 'localhost', 'port': 8080, 'debug': True, 'timeout': 2.5}

        # bool: регистр, false/no/0 не должны стать True.
        bool_path = os.path.join(tmp, 'bool.cfg')
        with open(bool_path, 'w', encoding='utf-8') as f:
            f.write('host = h\nport = 1\ndebug = FALSE\ntimeout = 1\n')
        assert load_config(bool_path, SCHEMA)['debug'] is False
        with open(bool_path, 'w', encoding='utf-8') as f:
            f.write('host = h\nport = 1\ndebug = 0\ntimeout = 1\n')
        assert load_config(bool_path, SCHEMA)['debug'] is False
        with open(bool_path, 'w', encoding='utf-8') as f:
            f.write('host = h\nport = 1\ndebug = Yes\ntimeout = 1\n')
        assert load_config(bool_path, SCHEMA)['debug'] is True

        missing_path = os.path.join(tmp, 'nope.cfg')
        try:
            load_config(missing_path, SCHEMA)
            assert False
        except ConfigNotFoundError as e:
            assert isinstance(e, FileNotFoundError) and isinstance(e, ConfigError)
            assert isinstance(e.__cause__, FileNotFoundError)
            assert 'nope.cfg' in str(e)
            # Понятное сообщение, а не "[Errno 2] ...".
            assert str(e) == f'конфиг не найден: {missing_path}'
            assert e.errno is None

        bad_path = os.path.join(tmp, 'bad.cfg')
        with open(bad_path, 'w', encoding='utf-8') as f:
            f.write('host = localhost\nport = eighty\n'
                    'это не строка конфига\ndebug = maybe\n')
        try:
            load_config(bad_path, SCHEMA)
            assert False
        except ConfigSyntaxError as e:
            assert (e.lineno, e.line) == (3, 'это не строка конфига')

        # Пустой ключ -- тоже синтаксическая ошибка.
        empty_key_path = os.path.join(tmp, 'empty_key.cfg')
        with open(empty_key_path, 'w', encoding='utf-8') as f:
            f.write('host = localhost\n= 42\n')
        try:
            load_config(empty_key_path, SCHEMA)
            assert False
        except ConfigSyntaxError as e:
            assert (e.lineno, e.line) == (2, '= 42')

        bad2_path = os.path.join(tmp, 'bad2.cfg')
        with open(bad2_path, 'w', encoding='utf-8') as f:
            f.write('host = localhost\nport = eighty\ndebug = no\n')
        try:
            load_config(bad2_path, SCHEMA)
            assert False
        except InvalidValueError as e:
            assert (e.key, e.value, e.expected) == ('port', 'eighty', int)
            assert isinstance(e.__cause__, ValueError) and isinstance(e, ValueError)

        # Некорректный bool: __cause__ -- ValueError.
        bad_bool_path = os.path.join(tmp, 'bad_bool.cfg')
        with open(bad_bool_path, 'w', encoding='utf-8') as f:
            f.write('host = h\nport = 1\ndebug = maybe\ntimeout = 1\n')
        try:
            load_config(bad_bool_path, SCHEMA)
            assert False
        except InvalidValueError as e:
            assert (e.key, e.value, e.expected) == ('debug', 'maybe', bool)
            assert isinstance(e.__cause__, ValueError)

        bad3_path = os.path.join(tmp, 'bad3.cfg')
        with open(bad3_path, 'w', encoding='utf-8') as f:
            f.write('host = localhost\nport = 80\ndebug = no\n')
        try:
            load_config(bad3_path, SCHEMA)
            assert False
        except MissingKeyError as e:
            assert e.key == 'timeout'

        # 2*: strict=False собирает все ошибки в один ExceptionGroup.
        caught = []
        try:
            load_config(bad_path, SCHEMA, strict=False)
        except* ConfigSyntaxError as eg:
            caught.append(('syntax', [e.lineno for e in eg.exceptions]))
        except* InvalidValueError as eg:
            caught.append(('value', sorted(e.key for e in eg.exceptions)))
        except* MissingKeyError as eg:
            caught.append(('missing', [e.key for e in eg.exceptions]))
        assert sorted(caught) == [
            ('missing', ['timeout']),
            ('syntax', [3]),
            ('value', ['debug', 'port']),
        ]

        # strict=False при валидном файле возвращает словарь.
        assert load_config(good_path, SCHEMA, strict=False)['port'] == 8080
