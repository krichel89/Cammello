#!/usr/bin/env python3
"""0.19.6: rename scheme "Event + person".

The event is typed once for the whole series and remembered; the person is
the caption up to the first comma; the number counts per person.

Run headless:  QT_QPA_PLATFORM=offscreen python3 test_eventperson_0196.py
"""
import os
import sys

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QSettings

app = QApplication.instance() or QApplication([])

from cammello import sdc                                   # noqa: E402
from cammello.widgets import BulkRenameDialog              # noqa: E402
from cammello.constants import APP_NAME                    # noqa: E402

FAILED = []
PASSED = 0


def check(what, ok, detail=''):
    global PASSED
    if ok:
        PASSED += 1
    else:
        FAILED.append(f'{what}: {detail}')
        print(f'  FAIL {what} {detail}')


def eq(what, got, want):
    check(what, got == want, f'{got!r} instead of {want!r}')


EVENT = 'M\u00e1laga Film Festival 2026'
ANGELA = '\u00c1ngela Cervantes, Spanish actress'


def rows(*captions):
    return [{'captions': ({'en': c} if c else {}), 'event': 'Q138297215',
             'source': f'P10{i:05d}'} for i, c in enumerate(captions)]


# ── 1. the person out of the caption ─────────────────────────────────────
eq('profession dropped at the first comma',
   sdc.person_from_caption(ANGELA), '\u00c1ngela Cervantes')
eq('event half and profession both dropped',
   sdc.person_from_caption(ANGELA + ' at the ' + EVENT),
   '\u00c1ngela Cervantes')
eq('a caption without comma stays whole',
   sdc.person_from_caption('Anna Mueller'), 'Anna Mueller')
eq('no caption, no person', sdc.person_from_caption(''), '')

# ── 2. the names for a selection ─────────────────────────────────────────
eq("Harald's example",
   sdc.propose_event_person_names(rows(ANGELA), EVENT),
   [EVENT + ' - \u00c1ngela Cervantes - 1'])
eq('counted per person, in selection order',
   sdc.propose_event_person_names(
       rows(ANGELA, 'Anna Mueller, director', ANGELA), EVENT),
   [EVENT + ' - \u00c1ngela Cervantes - 1',
    EVENT + ' - Anna Mueller - 1',
    EVENT + ' - \u00c1ngela Cervantes - 2'])
names = sdc.propose_event_person_names(rows(*[ANGELA] * 12), EVENT)
eq('padded to the width of that person\'s count (first)', names[0],
   EVENT + ' - \u00c1ngela Cervantes - 01')
eq('padded to the width of that person\'s count (last)', names[-1],
   EVENT + ' - \u00c1ngela Cervantes - 12')
eq('the start number is honoured',
   sdc.propose_event_person_names(rows(ANGELA), EVENT, start=5),
   [EVENT + ' - \u00c1ngela Cervantes - 5'])
eq('no caption: event and number only',
   sdc.propose_event_person_names(rows(''), EVENT), [EVENT + ' - 1'])
eq('another caption language stands in',
   sdc.propose_event_person_names(
       [{'captions': {'es': '\u00c1ngela Cervantes, actriz'}}], EVENT),
   [EVENT + ' - \u00c1ngela Cervantes - 1'])
eq('surplus spaces in the typed event are tidied',
   sdc.propose_event_person_names(rows(ANGELA), '  ' + EVENT + '  '),
   [EVENT + ' - \u00c1ngela Cervantes - 1'])

# ── 2b. "Person and event": never a QID in the name ──────────────────────
eq('free-text event kept', sdc.event_label('Berlinale 2026', {}, 'en'),
   'Berlinale 2026')
eq('QID -> label in the caption language',
   sdc.event_label('Q138297215', {'en': 'Malaga FF 2026',
                                  'es': EVENT}, 'es'), EVENT)
eq('QID -> mul label when the language has none',
   sdc.event_label('Q138297215', {'mul': EVENT}, 'en'), EVENT)
eq('QID without label is left out',
   sdc.event_label('Q138297215', {'de': 'x'}, 'en'), '')
eq('old scheme with label',
   sdc.propose_names([{'captions': {'en': ANGELA}, 'event': 'Q138297215',
                       'event_labels': {'en': EVENT}, 'source': 'P1000123'}],
                     connector=' - ', digits=0),
   ['\u00c1ngela Cervantes, Spanish actress - ' + EVENT + ' 1000123'])
got = sdc.propose_names([{'captions': {'en': ANGELA}, 'event': 'Q138297215',
                          'source': 'P1000123'}], connector=' - ')
check('old scheme without label: no QID', 'Q138297215' not in got[0], got)
eq('old scheme without label: person and number',
   got, ['\u00c1ngela Cervantes, Spanish actress 1000123'])
eq('label follows the caption language actually used',
   sdc.propose_names([{'captions': {'es': 'Anna'}, 'event': 'Q5',
                       'event_labels': {'es': 'Festival', 'en': 'Fest'}}],
                     lang='en', connector=' - '),
   ['Anna - Festival 1'])

# mw_files._event_labels: one lookup, cached; a failure gives no labels.
from cammello import mw_files                              # noqa: E402
calls = []


class _Log:
    def warning(self, *a):
        calls.append('warn')


class _Host:
    logger = _Log()


_orig_fib = mw_files.fetch_in_background
try:
    def _fake_ok(parent, label, fn, qids):
        calls.append(tuple(qids))
        return {q: {'labels': {'en': 'L' + q}} for q in qids}, None, False
    mw_files.fetch_in_background = _fake_ok
    host = _Host()
    meth = None
    for name in dir(mw_files):
        obj = getattr(mw_files, name)
        if isinstance(obj, type) and '_event_labels' in vars(obj):
            meth = vars(obj)['_event_labels']
    check('_event_labels found', meth is not None)
    eq('labels fetched', meth(host, ['Q1', 'Q2']),
       {'Q1': {'en': 'LQ1'}, 'Q2': {'en': 'LQ2'}})
    meth(host, ['Q1'])
    eq('second ask served from the cache', calls, [('Q1', 'Q2')])

    def _fake_fail(parent, label, fn, qids):
        return None, OSError('offline'), False
    mw_files.fetch_in_background = _fake_fail
    eq('failed lookup: no labels', meth(host, ['Q3']), {'Q3': {}})
    check('failure is logged', 'warn' in calls, calls)
finally:
    mw_files.fetch_in_background = _orig_fib

# ── 3. the dialog ────────────────────────────────────────────────────────
s = QSettings(APP_NAME, 'BulkRename')
saved = {k: s.value(k) for k in ('scheme', 'event', 'text', 'template',
                                 'start')}
try:
    s.setValue('event', '')
    s.setValue('start', 1)
    material = rows(ANGELA, 'Anna Mueller, director')
    dlg = BulkRenameDialog(2, sources=[m['source'] for m in material],
                           exts=['.jpg', '.jpg'], caption_rows=material)
    idx = dlg.scheme_combo.findData('caption_event_person')
    check('scheme is offered', idx >= 0)
    dlg.scheme_combo.setCurrentIndex(idx)
    check('event field shown for the scheme', not dlg.event_edit.isHidden())
    check('custom text not used by the scheme',
          not dlg.text_edit.isEnabled())
    dlg.event_edit.setText(EVENT)
    eq('dialog names', dlg.names(),
       [EVENT + ' - \u00c1ngela Cervantes - 1',
        EVENT + ' - Anna Mueller - 1'])
    check('preview follows the event field',
          dlg.preview_lbl.text().startswith(EVENT + ' - '),
          dlg.preview_lbl.text())
    dlg._on_accept()
    eq('event remembered', s.value('event'), EVENT)
    eq('scheme remembered', s.value('scheme'), 'caption_event_person')

    dlg2 = BulkRenameDialog(1, caption_rows=rows(ANGELA))
    eq('reopened dialog brings the event back', dlg2.event_edit.text(),
       EVENT)
    eq('reopened dialog comes back on the scheme',
       dlg2.scheme_combo.currentData(), 'caption_event_person')
    dlg2.event_edit.setText('')
    dlg2._on_accept()
    check('empty event is refused', dlg2.result() == 0)

    other = dlg2.scheme_combo.findData('text_seq')
    dlg2.scheme_combo.setCurrentIndex(other)
    check('event field hidden for other schemes', dlg2.event_edit.isHidden())
finally:
    for k, v in saved.items():
        if v is None:
            s.remove(k)
        else:
            s.setValue(k, v)
    s.sync()

print(f'test_eventperson_0196: {PASSED} passed, {len(FAILED)} failed')
sys.exit(1 if FAILED else 0)
