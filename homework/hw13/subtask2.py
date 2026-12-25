"""Отчет по городам.

Фильтруем только оплаченные заказы, агрегируем именованными
операциями ``groupby`` и присоединяем планы через ``merge`` с
``validate='one_to_one'``: после группировки на город одна строка,
а в ``targets`` город тоже должен встречаться не более одного раза.
Исходные таблицы не изменяются: ``loc`` и ``groupby``/``merge``
создают новые таблицы.
"""

import pandas as pd


def city_report(orders, targets):
    paid = orders.loc[
        orders['status'].str.strip().str.lower() == 'оплачен'
    ]

    report = (
        paid.groupby('city', as_index=False)
        .agg(
            orders=('order_id', 'count'),
            customers=('customer_id', 'nunique'),
            revenue=('revenue', 'sum'),
            average_check=('revenue', 'mean'),
        )
    )

    report = report.merge(
        targets, on='city', how='left', validate='one_to_one'
    )
    report['target_gap'] = report['revenue'] - report['target']
    return report.sort_values('revenue', ascending=False).reset_index(
        drop=True
    )


if __name__ == '__main__':
    orders = pd.DataFrame({
        'order_id': [1, 2, 3, 4],
        'city': ['Москва', 'Москва', 'Казань', 'Санкт-Петербург'],
        'customer_id': [10, 11, 10, 12],
        'status': ['оплачен', 'оплачен', 'оплачен', 'отменен'],
        'revenue': [1500, 500, 700, 900],
    })
    targets = pd.DataFrame({
        'city': ['Москва', 'Санкт-Петербург', 'Казань'],
        'manager': ['Алина', 'Борис', 'Вера'],
        'target': [1800, 1000, 800],
    })
    orders_source = orders.copy(deep=True)
    targets_source = targets.copy(deep=True)

    report = city_report(orders, targets)

    assert orders.equals(orders_source)
    assert targets.equals(targets_source)
    assert report['city'].tolist() == ['Москва', 'Казань']
    moscow = report.loc[report['city'] == 'Москва'].iloc[0]
    assert (moscow['orders'], moscow['customers'], moscow['revenue']) == (
        2, 2, 2000
    )
    assert moscow['manager'] == 'Алина' and moscow['target_gap'] == 200
    assert moscow['average_check'] == 1000.0

    # Город, где все заказы отменены, в отчет не попадает.
    assert 'Санкт-Петербург' not in report['city'].tolist()
    kazan = report.loc[report['city'] == 'Казань'].iloc[0]
    assert (kazan['orders'], kazan['customers'], kazan['revenue']) == (
        1, 1, 700
    )
    assert kazan['target_gap'] == -100

    print('задание 2: OK')
