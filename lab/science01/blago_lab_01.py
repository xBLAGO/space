#!/usr/bin/env python3
"""BLAGO 01. Независимая проверка. Python 3.10+, только стандартная библиотека.
Запуск полного перебора: python3 blago_lab_01.py
Одна матрица: python3 blago_lab_01.py 16a5
Шестнадцатеричный код читается справа налево от Анны к Глебу.
Биты каждой цифры: Север 1 = 1, Север 2 = 2, Юг 1 = 4, Юг 2 = 8.
4 в кортеже плана означает отсутствие места. 0, 1, 2, 3 обозначают места.
Все данные вымышлены. Сетевых запросов и операций с данными людей нет.
"""
import json
import sys
from collections import Counter
from itertools import product

EMPTY, LOCAL = 4, 0xCC33

def require(condition, label):
    if not condition:
        raise AssertionError(label)

def edge_mask(plan):
    return sum(1 << (4*i+j) for i, j in enumerate(plan) if j != EMPTY)

def people(plan):
    return sum(1 << i for i, j in enumerate(plan) if j != EMPTY)

def pack(plan):
    return (plan.count(EMPTY), plan, edge_mask(plan), people(plan))

# Упорядочение по убыванию числа записей, затем лексикографически.
PLANS = sorted(pack(p) for p in product(range(5), repeat=4)
               if len(set(p) - {EMPTY}) == 4-p.count(EMPTY))
require(len(PLANS) == 209, 'Число возможных расписаний')

def maxima(mask):
    best = 5
    for empty, p, edges, covered in PLANS:
        if empty > best:
            break
        if (edges & mask) == edges:
            best = empty
            yield p, covered

def moved(a, b):
    return sum(x != EMPTY and x != y for x, y in zip(a,b))

def chains(mask, start):
    """Второй метод. Ищем увеличивающие пути из ещё свободных вершин."""
    plan = list(start)
    used = {s:i for i,s in enumerate(plan) if s != EMPTY}
    def extend(i, visited):
        for s in range(4):
            if s not in visited and mask & (1 << (4*i+s)):
                visited.add(s)
                if s not in used or extend(used[s], visited):
                    used[s] = i
                    plan[i] = s
                    return True
        return False
    for i in range(4):
        if plan[i] == EMPTY:
            extend(i, set())
    return tuple(plan)

def study(mask, initial_mask=None):
    overall = list(maxima(mask))
    size = overall[0][1].bit_count()
    # Изменение оснащения мастерской происходит ПОСЛЕ исходной записи.
    base = mask if initial_mask is None else initial_mask
    require((base & LOCAL & mask)==(base & LOCAL), 'Прежние локальные места должны оставаться доступны')
    starts = list(maxima(base & LOCAL))
    results = []
    for old,h in starts:
        # Независимая сверка полного перебора и достраивания цепочками.
        alt = chains(mask,old)
        require(people(alt) & h == h and people(alt).bit_count()==size
                and edge_mask(alt)&mask==edge_mask(alt)
                and len(set(alt)-{EMPTY})==size, ('Путь',mask,old,alt))
        options = [(moved(old,p),p) for p,cover in overall if (cover & h)==h]
        require(options, ('Максимум с сохранением людей не найден',mask,old))
        edits, best = min(options)
        results.append((edits, old, best))
    first = starts[0][1]
    return {
        'matrix': format(mask,'04x'),
        'local': first.bit_count(), 'network': size,
        'naive': overall[0][0],
        'naive_lost': bool(first & ~overall[0][1]),
        'loss_possible': any(first & ~q for p,q in overall),
        'start_count': len(results),
        'initial': results[0][1], 'protected': results[0][2],
        'moves': results[0][0], 'min_moves_over_starts': min(r[0] for r in results),
        'max_moves_over_starts': max(r[0] for r in results)
    }

def check_examples():
    for edits in range(8):
        # Анна, Борис и Вера могут по отдельности снять свой вариант.
        mask = 0x1421 | sum(bit for i,bit in enumerate((4,128,512)) if edits&(1<<i))
        for key in (False,True):
            r=study(mask | (0x8000 if key else 0), initial_mask=0x16a5)
            require(r['initial']==(0,1,2,4) and r['network']==3+int(key or edits==7)
                    and r['moves']==(3 if edits==7 and not key else 0),
                    ('Цепочка', edits,key,r))
    require(study(0x96A5)['local']==4, 'С инструментом на месте сеть уже не нужна')
    r=study(0x1424)
    require(r['naive']==(2,1,4,0) and r['protected']==(4,1,2,0)
            and r['naive_lost'], 'Вытеснение')
    require(study(0)['network']==0 and study(65535)['moves']==0, 'Границы')

def census():
    counts = Counter()
    for mask in range(2**16):
        r = study(mask)
        gain = r['network'] - r['local']
        require(gain>=0, ('Потеря суммарного числа', mask))
        counts['matrices'] += 1
        counts['starting_plans'] += r['start_count']
        counts['gain_'+str(gain)] += 1
        counts['more'] += int(gain>0)
        counts['equal'] += int(gain==0)
        counts['naive_lost'] += int(r['naive_lost'])
        counts['naive_lost_with_gain'] += int(gain>0 and r['naive_lost'])
        counts['any_loss_with_gain'] += int(gain>0 and r['loss_possible'])
        counts['moves_needed_for_every_start'] += int(r['min_moves_over_starts']>0)
        counts['min_moves_'+str(r['min_moves_over_starts'])] += 1
        counts['first_moves_'+str(r['moves'])] += 1
    return dict(counts)

if __name__=='__main__':
    check_examples()
    if len(sys.argv)>1:
        x=int(sys.argv[1],16)
        require(0<=x<=65535, 'Диапазон 0000..ffff')
        answer=study(x)
    else:
        answer=census()
    print(json.dumps(answer, ensure_ascii=False, indent=2, sort_keys=True))
