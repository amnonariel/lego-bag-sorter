#!/usr/bin/env python3
"""Build one small JSON parts list per LEGO set from Rebrickable's free CSV downloads.

Usage: python3 tools/build_sets.py <folder with the .csv.gz downloads> <output folder>

Reads colors, sets, inventories, inventory_parts, inventory_minifigs and inventory_sets
(https://rebrickable.com/downloads/) and writes <output>/sets/<set_num>.json:
  {"n": set name, "y": year, "p": [[part, colour name, quantity], ...]}
Spare parts are left out. Minifigure parts and sub-sets are folded into their set.
"""
import csv, gzip, io, json, os, re, sys
from collections import defaultdict

src, out = sys.argv[1], sys.argv[2]


def read(name):
    with gzip.open(os.path.join(src, name + '.csv.gz'), 'rt', encoding='utf-8', newline='') as f:
        yield from csv.DictReader(f)


def is_true(v):
    return str(v).strip().lower() in ('t', 'true', '1', 'yes')


colors = {r['id']: r['name'] for r in read('colors')}
info = {r['set_num']: (r['name'], int(r['year'] or 0)) for r in read('sets')}

# Keep the first version of each inventory (later versions are corrections or reissues).
inv_of = {}
for r in read('inventories'):
    v = int(r.get('version') or 1)
    if r['set_num'] not in inv_of or v < inv_of[r['set_num']][0]:
        inv_of[r['set_num']] = (v, r['id'])
inv_of = {k: v[1] for k, v in inv_of.items()}
wanted = set(inv_of.values())

parts = defaultdict(list)
for r in read('inventory_parts'):
    if r['inventory_id'] in wanted and not is_true(r.get('is_spare', 'f')):
        parts[r['inventory_id']].append((r['part_num'], colors.get(r['color_id'], ''), int(r['quantity'] or 0)))

children = defaultdict(list)  # inventory -> [(minifig or sub-set number, quantity)]
for name, key in (('inventory_minifigs', 'fig_num'), ('inventory_sets', 'set_num')):
    for r in read(name):
        if r['inventory_id'] in wanted:
            children[r['inventory_id']].append((r[key], int(r['quantity'] or 0)))

memo = {}


def contents(num, depth=0):
    """All parts of a set or minifigure, as {(part, colour): qty}."""
    if num in memo:
        return memo[num]
    total = defaultdict(int)
    inv = inv_of.get(num)
    if inv and depth < 4:
        for part, col, q in parts.get(inv, ()):
            total[(part, col)] += q
        for child, q in children.get(inv, ()):
            for k, cq in contents(child, depth + 1).items():
                total[k] += cq * q
    memo[num] = dict(total)
    return memo[num]


os.makedirs(os.path.join(out, 'sets'), exist_ok=True)
written = 0
for num in inv_of:
    if num.startswith('fig-') or not re.fullmatch(r'[\w.-]+', num):
        continue
    items = contents(num)
    if not items:
        continue
    name, year = info.get(num, ('', 0))
    p = sorted([[part, col, q] for (part, col), q in items.items() if q > 0])
    with open(os.path.join(out, 'sets', num + '.json'), 'w', encoding='utf-8') as f:
        json.dump({'n': name, 'y': year, 'p': p}, f, ensure_ascii=False, separators=(',', ':'))
    written += 1

with open(os.path.join(out, 'README.md'), 'w', encoding='utf-8') as f:
    f.write('Set parts lists built automatically from the Rebrickable downloads '
            '(https://rebrickable.com/downloads/). Do not edit by hand.\n')
print(f'Wrote {written} sets')
if written < 1000 and not os.environ.get('ALLOW_SMALL'):
    sys.exit('Too few sets written; the downloads probably changed format.')
