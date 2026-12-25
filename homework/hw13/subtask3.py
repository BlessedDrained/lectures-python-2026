"""Выручка по месяцам и категориям.

Месяц выделяется как строка ``'YYYY-MM'`` из ``created_at``.
``pivot_table`` с ``fill_value=0`` ставит нули для сочетаний
месяц × категория без продаж.

Выводы для тестовой таблицы в ``__main__``:
1. Выручка в ноябре выше: 800 против 650 в октябре.
2. Категория «техника» сильнее всего влияет на результат: её
   суммарная выручка 1100, против 300 у «книг» и 50 у «дома».
"""

import pandas as pd


def monthly_category_pivot(orders):
    paid = orders.loc[
        orders['status'].str.strip().str.lower() == 'оплачен'
    ].copy()
    paid['created_at'] = pd.to_datetime(
        paid['created_at'], errors='coerce'
    )
    paid = paid.dropna(subset=['created_at'])
    paid['month'] = paid['created_at'].dt.strftime('%Y-%m')

    return pd.pivot_table(
        paid,
        index='month',
        columns='category',
        values='revenue',
        aggfunc='sum',
        fill_value=0,
    )


if __name__ == '__main__':
    orders = pd.DataFrame({
        'created_at': pd.to_datetime([
            '2026-10-05', '2026-10-06', '2026-10-07',
            '2026-11-02', '2026-11-03', '2026-11-04', '2026-11-05',
        ]),
        'category': ['книги', 'техника', 'дом', 'книги',
                     'техника', 'дом', 'книги'],
        'status': ['оплачен', 'оплачен', 'оплачен', 'оплачен',
                   'оплачен', 'отменен', 'отменен'],
        'revenue': [100, 500, 50, 200, 600, 999, 999],
    })
    source = orders.copy(deep=True)

    pivot = monthly_category_pivot(orders)

    assert orders.equals(source)
    assert pivot.index.tolist() == ['2026-10', '2026-11']
    assert pivot.loc['2026-10', 'книги'] == 100
    assert pivot.loc['2026-10', 'техника'] == 500
    assert pivot.loc['2026-10', 'дом'] == 50
    assert pivot.loc['2026-11', 'книги'] == 200
    assert pivot.loc['2026-11', 'техника'] == 600
    # Отменённые заказы исключены, поэтому дом в ноябре -- 0.
    assert pivot.loc['2026-11', 'дом'] == 0

    # Выводы, соответствующие таблице выше.
    assert pivot.loc['2026-11'].sum() > pivot.loc['2026-10'].sum()
    assert pivot['техника'].sum() > pivot['книги'].sum()
    assert pivot['техника'].sum() > pivot['дом'].sum()

    print('задание 3: OK')
