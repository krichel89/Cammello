"""Against clutter (0.19.1): campaigns older than a year that were never
picked drop out of the dropdown; "Older campaigns..." reaches them; picked
ones come first.

HOME is redirected, CAMMELLO_WORKFLOWS isolates the folder.
Run headless:  QT_QPA_PLATFORM=offscreen python3 test_clutter_0191.py
"""
import datetime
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

from PyQt5.QtWidgets import QApplication, QInputDialog, QMessageBox

import Cammello
from cammello import main_window, workflows
from cammello import workflow_config as wc
from cammello.logging_setup import setup_logging

app = QApplication(sys.argv)
logger, emitter, gui_handler, log_path = setup_logging()
fails = []


def check(name, cond, detail=''):
    if cond:
        print('PASS', name, detail)
    else:
        print('FAIL', name, detail)
        fails.append(name)


QMessageBox.warning = staticmethod(lambda *a, **k: None)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)

TODAY = datetime.date(2026, 11, 28)


def camp(key, date):
    return {'key': key, 'label': key.title(), 'date': date, 'campaign': True,
            'hide': [], 'show': [], 'preset': {}, 'set': {}, 'example': {},
            'statements': {}}


std = {'key': 'portraits', 'label': 'P', 'date': None, 'hide': [], 'show': [],
       'preset': {}, 'set': {}, 'example': {}, 'statements': {}}
entries = [std,
           camp('new', '2026-11-01'), camp('mid', '2026-01-10'),
           camp('edge', '2025-11-28'),         # exactly one year: still shown
           camp('old', '2025-03-01'), camp('older', '2024-06-01'),
           camp('undated', None)]

# ── 1. the rule ─────────────────────────────────────────────────────────
s, c, h = wc.dropdown_layout(entries, usage={}, today=TODAY)
check('standard workflows are untouched', [w['key'] for w in s] == ['portraits'])
check('hidden: older than a year and never used',
      [w['key'] for w in h] == ['old', 'older'], str([w['key'] for w in h]))
check('a campaign of exactly a year is still shown',
      'edge' in [w['key'] for w in c])
check('an undated campaign never expires', 'undated' in [w['key'] for w in c])
check('shown ones keep the order they came in (newest first)',
      [w['key'] for w in c] == ['new', 'mid', 'edge', 'undated'])

s, c, h = wc.dropdown_layout(
    entries, usage={'older': '2026-05-01', 'mid': '2026-09-01'}, today=TODAY)
check('a used old campaign is shown, ABOVE the unused ones',
      [w['key'] for w in c][:2] == ['mid', 'older'], str([w['key'] for w in c]))
check('the most recently used is first',
      [w['key'] for w in c][0] == 'mid')
check('only the unused old one stays hidden', [w['key'] for w in h] == ['old'])
s, c, h = wc.dropdown_layout(entries, usage={}, today=TODAY, keep={'old'})
check('the current selection is never hidden',
      'old' in [w['key'] for w in c] and 'old' not in [w['key'] for w in h])

# ── 2. usage file ───────────────────────────────────────────────────────
folder = os.path.dirname(wc.path())
os.makedirs(os.path.join(folder, 'workflows.d'), exist_ok=True)
with open(os.path.join(folder, 'workflows.toml'), 'w', encoding='utf-8') as fh:
    fh.write('[[workflow]]\nkey = "portraits"\nname = "Portraits"\n')
for key, date in (('c-new', '2026-10'), ('c-old', '2025-01'),
                  ('c-older', '2024-05')):
    with open(os.path.join(folder, 'workflows.d', f'{key}.cammello'), 'w',
              encoding='utf-8') as fh:
        fh.write(f'[[workflow]]\nkey = "{key}"\nname = "{key}"\n'
                 f'date = "{date}"\n  [workflow.set]\n  categories = "{key}"\n')
wc.reload()
check('no usage file yet: nothing used', wc.load_usage() == {})
check('a standard workflow is not recorded', workflows.mark_used('portraits')
      is False and wc.load_usage() == {})
check('an unknown key is not recorded', workflows.mark_used('nope') is False)
check('a campaign is recorded', workflows.mark_used('c-old') is True)
today = datetime.date.today().isoformat()
check('with today as the date', wc.load_usage() == {'c-old': today},
      str(wc.load_usage()))
check('the same day twice writes nothing more',
      workflows.mark_used('c-old') is False)
check('the file sits beside workflows.toml',
      wc.usage_path() == os.path.join(folder, 'workflow_usage.json'))
check('no half-written leftovers',
      not os.path.exists(wc.usage_path() + '.part'))
open(wc.usage_path(), 'w').write('{broken')
check('a damaged usage file is "nothing used"', wc.load_usage() == {})
open(wc.usage_path(), 'w').write(json.dumps({'a': 5, 'b': 'x', 'c': '2026-01-02'}))
check('wrong values are dropped', wc.load_usage() == {'c': '2026-01-02'})
os.remove(wc.usage_path())

# ── 3. the window (real clock: dates relative to today) ─────────────────
this_year = datetime.date.today().year
# rewrite two files relative to the real today so the test does not age
for key, delta in (('c-new', 30), ('c-old', 500), ('c-older', 900)):
    d = (datetime.date.today() - datetime.timedelta(days=delta)).isoformat()
    with open(os.path.join(folder, 'workflows.d', f'{key}.cammello'), 'w',
              encoding='utf-8') as fh:
        fh.write(f'[[workflow]]\nkey = "{key}"\nname = "{key}"\n'
                 f'date = "{d}"\n  [workflow.set]\n  categories = "{key}"\n')
wc.reload()
w = Cammello.MainWindow(logger, emitter, gui_handler, log_path)
cb = w.workflow_combo
data = [cb.itemData(i) for i in range(cb.count())]
check('dropdown: standard, separator, the young campaign, "Older campaigns..."',
      data == ['portraits', None, 'c-new', workflows.OLDER_KEY], str(data))
check('the last entry is labelled', cb.itemText(cb.count() - 1)
      == 'Older campaigns…')

# picking the "Older campaigns..." entry is not a workflow: selection returns
cb.setCurrentIndex(cb.findData('c-new'))
cb.setCurrentIndex(cb.findData(workflows.OLDER_KEY))
check('the entry bounces back to the previous workflow',
      cb.currentData() == 'c-new' and w.current_workflow() == 'c-new')
check('and the saved workflow is still the real one',
      str(w.settings.value('workflow')) == 'c-new')

# the dialog
seen = {}


def fake_getitem(parent, title, label, items, current, editable):
    seen['items'] = list(items)
    seen['title'] = title
    return items[0], True


QInputDialog.getItem = staticmethod(fake_getitem)
w._choose_older_campaign()
check('the dialog lists the hidden ones, newest first, with the month',
      len(seen['items']) == 2 and seen['items'][0].startswith('c-old')
      and seen['items'][1].startswith('c-older'), str(seen))
check('the chosen one is recorded as used', 'c-old' in wc.load_usage())
data = [cb.itemData(i) for i in range(cb.count())]
# c-new was picked earlier in this test, today as well: a tie in the usage
# day is broken by the campaign's own date (newer first).
check('it is in the dropdown now and selected',
      data == ['portraits', None, 'c-new', 'c-old', workflows.OLDER_KEY]
      and cb.currentData() == 'c-old', str(data))
check('and its fields were applied',
      w.base_struct.categories.text() == 'c-old')

QInputDialog.getItem = staticmethod(lambda *a, **k: ('', False))
before = [cb.itemData(i) for i in range(cb.count())]
w._choose_older_campaign()
check('cancelling changes nothing',
      before == [cb.itemData(i) for i in range(cb.count())])

# a user pick is recorded
cb.setCurrentIndex(cb.findData('c-new'))
check('picking a campaign records it', 'c-new' in wc.load_usage())
check('a reload keeps the current selection', (w._reload_workflows(),
      cb.currentData())[1] == 'c-new')
data = [cb.itemData(i) for i in range(cb.count())]
# make the usage days differ: c-new picked long ago, c-old today
usage = wc.load_usage()
usage['c-new'] = '2020-01-01'
open(wc.usage_path(), 'w').write(json.dumps(usage))
w._reload_workflows()
data = [cb.itemData(i) for i in range(cb.count())]
check('used campaigns first: last picked on top',
      data[2:4] == ['c-old', 'c-new'], str(data))
w.close()

# 0.19.2: an OLD campaign somebody passed on, loaded from a file, stays
# visible (it counts as used) - it must not vanish the moment it is loaded.
passed = os.path.join(tempfile.mkdtemp(), 'Old_Festival.cammello')
d_old = (datetime.date.today() - datetime.timedelta(days=1000)).isoformat()
with open(passed, 'w', encoding='utf-8') as fh:
    fh.write(f'[[workflow]]\nkey = "passed-on"\nname = "Passed on"\n'
             f'date = "{d_old}"\n  [workflow.set]\n  categories = "Old"\n')
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
w4 = Cammello.MainWindow(logger, emitter, gui_handler, log_path)
w4._load_workflow_file(passed)
check('a loaded old campaign is in the dropdown and selected',
      w4.workflow_combo.findData('passed-on') >= 0
      and w4.current_workflow() == 'passed-on')
check('and recorded as used', 'passed-on' in wc.load_usage())
w4.close()
w5 = Cammello.MainWindow(logger, emitter, gui_handler, log_path)
check('after a restart it is still listed',
      w5.workflow_combo.findData('passed-on') >= 0)
w5.close()

# a saved selection that is old and was never "used" stays reachable
os.remove(wc.usage_path())
w2 = Cammello.MainWindow(logger, emitter, gui_handler, log_path)
w2.settings.setValue('workflow', 'c-older')
w2.close()
w3 = Cammello.MainWindow(logger, emitter, gui_handler, log_path)
check('a saved old campaign stays in the list after a restart',
      w3.workflow_combo.findData('c-older') >= 0
      and w3.current_workflow() == 'c-older')
check('and counts as used from then on', 'c-older' in wc.load_usage())
w3.settings.remove('workflow')
w3.close()

print()
print('FAILURES:', fails or 'none')
sys.exit(1 if fails else 0)
