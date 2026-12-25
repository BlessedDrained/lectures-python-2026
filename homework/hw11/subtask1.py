"""Склад: иерархия исключений и транзакции.

UnknownItemError полезно наследовать и от LookupError: поиск отсутствующего
товара имеет ту же семантику, что KeyError/IndexError, поэтому уже
существующий код, перехватывающий LookupError, корректно перехватит его
без изменений. InsufficientStockError наследовать от LookupError не
полезно: это не ошибка поиска, а нарушение бизнес-правила (не хватило
остатка), и обработчики поиска могут ошибочно принять её за отсутствующий
товар. Для неё достаточно InventoryError.
"""


class InventoryError(Exception):
    """Базовое исключение для модуля склада."""


class UnknownItemError(InventoryError, LookupError):
    def __init__(self, sku):
        self.sku = sku
        super().__init__(f"товар {sku} не найден на складе")


class InsufficientStockError(InventoryError):
    def __init__(self, sku, requested, available):
        self.sku = sku
        self.requested = requested
        self.available = available
        super().__init__(
            f"на складе товара {sku} недостаточно: "
            f"нужно {requested}, доступно {available}"
        )

    @property
    def shortage(self):
        return self.requested - self.available


class InvalidQuantityError(InventoryError, ValueError):
    def __init__(self, qty=None):
        self.qty = qty
        super().__init__(
            f"количество должно быть целым положительным числом, "
            f"получено {qty!r}"
        )


def _validate_quantity(qty):
    # bool формально является int, но количеством считаться не должно.
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise InvalidQuantityError(qty)


class _Transaction:
    """Контекстный менеджер одной транзакции.

    На входе сохраняется копия остатков. На выходе при любом исключении
    (включая BaseException, например KeyboardInterrupt) копия
    восстанавливается, а исключение пробрасывается дальше.
    """

    def __init__(self, inventory):
        self._inventory = inventory
        self._snapshot = None

    def __enter__(self):
        self._snapshot = dict(self._inventory._stock)
        return self._inventory

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None and self._snapshot is not None:
            self._inventory._stock = dict(self._snapshot)
        return False


class Inventory:
    def __init__(self):
        self._stock = {}

    def add(self, sku, qty):
        _validate_quantity(qty)
        self._stock[sku] = self._stock.get(sku, 0) + qty

    def remove(self, sku, qty):
        _validate_quantity(qty)
        available = self.quantity(sku)
        if qty > available:
            raise InsufficientStockError(sku, qty, available)
        self._stock[sku] = available - qty

    def quantity(self, sku):
        try:
            return self._stock[sku]
        except KeyError:
            # from None: исходный KeyError -- деталь реализации,
            # он только путает диагностику.
            raise UnknownItemError(sku) from None

    def transaction(self):
        return _Transaction(self)


if __name__ == '__main__':
    inv = Inventory()
    inv.add('apple', 10)
    inv.add('pear', 3)
    inv.add('apple', 5)
    assert inv.quantity('apple') == 15

    for bad in (0, -1, 2.5, '3', True, False, 2.0, None):
        try:
            inv.add('apple', bad)
            assert False, f'ожидали InvalidQuantityError для {bad!r}'
        except InvalidQuantityError as e:
            assert isinstance(e, ValueError) and isinstance(e, InventoryError)

    try:
        inv.remove('kiwi', 1)
        assert False
    except UnknownItemError as e:
        assert e.sku == 'kiwi' and isinstance(e, LookupError)
        assert 'kiwi' in str(e)
        assert e.__suppress_context__ or e.__context__ is None

    try:
        inv.quantity('kiwi')
        assert False
    except UnknownItemError as e:
        assert e.sku == 'kiwi' and e.__suppress_context__

    try:
        inv.remove('pear', 5)
        assert False
    except InsufficientStockError as e:
        assert (e.sku, e.requested, e.available, e.shortage) == ('pear', 5, 3, 2)
        assert isinstance(e, InventoryError)
    assert inv.quantity('pear') == 3

    with inv.transaction():
        inv.remove('apple', 5)
        inv.add('kiwi', 7)
    assert inv.quantity('apple') == 10 and inv.quantity('kiwi') == 7

    try:
        with inv.transaction():
            inv.remove('apple', 4)
            inv.add('plum', 2)
            inv.remove('pear', 100)
        assert False
    except InsufficientStockError:
        pass
    assert inv.quantity('apple') == 10 and inv.quantity('pear') == 3
    try:
        inv.quantity('plum')  # plum добавили внутри отмененной транзакции
        assert False
    except UnknownItemError:
        pass

    try:
        with inv.transaction():
            inv.remove('apple', 1)
            raise KeyboardInterrupt
    except KeyboardInterrupt:
        pass
    assert inv.quantity('apple') == 10

    # 1*: вложенные транзакции.
    with inv.transaction():
        inv.remove('apple', 1)
        try:
            with inv.transaction():
                inv.remove('apple', 2)
                inv.remove('pear', 100)
        except InsufficientStockError:
            pass
        assert inv.quantity('apple') == 9  # откатилось только -2
    assert inv.quantity('apple') == 9

    try:
        with inv.transaction():
            inv.remove('apple', 1)
            with inv.transaction():
                inv.remove('apple', 1)
            raise RuntimeError
    except RuntimeError:
        pass
    assert inv.quantity('apple') == 9  # откатилось все

    # remove до нуля: товар остаётся, остаток -- 0.
    inv.remove('kiwi', 7)
    assert inv.quantity('kiwi') == 0
    inv.add('kiwi', 2)
    assert inv.quantity('kiwi') == 2

    # Плохая валидация remove тоже не меняет остаток.
    try:
        inv.remove('apple', -1)
        assert False
    except InvalidQuantityError:
        pass
    assert inv.quantity('apple') == 9
