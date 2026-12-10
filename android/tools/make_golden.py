"""Reference results for the Android port, produced by the DESKTOP code.

Run from the repo root:  QT_QPA_PLATFORM=offscreen python3 android/tools/make_golden.py
Writes android/app/src/test/resources/golden.json. GoldenTest.kt feeds the
same inputs to the Kotlin port and compares - the desktop is the
specification, so this file is regenerated whenever sdc.py, music.py or
workflow_config.py change.
"""
import json
import os
import re
import sys
import tomllib

sys.path.insert(0, os.getcwd())
from cammello import sdc, music, workflow_config  # noqa: E402
from cammello.api import MediaWikiApi  # noqa: E402
from cammello.constants import (PROPERTY_MAP, TRACKING_CATEGORY_WIKITEXT,  # noqa: E402
                                ALT_TEXT_PROPERTY)
from cammello.exif import parse_coordinates  # noqa: E402

cases = []


def add(kind, inp, out):
    cases.append({'kind': kind, 'in': inp, 'out': out})


# ── the worker's page half (workers.UploadWorker.run, photo path) ─────────
def page(row, desc_all):
    sd, clean = sdc.extract_structured_data(desc_all)
    other = row.get('other_templates', '')
    lic = row.get('license_text', '')
    row = dict(row)
    for k in ('author', 'source', 'permission', 'other_fields'):
        row[k], _ = sdc.strip_section_headings(row.get(k, ''))
    clean, _ = sdc.strip_section_headings(clean)
    other, _ = sdc.strip_section_headings(other)
    lic, _ = sdc.strip_section_headings(lic)
    cats, clean = sdc.collect_categories(clean)
    seen = set(cats)
    clean, hoisted = sdc.hoist_nonlang_templates(clean)
    if hoisted:
        packed = re.sub(r'\s+', '', other)
        add_ = [t for t in hoisted if re.sub(r'\s+', '', t) not in packed]
        if add_:
            j = '\n'.join(add_)
            other = (other.rstrip() + '\n' + j).strip() if other.strip() else j
    pcat = sdc.normalize_category_name(re.sub(r'[\[\]{}|<>#]', '', row.get('photographer_category', '') or ''))
    if pcat:
        line = f'[[Category:{pcat}]]'
        if line not in seen:
            cats.append(line); seen.add(line)
    if TRACKING_CATEGORY_WIKITEXT not in seen:
        cats.append(TRACKING_CATEGORY_WIKITEXT); seen.add(TRACKING_CATEGORY_WIKITEXT)
    mnt = sdc.wikiportraits_maintenance_category(sd, ' '.join(cats) + ' ' + (other or ''))
    if mnt and mnt not in seen:
        cats.append(mnt)
    coords = parse_coordinates(sd.get('coordinates', ''))
    obj = parse_coordinates(sd.get('object_coordinates', ''))
    text = sdc.build_photo_wikitext(row, clean, cats, other, lic, coords, obj)
    # structured data exactly like the worker (without the EXIF part)
    labels, claims = {}, []
    for key, val in sd.items():
        if key.startswith('caption_'):
            labels[key[8:]] = val
        elif key.startswith('alt_'):
            if val.strip():
                claims.append((ALT_TEXT_PROPERTY, ('monolingual', val.strip(), key[4:])))
        elif key in PROPERTY_MAP:
            prop = PROPERTY_MAP[key]
            if key in ('coordinates', 'object_coordinates'):
                c = parse_coordinates(val)
                if c:
                    claims.append((prop, ('coord',) + c))
            elif key == 'depicts':
                for q in re.split(r'[;,]', val):
                    if q.strip():
                        claims.append((prop, q.strip()))
            else:
                claims.append((prop, val))
    payload = sdc_payload(labels, claims)
    return text, sd, payload


def sdc_payload(labels, claims):
    labels_data = {l: {'language': l, 'value': v} for l, v in labels.items() if v}
    out, seen = [], set()
    for prop, value in claims:
        dv = MediaWikiApi._datavalue(value)
        if dv is None:
            continue
        key = json.dumps([prop, dv], sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        out.append({'mainsnak': {'snaktype': 'value', 'property': prop, 'datavalue': dv},
                    'type': 'statement', 'rank': 'normal'})
    if not labels_data and not out:
        return None
    data = {}
    if labels_data:
        data['labels'] = labels_data
    if out:
        data['claims'] = out
    return data


ROW = {'date': '2026-02-14 19:30:00', 'author': '[[User:Seewolf|Harald Krichel]]',
       'source': '{{own}}', 'permission': '', 'license_text': '{{Cc-by-sa-4.0}}',
       'other_templates': '{{WikiPortraits Berlinale 2026}}\n{{Do not crop}}',
       'photographer_category': 'Photographs by Harald Krichel', 'other_fields': '',
       'template': 'Information'}

base = ('creator=Q123\ncopyright=Q73566113\nlicense=Q18199165\n'
        'depicts=Q1; Q2\ncreated_during=Q141663636\ngallery_suffix=Berlinale 2026\n'
        '[[Category:Berlinale 2026]]\n{{de|1=Basis}}\n# comment line\n'
        '{{Personality rights}}')
per_file = ('caption_en=Anna Muster at the Berlinale 2026\ncaption_DE=Anna Muster bei der Berlinale\n'
            'depicts=Q2;Q3\ncoordinates=52.509, 13.373\n{{en|1=Anna at the [[red carpet]]}}\n'
            '[[category:Anna Muster]]\n== {{int:filedesc}} ==\nalt_en=A woman smiling')
descs = [
    (base, per_file),
    ('', 'caption_en=Only file\n{{en|1=x}}'),
    ('gallery_suffix=G\ndepicts_override=no_item\n{{WikiPortraits X}}', 'gallery_suffix=ignored\ncaption_fr=Bonjour'),
    ('object_coordinates=48.1371540, 11.5761240\ncoordinates=bad', '{{en|1=a {{tl|nested}} b}}\n{{Do not crop}}\n\n\n\ntext'),
    ('depicts_override=not_applicable', 'caption_ms-arab=x\ncaption_zh-hant=y\ndepicts=q5, Q5'),
]
for b, f in descs:
    merged, warnings = sdc.merge_descriptions(b, f)
    add('merge', {'base': b, 'file': f}, {'text': merged, 'warnings': warnings})
    for row in (ROW, dict(ROW, other_templates='', license_text='== {{int:license-header}} ==\n{{Cc-zero}}',
                          photographer_category='[[Category:Me]]', other_fields='{{Credit line|x}}',
                          author='== {{int:filedesc}} ==\nMe', permission='OTRS')):
        text, sd, payload = page(row, merged)
        add('page', {'row': row, 'desc': merged}, {'wikitext': text, 'sd': sd, 'payload': payload})

for name, src in [('anna  muster.jpg', 'x.JPG'), ('File:Anna Muster', 'IMG_1.jpeg'), ('a_b c .png', 'z.png'),
                  ('Datei:schloss.tif', 'q.TIF'), ('', 'IMG_0001.jpg'), ('Bad:name.jpg', 'x.jpg'),
                  ('x%20y.jpg', 'x.jpg'), ('a&amp;b.jpg', 'x.jpg'), ('a[b].jpg', 'x.jpg'), ('sig~~~.jpg', 'x.jpg'),
                  ('../x.jpg', 'x.jpg'), ('Name.webp', 'n.webp'), ('ä' * 130 + '.jpg', 'x.jpg'), ('Mit‎LRM.jpg', 'x.jpg')]:
    try:
        out = {'ok': sdc.normalize_commons_filename(name, src)}
    except ValueError:
        out = {'error': True}
    add('filename', {'target': name, 'source': src}, out)

for existing in [None, '', 'Intro', 'Intro\n<gallery mode="packed-hover" heights="240">\nFile:A.jpg\n</gallery>\n[[Category:X]]']:
    entries = [('B.jpg', 'Bea Beispiel at the Berlinale'), ('C.jpg', ''), ('D.jpg', 'Name|with<pipe> bei Event')]
    new = ''
    for fname, caption in entries:
        n = sdc.extract_name_from_caption(caption)
        if n:
            n = n.replace('|', '-').replace('\n', ' ').replace('\r', '').replace('<', '&lt;')
            new += f'File:{fname}|{n}\n'
        else:
            new += f'File:{fname}\n'
    add('gallery', {'existing': existing, 'entries': entries}, {'entries': new, 'text': MediaWikiApi._gallery_text(existing, new)})

add('statements', {'s': {'P1435': 'Q1; Q2;Q1', 'P856': 'https://x.org/a;b', 'P170': 'Q9', 'bad': 'Q1', 'P31': ' '}, 'taken': ['P170']},
    {'claims': [[p, list(v) if isinstance(v, tuple) else v] for p, v in sdc.statement_claims(
        {'P1435': 'Q1; Q2;Q1', 'P856': 'https://x.org/a;b', 'P170': 'Q9', 'bad': 'Q1', 'P31': ' '}, taken={'P170'})]})

for amount in [0.004, 250.0, 1 / 8000, 2.8, 100, 35.0, 1e-7, 12345678901.0, 0.0001, 0.00001, 1 / 3]:
    add('quantity', {'amount': amount}, {'s': '%+.10g' % float(amount)})

mvalues = {'komponist': '[[:en:Felix Mendelssohn|Felix Mendelssohn Bartoldy]]', 'todesjahr_komponist': '1847',
           'kompositionsjahr': '1845', 'werk': 'Six organ sonatas (Mendelssohn)',
           'lizenz_komposition': '{{PD-old-auto-expired}}', 'aufnehmender': '[[:de:Wolfram Syré|Wolfram Syré]]',
           'aufnahmetechnik': 'using a [[:en:Hauptwerk|Hauptwerk]] digital organ',
           'quellvorlage': '{{Organ Repertory Wolfram Syré}}', 'lizenz_aufnahme': '{{Wolfram Syré-permission}}',
           'instrument': 'organ', 'epoche': 'German and Austrian Romantic', 'land': 'Germany',
           'andere_versionen': '', 'quelle': '[https://example.org source]', 'genehmigung': ''}
add('music', {'values': mvalues, 'desc': '{{en|1=Organ sonata}}', 'cats': ['[[Category:A]]'], 'extra': '{{X}}'},
    {'wikitext': music.build_wikitext(mvalues, '{{en|1=Organ sonata}}', ['[[Category:A]]'], '{{X}}'),
     'candidates': music.category_candidates(mvalues)})
for t, y in [('{{A}} and {{B}}', '1900'), ('{{PD-old|deathyear=1}}', '2'), ('{{PD}}', ''), ('{{PD}}', '1847')]:
    add('deathyear', {'t': t, 'y': y}, {'s': music.with_deathyear(t, y)})

# workflows: the generated template, the campaign files, and a German-spelled file
german = '''[[workflow]]
schluessel = "alt"
name = "Altes Format"
felder_aus = ["kamerastandort", "nonsense"]
vorbelegung.quelle = "{{own}}"
setzen.kategorien = "A; B"
beispiel.autor = 'Me'
statements.p1435 = ["Q1", "Q2"]
date = 2026-11-24
'''
texts = [('template', workflow_config.template_text()), ('german', german)]
for f in sorted(os.listdir('cammello/assets/campaigns')):
    texts.append((f, open(os.path.join('cammello/assets/campaigns', f), encoding='utf-8').read()))
for name, text in texts:
    w = []
    entries = workflow_config._parse(tomllib.loads(text), w)
    add('workflows', {'name': name, 'text': text},
        {'entries': [{k: e[k] for k in ('key', 'label', 'date', 'hide', 'show', 'preset', 'set', 'example', 'statements')}
                     for e in entries], 'warnings': len(w)})

out = os.path.join('android', 'app', 'src', 'test', 'resources', 'golden.json')
with open(out, 'w', encoding='utf-8') as fh:
    json.dump(cases, fh, ensure_ascii=False, indent=1)
print(f'{len(cases)} cases -> {out}')
