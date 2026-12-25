"""Временная подмена атрибутов.

Внутри обязательно try/finally (аналогично __exit__): тело блока
``with`` может упасть с любым исключением, и без finally/``__exit__``
подменённые значения остались бы в объекте. ``__exit__`` вызывается
даже при исключении, поэтому восстановление гарантируется в любом
случае; при неудачной установке в ``__enter__`` уже установленные
атрибуты откатываются до проброса исключения.
"""


def _instance_state(obj, name):
    """(есть ли атрибут в самом объекте, старое значение).

    ``__dict__`` отличает атрибут экземпляра от атрибута класса.
    Для объектов без ``__dict__`` (``__slots__``) проверяем слоты.
    """
    try:
        d = vars(obj)
    except Exception:
        d = None
    if isinstance(d, dict):
        if name in d:
            return True, d[name]
        return False, None
    slot_names = set()
    for klass in type(obj).__mro__:
        slots = klass.__dict__.get('__slots__', ())
        if isinstance(slots, str):
            slots = (slots,)
        try:
            slot_names.update(slots)
        except TypeError:
            pass
    if name in slot_names:
        try:
            return True, getattr(obj, name)
        except AttributeError:
            return False, None
    return False, None


def _restore(obj, name, had_instance_attr, old_value):
    if had_instance_attr:
        setattr(obj, name, old_value)
    else:
        # Атрибута в объекте не было: удаляем созданный атрибут,
        # а не делаем setattr(obj, name, старое). Иначе атрибут класса
        # навсегда затенится собственным атрибутом экземпляра.
        try:
            delattr(obj, name)
        except AttributeError:
            pass


class _TemporaryAttrs:
    def __init__(self, obj, changes):
        self._obj = obj
        self._changes = changes
        self._saved = []

    def __enter__(self):
        saved = []
        applied = []
        for name, new_value in self._changes.items():
            had, old_value = _instance_state(self._obj, name)
            saved.append((name, had, old_value))
            try:
                setattr(self._obj, name, new_value)
            except Exception:
                for applied_name, applied_had, applied_old in reversed(applied):
                    _restore(self._obj, applied_name, applied_had, applied_old)
                raise
            applied.append((name, had, old_value))
        self._saved = saved
        return self._obj

    def __exit__(self, exc_type, exc, tb):
        for name, had, old_value in reversed(self._saved):
            _restore(self._obj, name, had, old_value)
        return False


def temporary_attrs(obj, **changes):
    return _TemporaryAttrs(obj, changes)


if __name__ == '__main__':
    class Settings:
        debug = False  # атрибут класса

        def __init__(self):
            self.timeout = 10  # атрибут экземпляра

    s = Settings()
    with temporary_attrs(s, timeout=1, debug=True, region='eu') as obj:
        assert obj is s and (s.timeout, s.debug, s.region) == (1, True, 'eu')
    assert s.timeout == 10 and s.debug is False and not hasattr(s, 'region')
    assert 'debug' not in vars(s)  # атрибут снова берется из класса

    try:
        with temporary_attrs(s, timeout=0):
            raise RuntimeError('упали')
    except RuntimeError:
        pass
    assert s.timeout == 10

    class Slotted:
        __slots__ = ('a',)
        def __init__(self):
            self.a = 1

    sl = Slotted()
    try:
        with temporary_attrs(sl, a=2, b=3):  # b нельзя создать
            assert False, 'тело не должно выполниться'
    except AttributeError:
        pass
    assert sl.a == 1

    import math
    with temporary_attrs(math, pi=3):
        assert math.pi == 3
    assert math.pi != 3

    # Подмена слотового атрибута восстанавливается, а не удаляется.
    with temporary_attrs(sl, a=99):
        assert sl.a == 99
    assert sl.a == 1

    # Неудача на втором атрибуте откатывает первый.
    class Frozen:
        def __setattr__(self, name, value):
            if name == 'bad':
                raise AttributeError('нельзя')
            super().__setattr__(name, value)

    frozen = Frozen()
    frozen.good = 'orig'
    try:
        with temporary_attrs(frozen, good='tmp', bad='x'):
            assert False
    except AttributeError:
        pass
    assert frozen.good == 'orig' and not hasattr(frozen, 'bad')
