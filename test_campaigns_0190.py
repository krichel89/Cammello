"""Campaigns (0.19.0): shipped campaign files are copied ONCE into workflows.d
(never overwritten, a deleted one stays deleted), sorted newest first, and the
dropdown shows the standard workflows, a separator, then the campaigns.

HOME is redirected, so no real ~/Cammello is touched.
Run headless:  QT_QPA_PLATFORM=offscreen python3 test_campaigns_0190.py
"""
import datetime
import os
import sys
import tempfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
_HOME = tempfile.mkdtemp()
os.environ['HOME'] = _HOME
os.environ['USERPROFILE'] = _HOME          # Windows
os.environ.pop('CAMMELLO_WORKFLOWS', None)
os.environ.pop('CAMMELLO_NO_CAMPAIGNS', None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt5.QtWidgets import QApplication, QMessageBox

import Cammello
from cammello import workflow_config as wc
from cammello import workflows, main_window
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


def body(key, name, date=None, extra=''):
    d = f'date = {date}\n' if date is not None else ''
    return (f'[[workflow]]\nkey = "{key}"\nname = "{name}"\n{d}{extra}\n'
            f'  [workflow.set]\n  categories = "{name}"\n')


def put(folder, name, text):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), 'w', encoding='utf-8') as fh:
        fh.write(text)


# ── 1. the shipped files ────────────────────────────────────────────────
shipped = wc.bundled_campaigns_dir()
names = sorted(n for n in os.listdir(shipped) if n.endswith('.cammello'))
check('campaign files ship with the app', len(names) >= 2, str(names))
for n in names:
    e, notes, err = wc.inspect_file(os.path.join(shipped, n))
    check(f'{n}: valid, dated, no warnings',
          err is None and e and e[0]['date'] and not notes, f'{err} {notes}')

# ── 2. seeding: once, never overwrite, deleted stays deleted ────────────
src = tempfile.mkdtemp()
dest = os.path.join(tempfile.mkdtemp(), 'workflows.d')
put(src, 'A.cammello', body('a', 'A', '"2026-01"'))
put(src, 'B.cammello', body('b', 'B', '"2026-02"'))
put(src, 'note.txt', 'not a campaign')
check('first start copies the campaign files',
      wc.seed_campaigns(src, dest) == ['A.cammello', 'B.cammello'])
check('only .cammello files are copied',
      sorted(os.listdir(dest)) == ['A.cammello', 'B.cammello',
                                   'campaigns_seen.txt'])
check('no half-written leftovers',
      not [n for n in os.listdir(dest) if n.endswith('.part')])
check('second start copies nothing', wc.seed_campaigns(src, dest) == [])
with open(os.path.join(dest, 'A.cammello'), 'a', encoding='utf-8') as fh:
    fh.write('# my own edit\n')
put(src, 'A.cammello', body('a', 'A new', '"2026-01"'))   # shipped file changes
wc.seed_campaigns(src, dest)
check('an edited file is never overwritten',
      '# my own edit' in open(os.path.join(dest, 'A.cammello'),
                              encoding='utf-8').read())
os.remove(os.path.join(dest, 'B.cammello'))
check('a deleted file does not come back',
      wc.seed_campaigns(src, dest) == []
      and not os.path.exists(os.path.join(dest, 'B.cammello')))
put(src, 'C.cammello', body('c', 'C', '"2026-03"'))
check('a campaign shipped later is copied',
      wc.seed_campaigns(src, dest) == ['C.cammello'])
check('the record lists every name ever copied',
      open(os.path.join(dest, 'campaigns_seen.txt'),
           encoding='utf-8').read().split() ==
      ['A.cammello', 'B.cammello', 'C.cammello'])
# a file the user already had (same name) is kept and recorded
dest2 = os.path.join(tempfile.mkdtemp(), 'workflows.d')
put(dest2, 'A.cammello', 'mine = 1\n')
wc.seed_campaigns(src, dest2)
check('an existing file of that name is left alone',
      open(os.path.join(dest2, 'A.cammello'), encoding='utf-8').read()
      == 'mine = 1\n')
check('a missing source folder is harmless',
      wc.seed_campaigns(os.path.join(src, 'nope'), dest) == [])

# ── 3. order: newest first, undated last ────────────────────────────────
folder = os.path.join(tempfile.mkdtemp(), 'workflows.d')
put(folder, 'a_old.cammello', body('old', 'Old', '"2025-03"'))
put(folder, 'b_none.cammello', body('none', 'Undated'))
put(folder, 'c_new.cammello', body('new', 'New', '"2026-11-24"'))
put(folder, 'd_year.cammello', body('year', 'Year only', '"2026"'))
put(folder, 'e_toml.cammello', body('toml', 'Toml date', '2026-05-01'))
put(folder, 'f_bad.cammello', body('bad', 'Bad date', '"next spring"'))
orig_extras = wc.extras_dir
wc.extras_dir = lambda: folder
entries = []
warnings = []
wc._load_extras(entries, warnings)
wc.extras_dir = orig_extras
check('newest first, undated last (ties by file name)',
      [w['key'] for w in entries]
      == ['new', 'toml', 'year', 'old', 'none', 'bad'],
      str([w['key'] for w in entries]))
check('they are marked as campaigns', all(w.get('campaign') for w in entries))
check('a bad date is a warning, not a failure',
      any('date ignored' in w for w in warnings), str(warnings))
check('a TOML date is accepted',
      [w['date'] for w in entries if w['key'] == 'toml'] == ['2026-05-01'])
check('an impossible date is refused',
      wc._clean_date('2026-02-30', 'x', []) is None
      and wc._clean_date(datetime.date(2026, 2, 3), 'x', []) == '2026-02-03')

# ── 4. load() in the real user folder seeds, standard workflows first ───
keys = [w['key'] for w in wc.load()]
std = [w['key'] for w in wc.BUILTIN]
check('standard workflows come first, in their order',
      keys[:len(std)] == std, str(keys))
check('then the campaigns, newest first',
      keys[len(std):] == ['dakar-biennale-2026',
                          'frankfurter-buchmesse-2026'], str(keys))
check('the campaigns were copied to workflows.d', sorted(
    n for n in os.listdir(wc.extras_dir()) if n.endswith('.cammello'))
    == names)
os.remove(os.path.join(wc.extras_dir(), 'Dakar_Biennale_2026.cammello'))
check('a deleted campaign is gone after a reload ...',
      'dakar-biennale-2026' not in [w['key'] for w in wc.reload()])
wc._cache = None
check('... and after a restart', 'dakar-biennale-2026' not in
      [w['key'] for w in wc.load()])
# put it back by hand for the window test
import shutil
shutil.copy(os.path.join(shipped, 'Dakar_Biennale_2026.cammello'),
            wc.extras_dir())
wc.reload()

# ── 5. the window ───────────────────────────────────────────────────────
w = Cammello.MainWindow(logger, emitter, gui_handler, log_path)
cb = w.workflow_combo
data = [cb.itemData(i) for i in range(cb.count())]
check('dropdown: standard, ONE separator, campaigns',
      data == std + [None, 'dakar-biennale-2026',
                     'frankfurter-buchmesse-2026'], str(data))
sep = std.__len__()
check('the separator is a real separator',
      cb.itemData(sep, 0x0100 + 33) == 'separator'
      or cb.itemText(sep) == '', cb.itemText(sep))
w._rebuild_workflow_combo(wanted='dakar-biennale-2026')
data = [cb.itemData(i) for i in range(cb.count())]
check('a rebuild keeps exactly one separator and the selection',
      data.count(None) == 1 and cb.currentData() == 'dakar-biennale-2026')
cb.setCurrentIndex(cb.findData('frankfurter-buchmesse-2026'))
check('picking a campaign applies it',
      w.base_struct.created_during.text() == 'Q141663636'
      and w.base_struct.categories.text() == 'Frankfurter Buchmesse 2026')
cb.setCurrentIndex(cb.findData(std[0]))
check('back to a standard workflow', w.current_workflow() == std[0])

# no campaigns -> no dangling separator
for n in list(os.listdir(wc.extras_dir())):
    if n.endswith('.cammello'):
        os.remove(os.path.join(wc.extras_dir(), n))
w._reload_workflows()
check('without campaigns there is no separator',
      None not in [cb.itemData(i) for i in range(cb.count())]
      and cb.count() == len(std))

# the menu entry opens the folder
opened = []
main_window.QDesktopServices.openUrl = staticmethod(
    lambda url: opened.append(url.toLocalFile()))
acts = [a for a in w.findChildren(type(w.menuBar().actions()[0]))
        if 'campaigns folder' in a.text().lower()]
check('menu: "Open campaigns folder" exists', len(acts) == 1)
w._open_campaigns_folder()
check('it opens workflows.d', opened == [wc.extras_dir()], str(opened))
w.close()

print()
print('FAILURES:', fails or 'none')
sys.exit(1 if fails else 0)
