#!/usr/bin/env python3
"""0.18.34: the fixes from the two source reviews of October 2026.

  1. a Bearer retry sends the file again, not an empty body
  2. the gallery edit carries timestamps and survives an edit conflict
  3. an 'exists' warning without Success is an error
  4. duplicate claims are sent once; the value helper
  5. categories in any case; the page builder in sdc.py
  6. rendered upload copies are deleted after their upload
  7. the folder export: no overwrite on the fallback, no half files
  8. the Windows eject command quotes the volume
  9. crop + annotations: same pixels as painting the full frame
 10. the closing summary is translated and says how the run ended

Run headless:  QT_QPA_PLATFORM=offscreen python3 test_qk_01834.py
"""
import json
import logging
import os
import sys
import tempfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import requests                                            # noqa: E402
from PyQt5.QtWidgets import QApplication                   # noqa: E402
from PyQt5.QtCore import QTimer, QEventLoop                # noqa: E402
from PyQt5.QtGui import QPixmap, QColor                    # noqa: E402

app = QApplication.instance() or QApplication([])

from PIL import Image                                      # noqa: E402
from cammello import sdc, edits, camera, i18n              # noqa: E402
from cammello.api import MediaWikiApi, EditConflict        # noqa: E402
from cammello.workers import UploadWorker                  # noqa: E402
from cammello import mw_culling                            # noqa: E402
from cammello.culling_view import CullImageView            # noqa: E402

fails = []
log = logging.getLogger('test_qk')
log.addHandler(logging.NullHandler())
log.propagate = False


def check(what, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + what, '' if ok else detail)
    if not ok:
        fails.append(what)


class Resp:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._payload = payload
        self.text = '' if payload is None else json.dumps(payload)
        self.content = self.text.encode()

    def json(self):
        if self._payload is None:
            raise ValueError('no JSON')
        return self._payload


tmp = tempfile.mkdtemp()

# ── 1. Bearer retry ─────────────────────────────────────────────────────
seen = []


def fake_request(method, url, **kw):
    body = requests.Request(
        method, url, data=kw.get('data'), files=kw.get('files'),
        headers=kw.get('headers')).prepare().body or b''
    seen.append(((kw.get('headers') or {}).get('Authorization'),
                 b'PAYLOAD' * 500 in body))
    if len(seen) == 1:
        return Resp(401, {})
    return Resp(200, {'upload': {'result': 'Success'}})


api = MediaWikiApi('https://commons.wikimedia.org/w/api.php', '', '',
                   logger=log, bearer_token='old',
                   bearer_refresher=lambda: 'new')
api.session.request = fake_request
api.get_csrf_token = lambda: 'tok'
pic = os.path.join(tmp, 'p.jpg')
with open(pic, 'wb') as fh:
    fh.write(b'PAYLOAD' * 500)
api.upload('Test.jpg', pic, 'text', 'c')
check('the expired token gives one retry', len(seen) == 2, str(seen))
check('the retry carries the new token',
      len(seen) == 2 and seen[1][0] == 'Bearer new', str(seen))
check('and the FILE again, not an empty body',
      len(seen) == 2 and seen[0][1] and seen[1][1], str(seen))


class Seekable:
    def __init__(self):
        self.pos = 9

    def seek(self, n):
        self.pos = n


a, b, c = Seekable(), Seekable(), Seekable()
MediaWikiApi._rewind_files({'f': ('n', a), 'g': b})
MediaWikiApi._rewind_files([('h', ('n', c, 'image/jpeg'))])
MediaWikiApi._rewind_files(None)
MediaWikiApi._rewind_files({'s': ('n', b'bytes')})
check('rewind handles dict, list, bare object and plain bytes',
      (a.pos, b.pos, c.pos) == (0, 0, 0))

# ── 2. Gallery ──────────────────────────────────────────────────────────


def bare_api():
    x = MediaWikiApi.__new__(MediaWikiApi)
    x.log = log
    x.api_url = 'https://commons.wikimedia.org/w/api.php'
    return x


def page_answer(text, ts='2026-11-01T10:00:00Z'):
    page = {'title': 'G'}
    if text is None:
        page['missing'] = True
    else:
        page['revisions'] = [{'timestamp': ts,
                              'slots': {'main': {'content': text}}}]
    return {'curtimestamp': '2026-11-01T10:05:00Z',
            'query': {'pages': [page]}}


g = bare_api()
g._request = lambda m, d, **kw: Resp(200, page_answer('<gallery>\n</gallery>'))
got = g.read_page('G')
check('read_page returns text and both timestamps',
      got == {'text': '<gallery>\n</gallery>',
              'base': '2026-11-01T10:00:00Z',
              'start': '2026-11-01T10:05:00Z'}, str(got))
g._request = lambda m, d, **kw: Resp(200, page_answer(None))
check('a missing page reads as None', g.read_page('G')['text'] is None)
for bad in (Resp(503), Resp(200, {'error': {'code': 'x', 'info': 'y'}}),
            Resp(200, {'query': {'pages': []}}),
            Resp(200, {'query': {'pages': [{'title': 'G',
                                            'revisions': []}]}})):
    g._request = lambda m, d, _b=bad, **kw: _b
    try:
        g.read_page('G')
        raised = False
    except Exception:
        raised = True
    check('an unusable answer raises instead of reading as "no page"',
          raised)

sent = []
g = bare_api()
g.get_csrf_token = lambda: 't'
g._request = lambda m, d, **kw: (sent.append(kw['data'])
                                 or Resp(200, {'edit': {'result': 'Success'}}))
g.set_page_content('G', 'x', 'c', base='B', start='S')
check('the edit carries base and start timestamp',
      sent[-1].get('basetimestamp') == 'B'
      and sent[-1].get('starttimestamp') == 'S'
      and 'createonly' not in sent[-1], str(sent[-1]))
g.set_page_content('G', 'x', 'c', start='S', create=True)
check('a new page is created with createonly',
      sent[-1].get('createonly') == '1'
      and 'basetimestamp' not in sent[-1], str(sent[-1]))
g.set_page_content('G', 'x', 'c')
check('without timestamps the old call still works',
      'basetimestamp' not in sent[-1] and 'starttimestamp' not in sent[-1])
for code in ('editconflict', 'articleexists', 'pagedeleted'):
    g._request = lambda m, d, _c=code, **kw: Resp(
        200, {'error': {'code': _c, 'info': 'i'}})
    try:
        g.set_page_content('G', 'x', 'c', base='B', start='S')
        kind = None
    except EditConflict:
        kind = 'conflict'
    except Exception:
        kind = 'other'
    check(f'{code} is reported as an edit conflict', kind == 'conflict')

# a colleague adds a file between our read and our write
state = {'text': '<gallery>\nFile:Old.jpg\n</gallery>', 'reads': 0,
         'writes': []}
g = bare_api()


def read_page(title):
    state['reads'] += 1
    return {'text': state['text'], 'base': f"T{state['reads']}",
            'start': 'S'}


def write_page(title, content, comment, base=None, start=None,
               create=False):
    if state['reads'] == 1:
        state['text'] = '<gallery>\nFile:Old.jpg\nFile:Colleague.jpg\n</gallery>'
        raise EditConflict('[editconflict] x')
    state['writes'].append((content, base, create))


g.read_page, g.set_page_content = read_page, write_page
g.update_gallery('G', [('Mine.jpg', 'Me at the fair')])
check('after a conflict the page is read again', state['reads'] == 2)
out = state['writes'][0][0] if state['writes'] else ''
check('the colleague\'s entry survives',
      'File:Colleague.jpg' in out and 'File:Old.jpg' in out, out)
check('and ours is added once', out.count('File:Mine.jpg') == 1, out)
check('written against the SECOND read',
      state['writes'] and state['writes'][0][1] == 'T2')

g = bare_api()
g.read_page = lambda t: {'text': None, 'base': '', 'start': 'S'}
calls = []


def always_conflict(*a, **kw):
    calls.append(kw)
    raise EditConflict('[editconflict] x')


g.set_page_content = always_conflict
try:
    g.update_gallery('G', [('Mine.jpg', '')])
    msg = ''
except Exception as e:
    msg = str(e)
check('three conflicts in a row give up with a clear message',
      len(calls) == 3 and 'by hand' in msg, msg)
check('a page that does not exist is created, not overwritten',
      calls and calls[0].get('create') is True)

written = {}
g = bare_api()
g.read_page = lambda t: {'text': None, 'base': '', 'start': 'S'}
g.set_page_content = lambda t, c, cm, **kw: written.update(content=c)
g.update_gallery('G', [('C.jpg', 'Evil</gallery>[[Category:X]] name')])
check('a caption cannot close the gallery',
      written['content'].count('</gallery>') == 1, written['content'])

# ── 3. 'exists' without Success ─────────────────────────────────────────
x = bare_api()
x.get_csrf_token = lambda: 't'
x._request = lambda m, d, **kw: Resp(200, {'upload': {
    'result': 'Warning', 'warnings': {'exists': 'Test.jpg'}}})
try:
    res = x.upload('Test.jpg', pic, 't', 'c', ignore_warnings=True)
    err = ''
except Exception as e:
    res, err = None, str(e)
check('"exists" without Success is not reported as uploaded',
      res is None and 'exists' in err, f'{res!r} {err!r}')
x._request = lambda m, d, **kw: Resp(200, {'upload': {
    'result': 'Success', 'warnings': {'exists': 'Test.jpg'}}})
check('Success with a warning attached is still a success',
      x.upload('Test.jpg', pic, 't', 'c', ignore_warnings=True) is True)

# ── 4. claims ───────────────────────────────────────────────────────────
cap = {}
x = bare_api()
x.get_csrf_token = lambda: 't'
x._request = lambda m, d, **kw: (cap.update(kw['data']) or Resp(200, {}))
x.set_structured_data(5, {}, [
    ('P180', 'Q1'), ('P180', 'q1'), ('P170', 'Q1'), ('P180', 'Q2'),
    ('P180', ' Q1 '), ('P1163', ('string', 'image/jpeg')),
    ('P1163', ('string', 'image/jpeg')), ('P180', 'nonsense'),
    ('P1', ('what', 1))])
claims = json.loads(cap['data'])['claims']
ids = [(c['mainsnak']['property'],
        c['mainsnak']['datavalue']['value']
        if isinstance(c['mainsnak']['datavalue']['value'], str)
        else c['mainsnak']['datavalue']['value']['id']) for c in claims]
check('the same claim is sent once, different ones stay',
      ids == [('P180', 'Q1'), ('P170', 'Q1'), ('P180', 'Q2'),
              ('P1163', 'image/jpeg')], str(ids))
dv = MediaWikiApi._datavalue
check('a QID is normalized',
      dv('q42')['value'] == {'entity-type': 'item', 'numeric-id': 42,
                             'id': 'Q42'})
check('quantity: signed string, unit URI or "1"',
      dv(('quantity', 400, None))['value'] == {'amount': '+400', 'unit': '1'}
      and dv(('quantity', 0.004, 'Q11574'))['value']['unit']
      == 'http://www.wikidata.org/entity/Q11574')
check('time has day precision',
      dv(('time', '2026-02-14'))['value']['time'] == '+2026-02-14T00:00:00Z'
      and dv(('time', '2026-02-14'))['value']['precision'] == 11)
check('coordinates and monolingual text',
      dv(('coord', 48.1, 8.2))['value']['latitude'] == 48.1
      and dv(('monolingual', 'Alt', 'de'))['value']
      == {'text': 'Alt', 'language': 'de'})
check('junk gives None', dv('x') is None and dv(None) is None
      and dv(('unknown', 1)) is None and dv('') is None)

# ── 5. categories and the page builder ──────────────────────────────────
cats, rest = sdc.collect_categories(
    '{{en|1=A}}\n[[Category:One]]\n[[category:two]]\n[[Category:One]]\n'
    '[[ Category : Three ]]\n[[Category: Spaced]]\ntail')
check('categories in any case are collected once, in order',
      cats == ['[[Category:One]]', '[[Category:two]]', '[[Category:Three]]',
               '[[Category: Spaced]]'], str(cats))
check('and leave the description', rest == '{{en|1=A}}\ntail', repr(rest))
check('no category, nothing changes',
      sdc.collect_categories('plain') == ([], 'plain')
      and sdc.collect_categories('') == ([], ''))
page = sdc.build_photo_wikitext(
    {'date': '2026-02-14', 'author': 'Me', 'source': '{{own}}',
     'other_fields': '{{Credit line|a}}'},
    '{{en|1=A}}', ['[[Category:One]]'], '{{Do not crop}}',
    '{{Cc-by-sa-4.0}}', (48.1, 8.2), (48.3, 8.4))
check('the photo page, byte for byte', page == (
    '== {{int:filedesc}} ==\n{{Information\n|description={{en|1=A}}\n'
    '|date=2026-02-14\n|author=Me\n|source={{own}}\n'
    '|other fields={{Credit line|a}}\n}}\n'
    '{{Location dec|48.100000|8.200000}}\n'
    '{{Object location dec|48.300000|8.400000}}\n'
    '{{Do not crop}}\n== {{int:license-header}} ==\n{{Cc-by-sa-4.0}}\n'
    '[[Category:One]]'), repr(page))
check('an empty page is just the heading and the template',
      sdc.build_photo_wikitext({}, '', [])
      == '== {{int:filedesc}} ==\n{{Information\n|description=\n}}')

# ── 6. the worker: copies deleted, summary translated ───────────────────


class FakeApi:
    timeout = 5

    def __init__(self):
        self.log = log
        self.sent = {}

    def upload(self, filename, filepath, wikitext, comment,
               ignore_warnings=False):
        self.sent[filename] = (filepath, os.path.exists(filepath), wikitext)

    def clear_token(self):
        pass

    def get_page_id(self, filename):
        return None

    def update_gallery(self, page, entries):
        pass


def run_worker(rows, edits_store=None):
    fake = FakeApi()
    w = UploadWorker(fake, rows, '', False)
    if edits_store is not None:
        w.edits_store = edits_store
    summary = {}
    loop = QEventLoop()
    w.finished.connect(lambda s: (summary.update(s=s), loop.quit()))
    QTimer.singleShot(20000, loop.quit)
    w.start()
    loop.exec_()
    w.wait(3000)
    return fake, w, summary.get('s', '')


src = os.path.join(tmp, 'shot.jpg')
Image.new('RGB', (400, 300), (10, 120, 200)).save(src, quality=92)
plain = os.path.join(tmp, 'plain.jpg')
Image.new('RGB', (40, 30), (1, 2, 3)).save(plain)
store = {}
edits.set_crop(store, src, (0.1, 0.1, 0.5, 0.5))
row = {'filepath': src, 'target_name': 'Shot.jpg', 'source_name': 'shot.jpg',
       'description_all': '{{en|1=A}}\n[[category:lower]]'}
row2 = dict(row, filepath=plain, target_name='Plain.jpg',
            source_name='plain.jpg')
fake, w, summary = run_worker([row, row2], store)
sent_path, existed, wikitext = fake.sent.get('Shot.jpg', ('', False, ''))
check('the edited file went up as a rendered copy',
      sent_path and sent_path != src and existed, sent_path)
check('the copy is gone right after its upload',
      bool(sent_path) and not os.path.exists(sent_path))
check('the originals are untouched',
      os.path.exists(src) and os.path.exists(plain))
check('the unedited file went up as itself',
      fake.sent.get('Plain.jpg', ('',))[0] == plain)
check('the lower-case category sits with the categories',
      '[[Category:lower]]' in wikitext
      and '[[category:lower]]' not in wikitext
      and wikitext.index('[[Category:lower]]') > wikitext.index('}}'),
      wikitext)
check('the English summary is unchanged',
      summary == 'Done: 2/2 file(s) uploaded.', summary)
check('the worker says it was not cancelled', w.was_cancelled is False)
for key in ('Done: {ok}/{total} file(s) uploaded.',
            'Cancelled: {ok}/{total} file(s) uploaded, {skipped} not started.',
            'Upload complete', 'Upload cancelled', 'Details in the Log tab.',
            '{n} of them without structured data (see the Log tab).'):
    entry = i18n.TRANSLATIONS.get(key, {})
    check(f'translated in four languages: {key[:32]}',
          all(entry.get(lang) for lang in ('de', 'es', 'fr', 'it')))

fake = FakeApi()
w = UploadWorker(fake, [row2, dict(row2, target_name='Plain2.jpg')], '',
                 False)
w.cancel()
summary = {}
loop = QEventLoop()
w.finished.connect(lambda s: (summary.update(s=s), loop.quit()))
QTimer.singleShot(20000, loop.quit)
w.start()
loop.exec_()
w.wait(3000)
check('a cancelled run says so without anyone reading the text',
      w.was_cancelled is True and fake.sent == {}, summary.get('s', ''))

# ── 7. folder export ────────────────────────────────────────────────────
dest = os.path.join(tmp, 'out')
os.makedirs(dest)
with open(os.path.join(dest, 'shot.jpg'), 'wb') as fh:
    fh.write(b'PRECIOUS')
real_render = edits.render_edited
edits.render_edited = lambda *a, **kw: None          # the render fails
try:
    fw = mw_culling._FolderCopyWorker(
        [src], dest, log, move=False,
        edit_map={src: {'crop': [0.1, 0.1, 0.5, 0.5]}})
    fw.run()
finally:
    edits.render_edited = real_render
with open(os.path.join(dest, 'shot.jpg'), 'rb') as fh:
    kept = fh.read()
check('a failed render does not overwrite a file of the original name',
      kept == b'PRECIOUS', repr(kept[:20]))

dest2 = os.path.join(tmp, 'out2')
os.makedirs(dest2)
fw = mw_culling._FolderCopyWorker(
    [src, plain], dest2, log, move=False,
    edit_map={src: {'crop': [0.1, 0.1, 0.5, 0.5]}})
fw.run()
names = sorted(os.listdir(dest2))
check('the export still writes the edited and the plain copy',
      names == ['plain.jpg', 'shot_edit.jpg'], str(names))
check('no .part file is left behind',
      not any(n.endswith('.part') for n in names))
check('the rendered copy is a real picture',
      Image.open(os.path.join(dest2, 'shot_edit.jpg')).size == (200, 150))

real_copy2 = mw_culling.shutil.copy2


def broken_copy(a, b):
    with open(b, 'wb') as fh:
        fh.write(b'half')
    raise OSError('disk full')


dest3 = os.path.join(tmp, 'out3')
os.makedirs(dest3)
mw_culling.shutil.copy2 = broken_copy
try:
    fw = mw_culling._FolderCopyWorker([plain], dest3, log, move=False)
    fw.run()
finally:
    mw_culling.shutil.copy2 = real_copy2
check('a copy cut short leaves nothing behind', os.listdir(dest3) == [],
      str(os.listdir(dest3)))

bad = os.path.join(tmp, 'never.jpg')


class Boom:
    def save(self, *a, **kw):
        with open(a[0], 'wb') as fh:
            fh.write(b'half')
        raise OSError('disk full')


try:
    edits._save_atomic(Boom(), bad, 'JPEG', {})
    raised = False
except OSError:
    raised = True
check('a render cut short raises and leaves neither file nor .part',
      raised and not os.path.exists(bad)
      and not os.path.exists(bad + '.part'))

# ── 8. eject ────────────────────────────────────────────────────────────
real_platform = camera.sys.platform
camera.sys.platform = 'win32'
try:
    cmd = camera.eject_command("\\\\server\\it's")
    cmd_e = camera.eject_command('E:\\')
finally:
    camera.sys.platform = real_platform
check('a quote in the volume name is doubled for PowerShell',
      "it''s" in cmd[-1] and "it's'" not in cmd[-1].replace("it''s", ''),
      cmd[-1])
check('a plain drive letter is unchanged', "ParseName('E:')" in cmd_e[-1],
      cmd_e[-1])

# ── 9. crop + annotations: same pixels ──────────────────────────────────
from cammello.culling_view import paint_notes              # noqa: E402
from PyQt5.QtGui import QPainter                           # noqa: E402
from PyQt5.QtCore import QRect                             # noqa: E402

full = QPixmap(800, 600)
full.fill(QColor(30, 30, 30))
notes = [{'t': 'arrow', 'p': [0.1, 0.1, 0.7, 0.6], 'c': 'red', 'w': 0.01},
         {'t': 'ellipse', 'p': [0.3, 0.3, 0.9, 0.9], 'c': 'neon_green'},
         {'t': 'mark', 'p': [0.2, 0.5, 0.6, 0.7], 'c': 'neon_yellow'}]
crop = (0.25, 0.2, 0.5, 0.6)
view = CullImageView()
view.resize(640, 480)
view._full_pixmap = full
view._notes = notes
view._crop_display = crop
view._apply_crop_display(False)
got = view._item.pixmap().toImage()
ref = full.copy()
p = QPainter(ref)
paint_notes(p, notes, 800, 600)
p.end()
want = ref.copy(QRect(200, 120, 400, 360)).toImage()
same = got.size() == want.size() and all(
    got.pixel(x, y) == want.pixel(x, y)
    for x in range(0, got.width(), 3) for y in range(0, got.height(), 3))
check('cut first, then painted: the same pixels as before', same,
      f'{got.size()} {want.size()}')
check('the full frame itself is not painted on',
      full.toImage().pixel(400, 300) == QColor(30, 30, 30).rgb())
view._crop_display = None
view._apply_crop_display(False)
check('without a crop the whole annotated frame is shown',
      view._item.pixmap().toImage().pixel(120, 100)
      == ref.toImage().pixel(120, 100)
      and view._item.pixmap().size() == full.size())

print()
print('FAILURES:', ', '.join(fails) if fails else 'none')
sys.exit(1 if fails else 0)
