"""Блокировка редактирования документа.

Для вложенных ``locked()`` булева переменная недостаточна: выход из
внутреннего блока не должен разблокировать документ, пока активен
внешний. Поэтому хранится счетчик глубины ``_lock_depth`` внутри
объекта, а ``replace`` запрещен, пока счетчик больше нуля.
"""


class _LockedContext:
    def __init__(self, doc):
        self._doc = doc

    def __enter__(self):
        self._doc._lock_depth += 1
        return self._doc

    def __exit__(self, exc_type, exc, tb):
        # __exit__ вызывается и при исключении, поэтому разблокировка
        # (уменьшение глубины) происходит всегда; исключение не
        # подавляется.
        self._doc._lock_depth -= 1
        return False


class EditableText:
    def __init__(self, text):
        self.text = text
        self._lock_depth = 0

    def replace(self, old, new):
        if self._lock_depth > 0:
            raise RuntimeError('документ заблокирован')
        self.text = self.text.replace(old, new)

    def locked(self):
        return _LockedContext(self)


if __name__ == '__main__':
    doc = EditableText('кот и котенок')
    doc.replace('котенок', 'песик')
    doc.replace('кот', 'пёс')
    assert doc.text == 'пёс и песик'

    try:
        with doc.locked() as current:
            assert current is doc
            doc.replace('пёс', 'кот')
        assert False, 'ожидали RuntimeError'
    except RuntimeError as e:
        assert str(e) == 'документ заблокирован'

    assert doc.text == 'пёс и песик'
    doc.replace('пёс', 'кот')
    assert doc.text == 'кот и песик'

    try:
        with doc.locked():
            raise ValueError('ошибка в другом коде')
    except ValueError:
        pass
    doc.replace('песик', 'щенок')
    assert doc.text == 'кот и щенок'

    # 3*: вложенные блокировки. После выхода из внутреннего блока
    # документ всё ещё заблокирован, пока активен внешний.
    with doc.locked() as current:
        assert current is doc
        with doc.locked():
            try:
                doc.replace('кот', 'пёс')
                assert False, 'ожидали RuntimeError'
            except RuntimeError as e:
                assert str(e) == 'документ заблокирован'
        try:
            doc.replace('кот', 'пёс')
            assert False, 'внутренний блок вышел, но внешний активен'
        except RuntimeError as e:
            assert str(e) == 'документ заблокирован'
    assert doc.text == 'кот и щенок'
    doc.replace('кот', 'пёс')
    assert doc.text == 'пёс и щенок'

    # Исключение во внутреннем блоке: глубина уменьшается только на
    # один, внешний блок всё ещё блокирует.
    with doc.locked():
        try:
            with doc.locked():
                raise ValueError('внутренняя ошибка')
        except ValueError:
            pass
        try:
            doc.replace('пёс', 'кот')
            assert False, 'внешний блок ещё активен'
        except RuntimeError:
            pass
    doc.replace('пёс', 'кот')
    assert doc.text == 'кот и щенок'

    print('задание 2: OK')
