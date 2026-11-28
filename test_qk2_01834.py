"""Second QK round for 0.18.34 (28.11.2026): every finding, by behaviour.

1  FTP sends a RAW with its sidecar, not the sidecar under the RAW name
2  IPTC sidecar writer escapes XML, reads it back unescaped, atomic
3  culling sidecar write is atomic and refuses non-UTF-8 files
4  element-form Rating/Label is replaced, never duplicated
5  transient HTTP errors are retried; a retried upload that was stored
   anyway counts as stored
6  chunked upload above the size limit
7  SFTP connects with a timeout and closes on failure; FTP closes too
8  IPTC writing runs through one batch with progress
9  export names are safe file names
10 Flickr: an HTML error page gives a readable error
11 User-Agent carries a contact
12 writing a GPS position removes the old position's other keys, and
   clearing GPS really deletes the keys
13 rich-text labels escape their data
14 title_changes knows every space the normalization knows
15 i18n has no duplicate keys
"""
import ast
import io
import os
import shutil
import sys
import tempfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtWidgets import QApplication, QLabel, QWidget
from PyQt5.QtGui import QPixmap

app = QApplication(sys.argv)

import pyexiv2

from cammello import api as api_mod
from cammello import culling, iptc, native_exec, native_ops, sdc
from cammello import ftp_workers, flickr, mw_oauth2, previews
from cammello.api import MediaWikiApi
from cammello.mw_iptc import MWIptcMixin
from cammello.mw_files import MWFilesMixin
from cammello.mw_culling import MWCullingMixin

fails = []


def check(name, cond, detail=''):
    print(('PASS' if cond else 'FAIL'), name, '' if cond else detail)
    if not cond:
        fails.append(name)


def toolkit_reads(path):
    """What the Adobe XMP Toolkit (via exiv2) reads from an .xmp file, or
    the exception it raises."""
    try:
        img = pyexiv2.Image(path)
        try:
            return img.read_xmp()
        finally:
            img.close()
    except Exception as e:                      # noqa: BLE001
        return e


tmp = tempfile.mkdtemp()
LR_SIDECAR = ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf='
              '"http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description '
              'rdf:about="" xmlns:crs="http://ns.adobe.com/camera-raw-settings'
              '/1.0/" crs:Exposure2012="+0.50"/></rdf:RDF></x:xmpmeta>')

# ── 1. FTP: RAW plus sidecar ────────────────────────────────────────────
src_dir = os.path.join(tmp, 'src')
exp_dir = os.path.join(tmp, 'exp')
os.makedirs(src_dir)
raw = os.path.join(src_dir, 'IMG_1.CR3')
with open(raw, 'wb') as f:
    f.write(b'RAWDATA' * 100)
with open(os.path.join(src_dir, 'IMG_1.xmp'), 'w', encoding='utf-8') as f:
    f.write(LR_SIDECAR)
jpg = os.path.join(src_dir, 'IMG_2.jpg')
QPixmap(64, 48).save(jpg, 'JPG', 90)


class FtpHost(QWidget):
    _iptc_write_batch = MWIptcMixin._iptc_write_batch
    _iptc_start_ftp_upload = MWIptcMixin._iptc_start_ftp_upload

    def __init__(self):
        super().__init__()
        self._iptc_store = {raw: {iptc.EVENT_KEY: 'Gala'},
                            jpg: {iptc.EVENT_KEY: 'Gala'}}
        self.sent = None
        self.logged = []

    def _ftp_credentials_ok(self):
        return True

    def _commercial_allowed_paths(self):
        return None

    def _iptc_write_targets(self, only_paths=None):
        return [(raw, os.path.join(exp_dir, 'Gala 1.CR3'), 'Gala 1.CR3'),
                (jpg, os.path.join(exp_dir, 'Gala 2.jpg'), 'Gala 2.jpg')]

    def _iptc_constants(self):
        return {}

    def _ftp_log(self, msg):
        self.logged.append(msg)

    def _ftp_start_upload(self, files):
        self.sent = files


host = FtpHost()
host._iptc_start_ftp_upload()
sent = dict((remote, local) for local, remote in (host.sent or []))
check('the RAW itself goes up under the RAW name',
      sent.get('Gala 1.CR3') == os.path.join(exp_dir, 'Gala 1.CR3')
      and open(sent['Gala 1.CR3'], 'rb').read().startswith(b'RAWDATA'),
      repr(host.sent))
check('its sidecar goes up next to it as .xmp',
      sent.get('Gala 1.xmp') == os.path.join(exp_dir, 'Gala 1.xmp'),
      repr(host.sent))
check('a JPEG goes up once, as before',
      sent.get('Gala 2.jpg') == os.path.join(exp_dir, 'Gala 2.jpg')
      and len(host.sent) == 3, repr(host.sent))
exported_sc = toolkit_reads(os.path.join(exp_dir, 'Gala 1.xmp'))
check('the exported sidecar carries the develop settings along',
      isinstance(exported_sc, dict)
      and exported_sc.get('Xmp.crs.Exposure2012') == '+0.50',
      repr(exported_sc))

# ── 2. IPTC sidecar: escaping, attribute-form event, atomic ─────────────
raw2 = os.path.join(src_dir, 'IMG_3.NEF')
sc2 = os.path.join(src_dir, 'IMG_3.xmp')
with open(raw2, 'wb') as f:
    f.write(b'x')
with open(sc2, 'w', encoding='utf-8') as f:
    f.write(LR_SIDECAR.replace(
        'crs:Exposure2012="+0.50"',
        'crs:Exposure2012="+0.50" xmlns:Iptc4xmpExt="http://iptc.org/std/'
        'Iptc4xmpExt/2008-02-29/" Iptc4xmpExt:Event="Old event"'))
names = 'Simon & Garfunkel; Tom <Tim> "T"'
iptc.write_iptc(raw2, {iptc.PERSON_KEY: names,
                       iptc.EVENT_KEY: 'Rock & Roll Night'})
parsed = toolkit_reads(sc2)
check('a sidecar with "&" and "<" stays readable for the XMP toolkit',
      isinstance(parsed, dict), repr(parsed))
check('develop settings survive',
      isinstance(parsed, dict)
      and parsed.get('Xmp.crs.Exposure2012') == '+0.50', repr(parsed))
check('the toolkit sees the names as typed',
      isinstance(parsed, dict) and parsed.get('Xmp.iptcExt.PersonInImage')
      == ['Simon & Garfunkel', 'Tom <Tim> "T"'], repr(parsed))
back = iptc.read_iptc(raw2)
check('Cammello reads the names back unescaped',
      back.get(iptc.PERSON_KEY) == 'Simon & Garfunkel; Tom <Tim> "T"',
      repr(back))
check('the event replaces the old attribute form (no duplicate)',
      back.get(iptc.EVENT_KEY) == 'Rock & Roll Night'
      and 'Old event' not in open(sc2, encoding='utf-8').read(),
      repr(back))

before = open(sc2, encoding='utf-8').read()
real_replace = os.replace


def boom(*_a, **_k):
    raise OSError(28, 'No space left on device')


culling.os.replace = boom
try:
    try:
        iptc.write_iptc(raw2, {iptc.EVENT_KEY: 'Other'})
        raised = False
    except OSError:
        raised = True
finally:
    culling.os.replace = real_replace
check('a failed IPTC sidecar write leaves the old sidecar complete',
      raised and open(sc2, encoding='utf-8').read() == before
      and not os.path.exists(sc2 + '.cammello-tmp'))

# ── 3. culling sidecar: atomic, UTF-8 only ──────────────────────────────
sc3 = os.path.join(tmp, 'IMG_4.xmp')
with open(sc3, 'w', encoding='utf-8') as f:
    f.write(LR_SIDECAR)
before = open(sc3, 'rb').read()
culling.os.replace = boom
try:
    try:
        culling._write_xmp_sidecar(sc3, 4, 'Rot')
        raised = False
    except OSError:
        raised = True
finally:
    culling.os.replace = real_replace
check('disk full: the rating write leaves the sidecar as it was',
      raised and open(sc3, 'rb').read() == before
      and not os.path.exists(sc3 + '.cammello-tmp'))
culling._write_xmp_sidecar(sc3, 4, 'Rot')
p3 = toolkit_reads(sc3)
check('a normal rating write still works and keeps the rest',
      isinstance(p3, dict) and p3.get('Xmp.xmp.Rating') == '4'
      and p3.get('Xmp.crs.Exposure2012') == '+0.50', repr(p3))

latin = os.path.join(tmp, 'IMG_5.xmp')
raw_bytes = LR_SIDECAR.replace('+0.50', '+0.50" crs:Note="Caf\xe9').encode(
    'latin-1')
with open(latin, 'wb') as f:
    f.write(raw_bytes)
try:
    culling._write_xmp_sidecar(latin, 3, None)
    refused = False
except ValueError:
    refused = True
check('a sidecar that is not UTF-8 is refused and left byte for byte',
      refused and open(latin, 'rb').read() == raw_bytes)

crlf = os.path.join(tmp, 'IMG_6.xmp')
with open(crlf, 'wb') as f:
    f.write(LR_SIDECAR.replace('><', '>\r\n<').encode('utf-8'))
culling._write_xmp_sidecar(crlf, 2, None)
check('line endings of the sidecar are kept',
      b'\r\n' in open(crlf, 'rb').read()
      and b'\r\r' not in open(crlf, 'rb').read())

# ── 4. element form ─────────────────────────────────────────────────────
elem = LR_SIDECAR.replace(
    'crs:Exposure2012="+0.50"/>',
    'xmlns:xmp="http://ns.adobe.com/xap/1.0/" crs:Exposure2012="+0.50">'
    '<xmp:Rating>2</xmp:Rating><xmp:Label>Blau</xmp:Label>'
    '</rdf:Description>')
sc4 = os.path.join(tmp, 'IMG_7.xmp')
with open(sc4, 'w', encoding='utf-8') as f:
    f.write(elem)
check('(the element form itself is valid)', isinstance(toolkit_reads(sc4),
                                                        dict))
culling._write_xmp_sidecar(sc4, 5, 'Rot')
p4 = toolkit_reads(sc4)
check('element-form rating and label are replaced, not duplicated',
      isinstance(p4, dict) and p4.get('Xmp.xmp.Rating') == '5'
      and p4.get('Xmp.xmp.Label') == 'Rot'
      and p4.get('Xmp.crs.Exposure2012') == '+0.50', repr(p4))
culling._write_xmp_sidecar(sc4, 3, 'Red & "Blue"')
p4 = toolkit_reads(sc4)
check('a label with "&" and quotes stays a valid packet',
      isinstance(p4, dict) and p4.get('Xmp.xmp.Label') == 'Red & "Blue"',
      repr(p4))
check('Cammello reads that label back as written',
      culling._read_rating_label_text(sc4) == ('3', 'Red & "Blue"'),
      repr(culling._read_rating_label_text(sc4)))
culling._write_xmp_sidecar(sc4, 3, r'x\1y')
check('a backslash in a label is written literally',
      culling._read_rating_label_text(sc4) == ('3', r'x\1y'))

# ── 5. retries ──────────────────────────────────────────────────────────


class R:
    def __init__(self, status, payload=None, headers=None):
        self.status_code = status
        self._payload = payload if payload is not None else {}
        self.headers = headers or {}
        self.text = str(self._payload)
        self.content = self.text.encode()

    def json(self):
        return self._payload


class Session:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []
        self.headers = {}

    def request(self, method, url, **kw):
        f = (kw.get('files') or {}).get('file')
        body = f[1].read() if f else None
        self.calls.append((method, kw.get('data') or kw.get('params'), body))
        a = self.answers.pop(0)
        return a(kw) if callable(a) else a


def make_api(answers):
    a = MediaWikiApi('https://example.org/w/api.php', 'u', 'p')
    a.session = Session(answers)
    a.slept = []
    a._sleep = a.slept.append
    a.csrf_token = 'tok'
    return a


a = make_api([R(503), R(502), R(200, {'ok': 1})])
r = a._request('GET', 'x', params={})
check('503 and 502 are retried, then the answer is used',
      r.status_code == 200 and a.slept == [3, 8] and a.last_retried)
a = make_api([R(429, headers={'Retry-After': '30'}), R(200)])
a._request('GET', 'x', params={})
check('a longer Retry-After wins', a.slept == [30], repr(a.slept))
a = make_api([R(503, headers={'Retry-After': '9999'}), R(200)])
a._request('GET', 'x', params={})
check('Retry-After is capped', a.slept == [api_mod.RETRY_AFTER_MAX])
a = make_api([R(503, headers={'Retry-After': 'Wed, 21 Oct 2026 07:28:00 GMT'}),
              R(200)])
a._request('GET', 'x', params={})
check('a Retry-After date is ignored', a.slept == [3])
a = make_api([R(400), R(200)])
r = a._request('GET', 'x', params={})
check('400 is not retried', r.status_code == 400 and a.slept == []
      and not a.last_retried)
a = make_api([R(503)] * 4)
r = a._request('GET', 'x', params={})
check('after three retries the error stands',
      r.status_code == 503 and a.slept == [3, 8, 20])

pic = os.path.join(tmp, 'Up.jpg')
QPixmap(64, 48).save(pic, 'JPG', 90)
sha = MediaWikiApi._local_sha1(pic)
a = make_api([R(503), R(200, {'upload': {'result': 'Success'}})])
check('an upload retried after 503 sends the whole file again',
      a.upload('Up.jpg', pic, 't', 'c') is True
      and a.session.calls[1][2] == open(pic, 'rb').read())
info_same = R(200, {'query': {'pages': [{'imageinfo': [{'sha1': sha}]}]}})
info_other = R(200, {'query': {'pages': [{'imageinfo': [{'sha1': 'f00'}]}]}})
a = make_api([R(503), R(200, {'upload': {'result': 'Warning', 'warnings': {
    'exists': 'Up.jpg'}}}), info_same])
check('retried, "exists", identical on Commons: counted as stored',
      a.upload('Up.jpg', pic, 't', 'c') is True)
a = make_api([R(503), R(200, {'upload': {'result': 'Warning', 'warnings': {
    'exists': 'Up.jpg'}}}), info_other])
try:
    a.upload('Up.jpg', pic, 't', 'c')
    ok = False
except Exception as e:                          # noqa: BLE001
    ok = 'exists' in str(e)
check('retried, "exists", but a different file: still an error', ok)
a = make_api([R(200, {'upload': {'result': 'Warning', 'warnings': {
    'exists': 'Up.jpg'}}})])
try:
    a.upload('Up.jpg', pic, 't', 'c')
    ok = False
except Exception as e:                          # noqa: BLE001
    ok = 'exists' in str(e) and len(a.session.calls) == 1
check('not retried: "exists" is an error without asking Commons', ok)
a = make_api([R(503), R(200, {'error': {'code': 'fileexists-no-change',
                                        'info': 'same'}}), info_same])
check('retried with ignorewarnings, "no change", identical: stored',
      a.upload('Up.jpg', pic, 't', 'c', ignore_warnings=True) is True)

# ── 6. chunked upload ───────────────────────────────────────────────────
big = os.path.join(tmp, 'Big.tif')
payload = os.urandom(10_000) + b'END'
with open(big, 'wb') as f:
    f.write(payload)


class ChunkServer:
    def __init__(self, stall=False, final=None):
        self.got = b''
        self.stall = stall
        self.final = final or {'upload': {'result': 'Success',
                                          'filename': 'Big.tif'}}
        self.publish = None
        self.headers = {}

    def request(self, method, url, **kw):
        data = kw.get('data') or {}
        if 'chunk' in (kw.get('files') or {}):
            assert data['offset'] == str(len(self.got)), data['offset']
            if len(self.got):
                assert data['filekey'] == 'KEY'
            self.got += kw['files']['chunk'][1].read()
            done = len(self.got) >= int(data['filesize'])
            if self.stall:
                return R(200, {'upload': {'result': 'Continue',
                                          'offset': 0, 'filekey': 'KEY'}})
            return R(200, {'upload': {
                'result': 'Success' if done else 'Continue',
                'offset': len(self.got), 'filekey': 'KEY'}})
        self.publish = data
        return R(200, self.final)


old_above, old_size = api_mod.CHUNKED_ABOVE, api_mod.CHUNK_SIZE
api_mod.CHUNKED_ABOVE, api_mod.CHUNK_SIZE = 4000, 3000
try:
    a = make_api([])
    a.session = ChunkServer()
    ok = a.upload('Big.tif', big, 'wikitext', 'comment')
    check('a large file goes up in chunks and arrives whole',
          ok is True and a.session.got == payload)
    check('the publish step names the stash and carries page and comment',
          a.session.publish.get('filekey') == 'KEY'
          and a.session.publish.get('text') == 'wikitext'
          and 'ignorewarnings' not in a.session.publish,
          repr(a.session.publish))
    a = make_api([])
    a.session = ChunkServer(stall=True)
    try:
        a.upload('Big.tif', big, 'w', 'c')
        ok = False
    except Exception as e:                      # noqa: BLE001
        ok = 'advance' in str(e)
    check('a server that does not move on stops the upload', ok)
    a = make_api([])
    a.session = ChunkServer(final={'upload': {'result': 'Warning',
                                              'warnings': {'duplicate':
                                                           ['Old.tif']}}})
    try:
        a.upload('Big.tif', big, 'w', 'c')
        ok = False
    except Exception as e:                      # noqa: BLE001
        ok = 'duplicate' in str(e)
    check('a warning at publishing is reported as before', ok)
    a = make_api([])
    a.session = Session([R(200, {'upload': {'result': 'Success'}})])
    small = pic
    check('a small file still goes up in one request',
          a.upload('Up.jpg', small, 'w', 'c') is True
          and len(a.session.calls) == 1)
finally:
    api_mod.CHUNKED_ABOVE, api_mod.CHUNK_SIZE = old_above, old_size

# ── 7. SFTP / FTP connection handling ───────────────────────────────────
seen = {}
real_cc = ftp_workers.socket.create_connection


def fake_cc(addr, timeout=None):
    seen['addr'], seen['timeout'] = addr, timeout
    raise OSError('timed out')


ftp_workers.socket.create_connection = fake_cc
try:
    try:
        ftp_workers._SftpClient('host.invalid', 22, 'u', 'p', 7)
        raised = False
    except OSError:
        raised = True
finally:
    ftp_workers.socket.create_connection = real_cc
check('SFTP connects with the configured timeout',
      raised and seen == {'addr': ('host.invalid', 22), 'timeout': 7},
      repr(seen))


class FakeSock:
    closed = False

    def close(self):
        self.closed = True


class FakeTransport:
    instances = []

    def __init__(self, sock):
        self.sock = sock
        self.closed = False
        FakeTransport.instances.append(self)

    def start_client(self, timeout=None):
        pass

    def auth_password(self, username, password):
        raise RuntimeError('Authentication failed.')

    def close(self):
        self.closed = True


real_transport = ftp_workers.paramiko.Transport
real_verify = ftp_workers._SftpClient._verify_host_key
ftp_workers.socket.create_connection = lambda addr, timeout=None: FakeSock()
ftp_workers.paramiko.Transport = FakeTransport
ftp_workers._SftpClient._verify_host_key = lambda self, h, p: None
try:
    try:
        ftp_workers._SftpClient('h', 22, 'u', 'wrong', 5)
    except RuntimeError:
        pass
finally:
    ftp_workers.socket.create_connection = real_cc
    ftp_workers.paramiko.Transport = real_transport
    ftp_workers._SftpClient._verify_host_key = real_verify
check('a wrong SFTP password closes the transport',
      FakeTransport.instances and FakeTransport.instances[-1].closed)

import ftplib  # noqa: E402


class FakeFTP:
    last = None

    def __init__(self, *a, **k):
        self.closed = False
        FakeFTP.last = self

    def connect(self, *a, **k):
        pass

    def login(self, *a, **k):
        raise ftplib.error_perm('530 Login incorrect.')

    def close(self):
        self.closed = True


real_ftp = ftplib.FTP
ftplib.FTP = FakeFTP
try:
    try:
        ftp_workers._FtpClient('h', 21, 'u', 'p', 5, use_tls=False)
    except ftplib.error_perm:
        pass
finally:
    ftplib.FTP = real_ftp
check('a refused FTP login closes the connection',
      FakeFTP.last is not None and FakeFTP.last.closed)

# ── 8. IPTC batch ───────────────────────────────────────────────────────


class BatchHost(QWidget):
    _iptc_write_batch = MWIptcMixin._iptc_write_batch

    def __init__(self, store):
        super().__init__()
        self._iptc_store = store

    def _iptc_constants(self):
        return {}


j1 = os.path.join(tmp, 'b1.jpg')
QPixmap(32, 32).save(j1, 'JPG', 90)
missing = os.path.join(tmp, 'gone.jpg')
errs = []
done = BatchHost({j1: {'headline': 'H'}, missing: {'headline': 'H'}}) \
    ._iptc_write_batch([(j1, os.path.join(tmp, 'out', 'b1.jpg'), 'b1.jpg'),
                        (missing, os.path.join(tmp, 'out', 'g.jpg'), 'g.jpg')],
                       lambda p, e: errs.append(p))
check('the batch writes what it can and reports the rest',
      [d[0] for d in done] == [j1] and errs == [missing],
      repr((done, errs)))

# ── 9. export names ─────────────────────────────────────────────────────
cases = {
    'AC/DC: live?.jpg': 'AC-DC- live-.jpg',
    '../../etc/x.jpg': '..-..-etc-x.jpg',
    'CON.jpg': 'CON_.jpg',
    'Name. .jpg': 'Name.jpg',
    'Tab\there.jpg': 'Tab-here.jpg',
    'Anna Meier at Berlinale 2026 4711.jpg':
        'Anna Meier at Berlinale 2026 4711.jpg',
}
for given, want in cases.items():
    got = iptc.safe_export_name(given)
    check(f'export name {given!r}', got == want, repr(got))
check('no export name can leave the folder',
      all(os.sep not in iptc.safe_export_name(n) and '/' not in
          iptc.safe_export_name(n) for n in cases))

# ── 10. Flickr error page ───────────────────────────────────────────────


class HtmlResp:
    status_code = 502
    text = '<html><body>Bad Gateway</body>'


real_post = flickr.requests.post
flickr.requests.post = lambda *a, **k: HtmlResp()
try:
    try:
        flickr.FlickrClient('k', 's', 't', 'ts').upload(pic)
        msg = ''
    except flickr.FlickrError as e:
        msg = str(e)
    except Exception as e:                      # noqa: BLE001
        msg = 'WRONG ' + type(e).__name__
finally:
    flickr.requests.post = real_post
check('an HTML error page from Flickr is a readable FlickrError',
      'HTTP 502' in msg, msg)

# ── 11. User-Agent ──────────────────────────────────────────────────────
ua = MediaWikiApi('https://x/w/api.php', 'u', 'p').session.headers[
    'User-Agent']
check('the Commons API names a contact',
      'github.com/krichel89/Cammello' in ua, ua)
check('the OAuth calls name a contact',
      'github.com/krichel89/Cammello' in mw_oauth2._USER_AGENT,
      mw_oauth2._USER_AGENT)

# ── 12. GPS ─────────────────────────────────────────────────────────────
g = os.path.join(tmp, 'gps.jpg')
QPixmap(32, 32).save(g, 'JPG', 90)
img = pyexiv2.Image(g)
img.modify_exif({'Exif.GPSInfo.GPSLatitude': '10/1 0/1 0/100',
                 'Exif.GPSInfo.GPSLatitudeRef': 'N',
                 'Exif.GPSInfo.GPSLongitude': '20/1 0/1 0/100',
                 'Exif.GPSInfo.GPSLongitudeRef': 'E',
                 'Exif.GPSInfo.GPSAltitude': '1200/1',
                 'Exif.GPSInfo.GPSImgDirection': '90/1'})
img.modify_xmp({'Xmp.exif.GPSLatitude': '10,0.0N'})
img.close()
native_exec.run(native_ops.write_gps_raw, g, -33.5, 151.25)
img = pyexiv2.Image(g)
ex, xm = img.read_exif(), img.read_xmp()
img.close()
check('the new position is written',
      ex.get('Exif.GPSInfo.GPSLatitudeRef') == 'S'
      and ex.get('Exif.GPSInfo.GPSLongitudeRef') == 'E', repr(ex))
check('the old altitude and direction are gone',
      'Exif.GPSInfo.GPSAltitude' not in ex
      and 'Exif.GPSInfo.GPSImgDirection' not in ex, repr(ex))
check('the old XMP position is gone', 'Xmp.exif.GPSLatitude' not in xm,
      repr(xm))
native_exec.run(native_ops.clear_gps_raw, g)
img = pyexiv2.Image(g)
ex = img.read_exif()
img.close()
left = [k for k in ex if k.startswith('Exif.GPSInfo.')]
check('clearing GPS deletes the keys, not just their values', not left,
      repr(left))

# ── 13. rich text ───────────────────────────────────────────────────────


class LoginHost:
    _set_login_state = MWFilesMixin._set_login_state

    def __init__(self):
        self.login_label = QLabel()


h = LoginHost()
h._set_login_state('in', 'A<b>&C')
check('the user name is escaped in the login label',
      'A&lt;b&gt;&amp;C' in h.login_label.text(), h.login_label.text())


class View:
    html = None

    def set_info_overlay(self, html):
        self.html = html

    def show_info_overlay(self, on):
        pass


class Item:
    display_path = os.path.join(tmp, 'Tom & <Jerry>.jpg')


class OverlayHost:
    _cull_update_info_overlay = MWCullingMixin._cull_update_info_overlay
    _cull_show_exif = True

    def __init__(self):
        self.cull_view = View()

    def _cull_current_item(self):
        return Item()


real_sum = previews.read_exif_summary
previews.read_exif_summary = lambda p: {'camera': 'Cam <X>', 'lens': 'A&B'}
try:
    oh = OverlayHost()
    oh._cull_update_info_overlay()
finally:
    previews.read_exif_summary = real_sum
check('file name and EXIF text are escaped in the overlay',
      oh.cull_view.html is not None
      and 'Tom &amp; &lt;Jerry&gt;.jpg' in oh.cull_view.html
      and 'Cam &lt;X&gt;' in oh.cull_view.html
      and 'A&amp;B' in oh.cull_view.html, repr(oh.cull_view.html))

# ── 14. title_changes ───────────────────────────────────────────────────
missed = [hex(c) for c in range(0x80, 0x3001)
          if sdc._TITLE_SPACE_RE.fullmatch(chr(c))
          and not sdc.title_changes(f'A{chr(c)}B.jpg')]
check('every space the normalization rewrites is reported', not missed,
      repr(missed))

# ── 15. i18n ────────────────────────────────────────────────────────────
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        'cammello', 'i18n.py'), encoding='utf-8').read()
keys = []
for node in ast.walk(ast.parse(src)):
    if (isinstance(node, ast.Assign) and any(
            getattr(t, 'id', '') == 'TRANSLATIONS' for t in node.targets)):
        keys = [k.value for k in node.value.keys
                if isinstance(k, ast.Constant)]
dupes = sorted({k for k in keys if keys.count(k) > 1})
check('no translation key appears twice', keys and not dupes, repr(dupes))

shutil.rmtree(tmp, ignore_errors=True)
native_exec.shutdown()
print('---')
print('FAILURES:', fails or 'none')
print(f'{len(fails)} failure(s)')
sys.exit(1 if fails else 0)
