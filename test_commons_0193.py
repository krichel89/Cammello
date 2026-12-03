"""Campaigns from Commons (0.19.3), against faked Commons/Wikidata answers.

Run headless:  QT_QPA_PLATFORM=offscreen python3 test_commons_0193.py
"""
import json
import os
import sys
import tempfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
_HOME = tempfile.mkdtemp()
os.environ['HOME'] = _HOME
os.environ['USERPROFILE'] = _HOME
os.environ['CAMMELLO_NO_CAMPAIGNS'] = '1'
os.environ['CAMMELLO_WORKFLOWS'] = os.path.join(_HOME, 'Cammello',
                                                'workflows.toml')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import requests
from cammello import campaign_sync as cs
from cammello import workflow_config as wc

fails = []


def check(label, ok, _info=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok else ' ' + str(_info)))
    if not ok:
        fails.append(label)


DAKAR = {
    'enabled': True,
    'display': {'headerLabel': '{{WikiPortraits Upload Campaign|Dakar}}'},
    'defaults': {'categories': ['Dakar Biennale 2026']},
    'autoAdd': {'wikitext': '{{WikiPortraits Dakar Biennale 2026}}'},
    'licensing': {'ownWorkDefault': 'own',
                  'ownWork': {'licenses': ['cc-by-sa-4.0', 'cc-by-4.0']}},
    'fields': [{'wikitext': 'x'}],
}
LISTPAGE = ("Intro text\n* [[Campaign:Dakar Biennale 2026|Dakar]]\n"
            "* Campaign:Frankfurter_Buchmesse_2026\n# Plain Name\n"
            "* [[Campaign:Dakar Biennale 2026]]\nnot a bullet\n")


class Resp:
    def __init__(self, data, status=200):
        self.status_code = status
        self.content = json.dumps(data).encode()
        self._d = data

    def json(self):
        return self._d


class Session:
    def __init__(self, pages, wd, existing=(), fail=False):
        self.pages, self.wd, self.existing, self.fail = \
            pages, wd, set(existing), fail
        self.headers = {}

    def get(self, url, params=None, timeout=None):
        if self.fail:
            raise requests.ConnectionError('offline')
        if 'sparql' in url:
            cat = params['query'].split('"')[1]
            rows = self.wd.get(cat, [])
            return Resp({'results': {'bindings': rows}})
        title = params['titles']
        if 'revisions' in params.get('prop', ''):
            if title in self.pages:
                return Resp({'query': {'pages': [{'revisions': [
                    {'slots': {'main': {'content': self.pages[title]}}}]}]}})
            return Resp({'query': {'pages': [{'missing': True}]}})
        if title in self.existing:
            return Resp({'query': {'pages': [{'pageid': 1}]}})
        return Resp({'query': {'pages': [{'missing': True}]}})


def row(q, start=None, point=None):
    r = {'item': {'value': 'http://www.wikidata.org/entity/' + q}}
    if start:
        r['start'] = {'value': start + 'T00:00:00Z'}
    if point:
        r['point'] = {'value': point + 'T00:00:00Z'}
    return r


# list page
check('parse_list', cs.parse_list(LISTPAGE) == [
    'Dakar Biennale 2026', 'Frankfurter Buchmesse 2026', 'Plain Name'])
check('parse_list table/running text/comment/colon', cs.parse_list(
    '{| class="wikitable"\n|-\n| [[Campaign:A b|x]] || [[:Campaign:C_d]]\n'
    '|}\n<!-- [[Campaign:Hidden]] -->\nText [[Campaign:A b]] more\n')
    == ['A b', 'C d'])
check('parse_list empty', cs.parse_list('nothing') == [])

# wikidata
wd = {'Dakar Biennale 2026': [row('Q1', point='2026-01-01')],
      'Two': [row('Q2'), row('Q3')],
      'Buch': [row('Q4', start='2026-10-07', point='2026-10-01')]}
s = Session({}, wd)
check('wd single', cs.wikidata_event('Dakar Biennale 2026', s)
      == ('Q1', '2026-01-01', ''))
check('wd start wins', cs.wikidata_event('Buch', s)[:2]
      == ('Q4', '2026-10-07'))
q, d, note = cs.wikidata_event('Two', s)
check('wd several -> none + note', q is None and 'several' in note)
q, d, note = cs.wikidata_event('Nope', s)
check('wd none -> note', q is None and 'no Wikidata' in note)

# one campaign
pages = {'Campaign:Dakar Biennale 2026': json.dumps(DAKAR),
         cs.LIST_PAGE: LISTPAGE}
s = Session(pages, wd, existing=['Category:Uploaded via Campaign:'
                                 'Dakar Biennale 2026'])
r = cs.fetch_one('Dakar Biennale 2026', s)
check('fetch ok', r['ok'] and not r['error'])
wf = r['wf']
check('key', wf['key'] == 'commons-dakar-biennale-2026')
check('templates', wf['set']['templates']
      == '{{WikiPortraits Dakar Biennale 2026}}')
check('categories + tracking', wf['set']['categories']
      == 'Dakar Biennale 2026; Uploaded via Campaign:Dakar Biennale 2026')
check('created_during', wf['set']['created_during'] == 'Q1')
check('default licence not set', 'license' not in wf['set'])
check('notes mention fields', any('fields' in n for n in r['notes']))
check('date', wf['date'] == '2026-01-01')

check('title from template', cs.title_of(DAKAR, 'x') == 'Dakar')
check('title plain', cs.title_of({'display': {'headerLabel':
      "'''Hi''' [[Foo|there]]"}}, 'x') == 'Hi there')
check('title fallback', cs.title_of({}, 'x') == 'x'
      and cs.title_of({'display': {'headerLabel': '{{T}}'}}, 'x') == 'x'
      and cs.title_of({'display': {'headerLabel': 3}}, 'x') == 'x')
check('title used as name', wf['name'] == 'Dakar')
# no tracking category -> not added; cc-by first -> licence
cfg = dict(DAKAR, licensing={'ownWork': {'licenses': ['cc-by-4.0']}})
w2 = cs.build('X', cfg)
check('licence mapped', w2['set']['license'] == '{{Cc-by-4.0}}')
check('no tracking', 'Uploaded' not in w2['set']['categories'])
w3 = cs.build('X', dict(DAKAR, licensing={'ownWork': {'licenses': ['zzz']}}),
              notes=(n := []))
check('unknown licence noted', 'license' not in w3['set'] and n)

# hostile values survive the TOML round trip
cfg = {'defaults': {'categories': ['A "quoted" \\ cat', 'Ünï; x']},
       'autoAdd': {'wikitext': 'line1\nline2 {{T|"x"}}'}}
pages2 = {'Campaign:Evil': json.dumps(cfg)}
r = cs.fetch_one('Evil', Session(pages2, {}))
check('hostile ok', r['ok'])
e = wc._parse_bytes(r['text'].encode(), 'x')[0][0]
check('round trip templates',
      e['set'][wc.field_name('templates')] == 'line1\nline2 {{T|"x"}}')

# failures never raise
r = cs.fetch_one('Dakar Biennale 2026', Session({}, {}))
check('missing page -> error', not r['ok'] and 'does not exist' in r['error'])
r = cs.fetch_one('Bad', Session({'Campaign:Bad': '{nope'}, {}))
check('bad json -> error', not r['ok'] and 'JSON' in r['error'])
r = cs.fetch_one('Bad', Session({'Campaign:Bad': '[1]'}, {}))
check('json list -> error', not r['ok'])
r = cs.fetch_one('X', Session({}, {}, fail=True))
check('offline -> error', not r['ok'] and 'no connection' in r['error'])
try:
    cs.fetch_list(Session({}, {}))
    check('list missing raises', False)
except cs.SyncError:
    check('list missing raises', True)
check('fetch_list', cs.fetch_list(Session(pages, {}))[0]
      == 'Dakar Biennale 2026')

# install / installed / remove
r = cs.fetch_one('Dakar Biennale 2026', Session(pages, wd))
fn, err = cs.install(r)
check('install', fn == 'commons_dakar-biennale-2026.cammello' and not err)
check('installed()', cs.installed() == {'Dakar Biennale 2026': fn})
entries = wc.reload()
check('shows up as campaign', any(w['key'] == 'commons-dakar-biennale-2026'
                                  and w.get('campaign') for w in entries))
fn2, err = cs.install(r)
check('replace own file', fn2 == fn and not err)
# a foreign file of the same name is never replaced
dest = os.path.join(wc.extras_dir(), fn)
_t = open(dest, encoding='utf-8').read().split('\n', 1)[1]
open(dest, 'w', encoding='utf-8').write(_t)
check('foreign not listed', cs.installed() == {})
fn3, err = cs.install(r)
check('foreign file kept', fn3 is None and 'not from Commons' in err)
check('remove foreign no-op', cs.remove('Dakar Biennale 2026') is False
      and os.path.exists(dest))
os.remove(dest)
cs.install(r)
check('remove own', cs.remove('Dakar Biennale 2026') is True
      and cs.installed() == {})

# dialog
from PyQt5.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication([])
QMessageBox.information = staticmethod(lambda *a, **k: 0)
QMessageBox.warning = staticmethod(lambda *a, **k: 0)
from cammello import campaign_dialog as cd

cs._session = lambda: Session(pages, wd)
dlg = cd.CampaignDialog(None, None)
dlg._job.wait(5000)
app.processEvents()
check('dialog lists', list(dlg._boxes) == [
    'Dakar Biennale 2026', 'Frankfurter Buchmesse 2026', 'Plain Name'])
dlg._boxes['Dakar Biennale 2026'].setChecked(True)
dlg._apply()
dlg._job.wait(5000)
app.processEvents()
check('dialog installed', 'Dakar Biennale 2026' in cs.installed()
      and dlg.changed)
dlg2 = cd.CampaignDialog(None, None)
dlg2._job.wait(5000)
app.processEvents()
check('installed is pre-ticked',
      dlg2._boxes['Dakar Biennale 2026'].isChecked())
dlg2._boxes['Dakar Biennale 2026'].setChecked(False)
dlg2._apply()
dlg2._job.wait(5000)
app.processEvents()
check('dialog removed', cs.installed() == {})

# ── at start (0.19.4) ────────────────────────────────────────────────────
pages3 = dict(pages)
pages3['Campaign:Frankfurter Buchmesse 2026'] = json.dumps(
    {'defaults': {'categories': ['Frankfurter Buchmesse 2026']},
     'autoAdd': {'wikitext': '{{B}}'}})
s3 = Session(pages3, wd)
cs.save_state({'declined': [], 'hashes': {}})
check('auto: enabled only for the real folder', not cs.auto_sync_enabled())
out = cs.auto_sync(s3)
check('auto: adds new ones, not "Plain Name" (no page) as success',
      sorted(out['added']) == ['Dakar Biennale 2026',
                               'Frankfurter Buchmesse 2026']
      and any('Plain Name' in p for p in out['problems']), str(out))
out = cs.auto_sync(s3)
check('auto: second run changes nothing', not out['added']
      and not out['refreshed'], str(out))
# Commons changes the template -> refreshed (file untouched)
pages3['Campaign:Frankfurter Buchmesse 2026'] = json.dumps(
    {'defaults': {'categories': ['Frankfurter Buchmesse 2026']},
     'autoAdd': {'wikitext': '{{B2}}'}})
out = cs.auto_sync(s3)
check('auto: untouched file refreshed', out['refreshed']
      == ['Frankfurter Buchmesse 2026'], str(out))
# the user edits a file -> left alone
fn = cs.installed()['Dakar Biennale 2026']
dest = os.path.join(wc.extras_dir(), fn)
open(dest, 'a', encoding='utf-8').write('\n# my note\n')
pages3['Campaign:Dakar Biennale 2026'] = json.dumps(dict(DAKAR, autoAdd={
    'wikitext': 'changed'}))
out = cs.auto_sync(s3)
check('auto: edited file left alone', not out['refreshed']
      and 'my note' in open(dest, encoding='utf-8').read(), str(out))
# the user removes one -> it does not come back
cs.remove('Frankfurter Buchmesse 2026')
out = cs.auto_sync(s3)
check('auto: removed one stays removed', not out['added']
      and 'Frankfurter Buchmesse 2026' not in cs.installed(), str(out))
# ticking again lifts it
cs.lift_decline('Frankfurter Buchmesse 2026')
out = cs.auto_sync(s3)
check('auto: ticked again -> back', out['added']
      == ['Frankfurter Buchmesse 2026'], str(out))
out = cs.auto_sync(Session({}, {}, fail=True))
check('auto: offline is a quiet problem line',
      not out['added'] and out['problems'], str(out))

print('FAILED: %s' % fails if fails else 'ALL OK')
sys.exit(1 if fails else 0)
