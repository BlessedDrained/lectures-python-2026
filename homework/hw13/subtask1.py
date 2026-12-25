"""Функция очистки заказов.

Работаем только с копией исходной таблицы, поэтому ``raw`` не
изменяется. Пропуски в дате, городе, количестве и цене превращаются
в ``NaT``/``NaN``/``pd.NA`` через ``errors='coerce'``, а затем такие
строки удаляются вместе с неположительными количеством и ценой.
"""

import pandas as pd


def clean_orders(raw):
    orders = raw.copy(deep=True)

    orders['created_at'] = pd.to_datetime(
        orders['created_at'], errors='coerce'
    )
    orders['city'] = orders['city'].str.strip().str.title()

    quantity_numeric = pd.to_numeric(orders['quantity'], errors='coerce')
    try:
        orders['quantity'] = quantity_numeric.astype('Int64')
    except (TypeError, ValueError):
        # Дробное количество не помещается в Int64: оставляем число.
        orders['quantity'] = quantity_numeric

    orders['price'] = (
        orders['price']
        .astype(str)
        .str.replace(r'[^\d,.-]', '', regex=True)
        .str.replace(',', '.', regex=False)
        .pipe(pd.to_numeric, errors='coerce')
    )
    orders['status'] = orders['status'].str.strip().str.lower()

    orders = orders.dropna(
        subset=['created_at', 'city', 'quantity', 'price']
    )
    orders = orders.loc[
        (orders['quantity'] > 0) & (orders['price'] > 0)
    ]

    orders['revenue'] = orders['quantity'] * orders['price']
    return orders.reset_index(drop=True)


if __name__ == '__main__':
    raw = pd.DataFrame({
        'order_id': [101, 102, 103, 104, 105],
        'created_at': ['2026-10-01', '2026-10-02', '2026-10-03',
                       'неизвестно', '2026-10-05'],
        'city': [' Москва ', 'санкт-петербург', 'Казань', 'Москва', None],
        'category': ['книги', 'игры', 'книги', 'игры', 'книги'],
        'quantity': ['2', '1', '—', '3', '1'],
        'price': ['1 250 ₽', '990 ₽', '800 ₽', '0 ₽', '500 ₽'],
        'status': [' Оплачен ', 'ОПЛАЧЕН', 'оплачен', 'отменен',
                   'оплачен'],
        'customer_id': [1, 2, 3, 4, 5],
    })
    source = raw.copy(deep=True)
    clean = clean_orders(raw)

    assert raw.equals(source)
    assert clean['order_id'].tolist() == [101, 102]
    assert clean['city'].tolist() == ['Москва', 'Санкт-Петербург']
    assert clean['status'].tolist() == ['оплачен', 'оплачен']
    assert clean['revenue'].tolist() == [2500, 990]
    assert str(clean['created_at'].dtype).startswith('datetime64')
    assert clean.index.tolist() == [0, 1]

    # Дополнительные граничные случаи: цена с запятой, неположительные
    # значения и пропуски в городе/дате.
    extra = pd.DataFrame({
        'order_id': [201, 202, 203, 204],
        'created_at': ['2026-11-01', '2026-11-02', '2026-11-03',
                       '2026-11-04'],
        'city': ['Казань ', 'Москва', None, 'Казань'],
        'category': ['книги', 'книги', 'книги', 'книги'],
        'quantity': ['2', '0', '1', '1'],
        'price': ['1,5 ₽', '100 ₽', '100 ₽', '-10 ₽'],
        'status': ['оплачен', 'оплачен', 'оплачен', 'оплачен'],
        'customer_id': [1, 2, 3, 4],
    })
    clean_extra = clean_orders(extra)
    assert clean_extra['order_id'].tolist() == [201]
    assert clean_extra['revenue'].tolist() == [3.0]
    assert clean_extra['quantity'].tolist() == [2]

    print('задание 1: OK')
