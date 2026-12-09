"""MediaWiki / Wikimedia Commons API client."""
import hashlib
import io
import json
import logging
import os
import time
import requests
from .constants import *
from .constants import WD_USER_AGENT
from .sdc import extract_name_from_caption
from .i18n import tr


REDACT_KEYS = {'password', 'lgpassword', 'token', 'lgtoken', 'logintoken'}

# 0.18.34: transient server answers are retried instead of failing the file
# at once (a colleague's uploads kept dying on single 503s; LrMediaWiki2
# does the same since 2.0.73). Permanent errors (400, 404, ...) are not.
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
RETRY_WAITS = (3, 8, 20)            # seconds before retry 1, 2, 3
RETRY_AFTER_MAX = 120               # a longer Retry-After is capped here

# 0.18.34: Commons takes at most 100 MiB in one POST; anything larger has
# to go up in chunks (Commons:Maximum file size - 5 GiB that way). A
# 16-bit TIFF out of Capture One or DxO passes the limit easily. The
# threshold keeps a margin below the hard limit.
CHUNKED_ABOVE = 95 * 1024 * 1024
CHUNK_SIZE = 4 * 1024 * 1024


class LocalFileError(Exception):
    """The file could not be READ from the local disk (0.16.1).

    Kept apart from every other upload failure for two reasons, both learned
    from a user who lost 490 of 501 files to it:

      * The message has to name the LOCAL PATH. The old code let the bare
        OSError escape, and the surrounding log line names the COMMONS
        TARGET name - so the report pointed at a file that does not exist on
        the user's disk, and there was no way to tell which photo was
        actually unreadable.
      * It is worth RETRYING. A server rejection (bad filename, missing
        licence) will fail again on a resume, which is why the journal skips
        failed entries. A local read error is the opposite: it usually means
        the file was offline (a cloud placeholder), on a disconnected drive
        or on removed media, and once that is sorted out the very same file
        goes up fine.

    `path` is the local file, `reason` the original OSError text.
    """

    def __init__(self, path, reason):
        self.path = path
        self.reason = reason
        self.remote = is_remote_path(path)
        msg = tr('The file could not be read: {path} ({reason})').format(
            path=path, reason=reason)
        if self.remote:
            # 0.16.1 (Harald: "nur bei Problemen hinweisen"): the hint is
            # attached HERE, where a read has actually failed - not as a
            # warning when files are added. A network drive works fine most
            # of the time, so warning up front would cry wolf; at this point
            # it is the single most useful sentence we can offer, because a
            # dropped share is exactly what this failure looks like.
            msg += ' ' + tr('The file is on a network or removable drive. '
                            'Copy it to a local folder and try again.')
        super().__init__(msg)


def is_remote_path(path):
    """Whether `path` lives on a network share or removable drive.

    Windows: a UNC path (two leading backslashes) is remote by definition;
    for a drive letter GetDriveTypeW is asked - 4 is DRIVE_REMOTE, 2 is
    DRIVE_REMOVABLE. Other systems: anything under the usual mount points
    for mounted volumes.

    Best effort by design. Never raises and never blocks: this runs while an
    upload has already gone wrong, and a wrong guess must cost nothing more
    than a missing hint.
    """
    try:
        path = os.path.abspath(path)
        if sys.platform == 'win32':
            if path.startswith('\\\\'):
                return True
            drive = os.path.splitdrive(path)[0]
            if not drive:
                return False
            import ctypes
            kind = ctypes.windll.kernel32.GetDriveTypeW(f'{drive}\\')
            return kind in (2, 4)      # DRIVE_REMOVABLE, DRIVE_REMOTE
        if sys.platform == 'darwin':
            return path.startswith('/Volumes/')
        return path.startswith(('/media/', '/mnt/', '/run/media/'))
    except Exception:
        return False


class EditConflict(Exception):
    """The page changed between reading and writing it (0.18.34)."""


class MediaWikiApi:
    # Class defaults, so an instance built without __init__ (tests) works.
    last_retried = False
    _sleep = staticmethod(time.sleep)

    def __init__(self, api_url, username, password, timeout=120, logger=None,
                 oauth_token=None, oauth_secret=None,
                 bearer_token=None, bearer_refresher=None):
        self.api_url = api_url
        self.timeout = timeout
        self.log = logger or logging.getLogger(APP_NAME)
        self.session = requests.Session()
        # 0.18.34: the policy-conform agent (name AND contact) that the
        # Wikidata calls already sent - the upload API is the heaviest user.
        self.session.headers['User-Agent'] = WD_USER_AGENT
        self.csrf_token = None
        # Whether the last _request needed a retry (0.18.34) - an upload
        # retried after a 5xx may already have been stored by the first try.
        self.last_retried = False
        self.username = username
        self.password = password
        # 0.18.22: OAuth 1.0a is gone. The two arguments stay in the
        # signature so an old caller does not blow up, but nothing is
        # signed any more - OAuth 2.0 Bearer or BotPassword, nothing else.
        self._oauth_token = ''
        self._oauth_secret = ''
        self._use_oauth = False
        # OAuth 2.0 (0.17.0): one Bearer header instead of per-request
        # signing. bearer_refresher is a callable returning a FRESH access
        # token (renewing via the refresh token and persisting the rotated
        # pair) or None; access tokens expire after four hours, so one
        # failed request gets one refresh-and-retry before giving up.
        self._bearer_token = bearer_token or ''
        self._bearer_refresher = bearer_refresher
        self._use_bearer = bool(self._bearer_token)
        if self._use_bearer:
            self._use_oauth = False

    # ── central helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _redact(params):
        if not isinstance(params, dict):
            return params
        out = {}
        for k, v in params.items():
            out[k] = '***' if k in REDACT_KEYS else v
        return out

    @staticmethod
    def _explain_badfilename(requested, stored):
        """A human-readable message for the upload API's 'badfilename'
        warning: name the offending character(s) instead of echoing the
        server's bare corrected name."""
        illegal = {':': 'colon', '/': 'slash', '\\': 'backslash'}
        found = sorted({c for c in str(requested) if c in illegal})
        stored = str(stored).replace('_', ' ')
        if found:
            chars = ', '.join(f'{c!r} ({illegal[c]})' for c in found)
            return (f'badfilename: MediaWiki forbids {chars} in file names '
                    f'and would store "{stored}" instead of "{requested}". '
                    f'Please rename the file (e.g. ":" \u2192 " \u2013").')
        # 0.18.19: name the whitespace rule too. It used to fall through to
        # the generic sentence below, which only repeats the server's
        # corrected name and leaves the user guessing what was wrong with
        # theirs - and two spaces look exactly like one in a table cell.
        # sdc normalizes these away before the upload now, so reaching this
        # branch means a name came from somewhere that skipped it.
        from .sdc import title_changes
        changes = title_changes(requested)
        if changes:
            return ('badfilename: MediaWiki rewrites this name - '
                    + '; '.join(changes)
                    + f'. It would store "{stored}" instead of '
                    f'"{requested}".')
        return (f'badfilename: MediaWiki would normalize the name to '
                f'"{stored}" (requested: "{requested}"). Please adjust the '
                f'target filename.')

    @staticmethod
    def _trunc(text, n=2000):
        if text is None:
            return ''
        text = str(text)
        return text if len(text) <= n else text[:n] + f'… [{len(text)} chars]'

    def _request(self, method, desc, **kwargs):
        """Perform an HTTP request and log it fully."""
        url = kwargs.pop('url', self.api_url)
        kwargs.setdefault('timeout', self.timeout)

        payload = kwargs.get('params') or kwargs.get('data') or {}
        file_note = ''
        files = kwargs.get('files')
        if files:
            try:
                names = [v[0] if isinstance(v, (tuple, list)) else 'file'
                         for v in files.values()]
                file_note = ' files=' + ','.join(names)
            except Exception:
                file_note = ' files=<...>'
        self.log.debug('→ %s [%s] params=%s%s',
                       method, desc, self._redact(payload), file_note)

        if self._use_bearer:
            headers = dict(kwargs.get('headers') or {})
            headers['Authorization'] = f'Bearer {self._bearer_token}'
            kwargs['headers'] = headers

        self.last_retried = False
        try:
            r = self._send(method, url, desc, kwargs)
        except requests.exceptions.RequestException as e:
            self.log.error('✗ Network error during %s: %s', desc, e, exc_info=True)
            raise Exception(f'Network error during {desc}: {e}') from e

        # OAuth 2.0 (0.17.0): access tokens die after four hours. When a
        # bearer request comes back as unauthorized, refresh ONCE and
        # retry the same request - and only once, so a genuinely revoked
        # authorization fails loudly instead of looping.
        if (self._use_bearer and self._bearer_refresher is not None
                and self._bearer_looks_expired(r)):
            fresh = None
            try:
                fresh = self._bearer_refresher()
            except Exception as e:
                self.log.warning('Bearer refresh failed: %s', e)
            if fresh:
                self.log.info('Access token expired - refreshed, '
                              'retrying %s once.', desc)
                self._bearer_token = fresh
                # 0.18.34: the first attempt READ the upload's file object
                # to its end. Sent again as it is, the retry carried an
                # empty file - the first upload after the four hours failed.
                self._rewind_files(kwargs.get('files'))
                headers = dict(kwargs.get('headers') or {})
                headers['Authorization'] = f'Bearer {fresh}'
                kwargs['headers'] = headers
                try:
                    r = self._send(method, url, desc, kwargs)
                except requests.exceptions.RequestException as e:
                    self.log.error('✗ Network error during %s (retry): %s',
                                   desc, e, exc_info=True)
                    raise Exception(
                        f'Network error during {desc}: {e}') from e

        self.log.debug('← [%s] HTTP %s, %s bytes',
                       desc, r.status_code, len(r.content or b''))
        return r

    def _send(self, method, url, desc, kwargs):
        """One HTTP request, repeated on a transient server answer
        (RETRY_STATUS) after RETRY_WAITS seconds - or the server's own
        Retry-After when that is longer (capped at RETRY_AFTER_MAX)."""
        for attempt in range(len(RETRY_WAITS) + 1):
            r = self.session.request(method, url, **kwargs)
            if (r.status_code not in RETRY_STATUS
                    or attempt == len(RETRY_WAITS)):
                return r
            wait = self._retry_wait(r, attempt)
            self.log.warning('HTTP %s during %s - retry %d/%d in %d s.',
                             r.status_code, desc, attempt + 1,
                             len(RETRY_WAITS), wait)
            self.last_retried = True
            self._sleep(wait)
            self._rewind_files(kwargs.get('files'))
        return r                                    # pragma: no cover

    @staticmethod
    def _retry_wait(r, attempt):
        """Seconds to wait before retry `attempt` (0-based)."""
        wait = RETRY_WAITS[attempt]
        after = (getattr(r, 'headers', None) or {}).get('Retry-After', '')
        try:
            # Only the seconds form; an HTTP date is ignored.
            wait = max(wait, min(RETRY_AFTER_MAX, int(str(after).strip())))
        except (TypeError, ValueError):
            pass
        return wait

    @staticmethod
    def _rewind_files(files):
        """Put every file object of a `files=` argument back to its start,
        so a repeated request sends the content again."""
        if not files:
            return
        values = files.values() if isinstance(files, dict) else (
            item[1] for item in files)
        for value in values:
            # requests accepts a bare file object or (name, fileobj, ...).
            obj = value[1] if isinstance(value, (tuple, list)) else value
            seek = getattr(obj, 'seek', None)
            if callable(seek):
                try:
                    seek(0)
                except (OSError, ValueError):
                    pass

    @staticmethod
    def _bearer_looks_expired(r):
        """Whether this response says the access token no longer works.

        Two shapes occur: HTTP 401 from the REST layer, and an HTTP 200
        action-API answer whose error code starts with
        mwoauth-invalid-authorization (that is how the OAuth extension's
        session provider reports a dead token).
        """
        if r.status_code == 401:
            return True
        if r.status_code == 200:
            try:
                err = (r.json().get('error') or {}).get('code', '')
            except ValueError:
                return False
            return str(err).startswith('mwoauth-invalid-authorization')
        return False

    def _json(self, r, desc):
        """Parse the response as JSON; otherwise raise a meaningful exception."""
        if r.status_code != 200:
            body = self._trunc(r.text)
            self.log.error('✗ HTTP %s during %s. Response: %s',
                           r.status_code, desc, body)
            raise Exception(f'HTTP {r.status_code} during {desc}. Response: {body}')
        try:
            return r.json()
        except ValueError:
            body = self._trunc(r.text)
            self.log.error('✗ Non-JSON response during %s. Response: %s', desc, body)
            raise Exception(
                f'Non-JSON response during {desc} (possibly rate limit, '
                f'maintenance or file too large). Response: {body}'
            )

    def _check_error(self, data, desc):
        """Return (code, info) if the response contains an API error."""
        if isinstance(data, dict) and 'error' in data:
            err = data['error']
            code = err.get('code', 'unknown')
            info = err.get('info') or json.dumps(err, ensure_ascii=False)
            self.log.error('✗ API error during %s: [%s] %s', desc, code, info)
            return code, info
        return None, None

    # ── Login / session ──────────────────────────────────────────────────────

    def _get_login_token(self):
        r = self._request('GET', 'login-token', params={
            'action': 'query', 'meta': 'tokens', 'type': 'login', 'format': 'json'
        })
        j = self._json(r, 'login-token')
        try:
            return j['query']['tokens']['logintoken']
        except (KeyError, TypeError):
            raise Exception('Login token not received. Response: '
                            + self._trunc(json.dumps(j, ensure_ascii=False)))

    def _client_login(self):
        """AuthManager-based login for normal accounts. Returns True on success."""
        token = self._get_login_token()
        r = self._request('POST', 'clientlogin', data={
            'action': 'clientlogin',
            'loginreturnurl': 'https://commons.wikimedia.org',
            'username': self.username, 'password': self.password,
            'logintoken': token, 'format': 'json'
        })
        result = self._json(r, 'clientlogin')
        cl = result.get('clientlogin', {})
        status = cl.get('status')
        if status == 'PASS':
            self.log.info('clientlogin succeeded.')
            return True
        cl_msg = cl.get('message') or cl.get('messagecode') or status
        if status in ('UI', 'REDIRECT'):
            self.log.warning(
                'clientlogin needs an extra step (status=%s) – usually 2FA, '
                'OAuth or email confirmation, so a normal-account login cannot '
                'complete through this form.', status)
        else:
            self.log.warning('clientlogin not successful (status=%s): %s',
                             status, cl_msg)
        self._last_login_msg = cl_msg
        return False

    def _bot_login(self):
        """action=login, the documented method for BotPasswords (User@bot)."""
        token = self._get_login_token()
        r = self._request('POST', 'bot-login', data={
            'action': 'login', 'lgname': self.username,
            'lgpassword': self.password, 'lgtoken': token, 'format': 'json'
        })
        result = self._json(r, 'bot-login')
        login = result.get('login', {})
        if login.get('result') == 'Success':
            self.log.info('Bot login succeeded.')
            return True
        self._last_login_msg = login.get('reason') or login.get('result') or 'unknown'
        self.log.warning('Bot login not successful: %s', self._last_login_msg)
        return False

    def login(self):
        if not self.api_url.startswith('https://'):
            raise Exception('Security error: API URL must use HTTPS, not HTTP.')

        # OAuth path: there is no login handshake and no session cookie - the
        # Authorization header on every request authenticates us. Just confirm
        # the server sees a real (non-anonymous) user before we start writing.
        if self._use_oauth or self._use_bearer:
            self.log.info('Authenticating via OAuth (no login call needed) …')
            self._verify_session()
            return True

        self.log.info('Logging in as "%s" …', self.username)
        self._last_login_msg = None

        # BotPassword usernames contain '@' (e.g. "Seewolf@Cammello"). For those,
        # action=login is the documented and reliable method, so try it first;
        # clientlogin/AuthManager can report success for a BotPassword without
        # actually establishing a write-capable session.
        if '@' in self.username:
            methods = [self._bot_login, self._client_login]
        else:
            methods = [self._client_login, self._bot_login]

        for method in methods:
            if method():
                self._verify_session()  # raises if the session is anonymous
                return True

        msg = self._last_login_msg or 'unknown'
        self.log.error('Login failed: %s', msg)
        raise Exception(
            f'Login failed: {msg}. For API uploads to Commons, use a BotPassword '
            f'(Special:BotPasswords) with the "Upload new files" and "Edit '
            f'existing pages" grants.'
        )

    def whoami(self):
        """Return the userinfo of the current session (for "Test connection")."""
        r = self._request('GET', 'userinfo', params={
            'action': 'query', 'meta': 'userinfo', 'format': 'json'
        })
        j = self._json(r, 'userinfo')
        return j.get('query', {}).get('userinfo', {})

    def get_csrf_token(self):
        if self.csrf_token:
            return self.csrf_token
        r = self._request('GET', 'csrf-token', params={
            'action': 'query', 'meta': 'tokens', 'format': 'json'
        })
        j = self._json(r, 'csrf-token')
        try:
            self.csrf_token = j['query']['tokens']['csrftoken']
        except (KeyError, TypeError):
            raise Exception('CSRF token not received. Response: '
                            + self._trunc(json.dumps(j, ensure_ascii=False)))
        return self.csrf_token

    def clear_token(self):
        self.csrf_token = None

    def _verify_session(self):
        """Confirm the session is actually authenticated after login.

        clientlogin/login can report success while the server still treats the
        request as anonymous (e.g. missing BotPassword grants). Catch that here
        instead of failing later with assertuserfailed during the upload.
        """
        info = self.whoami()
        if not info or 'anon' in info or not info.get('id'):
            raise Exception(
                'Login reported success, but the session is anonymous '
                '(server does not see a logged-in user). Check the account / '
                'password, or the grants of the BotPassword.'
            )
        self.log.info('Session verified as user "%s" (id %s).',
                      info.get('name'), info.get('id'))

    def _relogin(self):
        """Re-authenticate after a lost session (assertuserfailed)."""
        self.log.warning('Session lost – re-authenticating…')
        self.clear_token()
        self.login()

    # ── Upload ───────────────────────────────────────────────────────────────

    @staticmethod
    def check_readable(filepath):
        """Raise LocalFileError unless the file can actually be read.

        Opening is not enough to tell: Windows hands out a handle for a
        OneDrive placeholder or a file on a dropped network share and only
        fails when the data is asked for. So one byte is actually read.
        Cheap - one open and one byte - and it turns a traceback from deep
        inside requests into a sentence naming the file.
        """
        try:
            with open(filepath, 'rb') as fh:
                fh.read(1)
        except OSError as e:
            raise LocalFileError(filepath, e.strerror or str(e)) from e

    def upload(self, filename, filepath, wikitext, comment, ignore_warnings=False):
        # Before anything else: can this file be read at all? (0.16.1)
        self.check_readable(filepath)
        size = os.path.getsize(filepath) if os.path.exists(filepath) else -1
        self.log.info('Uploading "%s" (%.1f MB)…',
                      filename, size / 1e6 if size > 0 else 0.0)
        self.log.debug('Wikitext for "%s":\n%s', filename, wikitext)
        self._upload_t0 = time.monotonic()
        self._upload_size = max(size, 0)
        if size > CHUNKED_ABOVE:
            return self._upload_chunked(filename, filepath, size, wikitext,
                                        comment, ignore_warnings)

        for attempt in (1, 2):  # one retry on badtoken or lost session
            token = self.get_csrf_token()
            with open(filepath, 'rb') as f:
                data = {
                    'action': 'upload', 'filename': filename,
                    'text': wikitext, 'comment': comment,
                    'token': token, 'format': 'json', 'assert': 'user',
                }
                if ignore_warnings:
                    data['ignorewarnings'] = '1'
                try:
                    r = self._request(
                        'POST', f'upload {filename}', data=data,
                        files={'file': (os.path.basename(filepath), f)})
                except OSError as e:
                    # requests reads the handle itself while building the
                    # multipart body, so a disk that goes away mid-run
                    # surfaces HERE, not at check_readable above. Same
                    # translation, so both look alike to the user.
                    raise LocalFileError(filepath,
                                         e.strerror or str(e)) from e
            retried = self.last_retried
            result = self._json(r, f'upload {filename}')

            code, info = self._check_error(result, f'upload {filename}')
            if code:
                if code == 'badtoken' and attempt == 1:
                    self.log.warning('badtoken – fetching new token, retrying.')
                    self.clear_token()
                    continue
                if code in ('assertuserfailed', 'mustbeloggedin') and attempt == 1:
                    self._relogin()
                    continue
                if (retried and code == 'fileexists-no-change'
                        and self._stored_already(filename, filepath)):
                    return True
                raise Exception(f'[{code}] {info}')
            return self._upload_outcome(result, filename, filepath, retried)

        raise Exception('Upload failed after retry (badtoken or lost session).')

    def _upload_outcome(self, result, filename, filepath, retried):
        """True for a stored upload; raises with a readable reason
        otherwise. Shared by the plain and the chunked upload."""
        upload = result.get('upload', {})
        res = upload.get('result')
        self.log.debug('upload result=%s for "%s"', res, filename)

        if res == 'Success':
            took = time.monotonic() - getattr(self, '_upload_t0', time.monotonic())
            mb = getattr(self, '_upload_size', 0) / 1e6
            if took >= 1.0 and mb > 0:
                # 0.19.6: how long the whole round trip took (sending the
                # file AND Commons processing it), so "slow" can be told
                # apart from "slow connection".
                self.log.info('✓ Uploaded: "%s" (%.1f s, %.1f MB/s overall)',
                              filename, took, mb / took)
            else:
                self.log.info('✓ Uploaded: "%s"', filename)
            return True

        warnings = upload.get('warnings', {})
        if warnings:
            # 0.18.34: an 'exists' warning used to count as "overwritten"
            # when warnings were to be ignored. But this point is only
            # reached when the result is NOT Success - nothing was
            # stored, so it is reported like any other warning.
            # The one exception: the request was RETRIED after a server
            # error, and the file now on Commons is byte for byte this
            # one - then the first attempt did store it.
            if (retried and 'exists' in warnings
                    and self._stored_already(filename, filepath)):
                return True
            if 'badfilename' in warnings:
                # Translate the server's terse warning into what actually
                # happened: which character(s) MediaWiki refused and what
                # name it would store instead ($wgIllegalFileChars: each
                # ':', '/' or '\\' becomes '-'). normalize_commons_filename
                # catches these before the request; this branch remains
                # for names that MediaWiki normalizes for OTHER reasons.
                raise Exception(self._explain_badfilename(
                    filename, warnings['badfilename']))
            detail = ', '.join(f'{k}={v}' for k, v in warnings.items())
            raise Exception(f'Warnings: {detail}')

        # Unexpected structure: do NOT treat as success.
        raise Exception(
            f'Upload failed (result={res!r}). Response: '
            + self._trunc(json.dumps(result, ensure_ascii=False))
        )

    @staticmethod
    def _local_sha1(filepath):
        h = hashlib.sha1()
        with open(filepath, 'rb') as f:
            for block in iter(lambda: f.read(1024 * 1024), b''):
                h.update(block)
        return h.hexdigest()

    def _stored_already(self, filename, filepath):
        """Whether File:`filename` on the wiki is exactly the local file
        (0.18.34, for an upload that had to be retried)."""
        try:
            r = self._request('GET', 'sha1 check', params={
                'action': 'query', 'titles': f'File:{filename}',
                'prop': 'imageinfo', 'iiprop': 'sha1', 'format': 'json',
                'formatversion': '2'})
            pages = (self._json(r, 'sha1 check').get('query') or {}).get(
                'pages') or []
            remote = ((pages[0].get('imageinfo') or [{}])[0].get('sha1')
                      if pages else None)
        except Exception as e:
            self.log.warning('Could not compare "%s" with Commons: %s',
                             filename, e)
            return False
        same = bool(remote) and remote == self._local_sha1(filepath)
        if same:
            self.log.info('✓ "%s" was stored by the first attempt (the '
                          'server answered with an error, the file on '
                          'Commons is identical).', filename)
        return same

    def _post_api(self, desc, data, files=None, timeout=None):
        """POST with a CSRF token: one new token on badtoken, one re-login
        on a lost session. -> (result, retried). Raises on any other API
        error."""
        for attempt in (1, 2):
            data = dict(data, token=self.get_csrf_token())
            kwargs = {'data': data}
            if files is not None:
                self._rewind_files(files)
                kwargs['files'] = files
            if timeout:
                kwargs['timeout'] = timeout
            r = self._request('POST', desc, **kwargs)
            retried = self.last_retried
            result = self._json(r, desc)
            code, info = self._check_error(result, desc)
            if not code:
                return result, retried
            if code == 'badtoken' and attempt == 1:
                self.log.warning('badtoken – fetching new token, retrying.')
                self.clear_token()
                continue
            if code in ('assertuserfailed', 'mustbeloggedin') and attempt == 1:
                self._relogin()
                continue
            err = Exception(f'[{code}] {info}')
            err.api_code = code
            err.retried = retried
            raise err
        raise Exception(f'{desc} failed after retry (badtoken or lost '
                        f'session).')

    def _upload_chunked(self, filename, filepath, size, wikitext, comment,
                        ignore_warnings):
        """Upload in CHUNK_SIZE pieces into the stash, then publish the
        stashed file under its name (0.18.34; MediaWiki's chunked upload).

        The chunks are stashed with warnings ignored - a warning would stop
        the stash halfway - and the warnings are asked for where they
        belong: at the final publish step, which honours ignore_warnings.
        """
        self.log.info('"%s" is larger than %d MB - chunked upload.',
                      filename, CHUNKED_ABOVE // (1024 * 1024))
        filekey = None
        offset = 0
        name = os.path.basename(filepath)
        try:
            f = open(filepath, 'rb')
        except OSError as e:
            raise LocalFileError(filepath, e.strerror or str(e)) from e
        with f:
            while offset < size:
                try:
                    f.seek(offset)
                    chunk = f.read(CHUNK_SIZE)
                except OSError as e:
                    raise LocalFileError(filepath,
                                         e.strerror or str(e)) from e
                data = {'action': 'upload', 'stash': '1',
                        'filename': filename, 'filesize': str(size),
                        'offset': str(offset), 'ignorewarnings': '1',
                        'format': 'json', 'assert': 'user'}
                if filekey:
                    data['filekey'] = filekey
                result, _retried = self._post_api(
                    f'upload {filename} (chunk at {offset})', data,
                    files={'chunk': (name, io.BytesIO(chunk))})
                up = result.get('upload') or {}
                res = up.get('result')
                filekey = up.get('filekey') or filekey
                if res == 'Success':
                    break
                if res != 'Continue':
                    raise Exception(
                        f'Chunked upload stopped (result={res!r}). '
                        f'Response: ' + self._trunc(
                            json.dumps(result, ensure_ascii=False)))
                try:
                    new_offset = int(up.get('offset'))
                except (TypeError, ValueError):
                    new_offset = -1
                if new_offset <= offset:
                    # Never loop on a server that does not move on.
                    raise Exception(f'Chunked upload: the server did not '
                                    f'advance past byte {offset}.')
                offset = new_offset
                self.log.debug('chunk stored, %d of %d bytes', offset, size)
        if not filekey:
            raise Exception('Chunked upload: no file key received.')

        data = {'action': 'upload', 'filename': filename,
                'filekey': filekey, 'text': wikitext, 'comment': comment,
                'format': 'json', 'assert': 'user'}
        if ignore_warnings:
            data['ignorewarnings'] = '1'
        try:
            # Assembling a large file takes the server a while.
            result, retried = self._post_api(
                f'upload {filename} (publish)', data,
                timeout=max(self.timeout, 600))
        except Exception as e:
            if (getattr(e, 'api_code', '') == 'fileexists-no-change'
                    and getattr(e, 'retried', False)
                    and self._stored_already(filename, filepath)):
                return True
            raise
        return self._upload_outcome(result, filename, filepath, retried)

    def get_page_id(self, filename):
        r = self._request('GET', 'page-id', params={
            'action': 'query', 'titles': f'File:{filename}', 'format': 'json'
        })
        j = self._json(r, 'page-id')
        pages = j.get('query', {}).get('pages', {})
        if not pages:
            self.log.warning('No page id found for "%s".', filename)
            return None
        page = next(iter(pages.values()))
        pid = page.get('pageid')
        self.log.debug('pageid for "%s" = %s', filename, pid)
        return pid

    def existing_pages(self, titles):
        """Which of `titles` exist - a set of the ones that do.

        0.18.0, for the generated audio categories. One query for the
        whole batch: the API takes up to 50 titles at a time, and asking
        per category would put seven round trips in front of every single
        upload.

        Titles the API normalises (underscores, first letter) come back
        under their normalised name; the mapping is applied so the caller
        can look up what it asked for.
        """
        titles = [t for t in titles if t]
        found = set()
        for start in range(0, len(titles), 50):
            chunk = titles[start:start + 50]
            r = self._request('GET', 'page-exists', params={
                'action': 'query', 'titles': '|'.join(chunk),
                'format': 'json'
            })
            query = self._json(r, 'page-exists').get('query', {})
            back = {}
            for norm in query.get('normalized', []):
                back[norm.get('to')] = norm.get('from')
            for page in query.get('pages', {}).values():
                if 'missing' in page:
                    continue
                title = page.get('title')
                found.add(back.get(title, title))
                found.add(title)
        return found

    @staticmethod
    def _datavalue(value):
        """The Wikibase datavalue for one claim value, or None when the
        value is unusable.

        A value is either a QID string (all the item properties) or a
        tagged tuple, so the caller never has to build Wikibase JSON:
          ('coord', lat, lon)            globe coordinate (P1259, 0.12.15)
          ('time', 'YYYY-MM-DD')         inception (P571, 0.15.0)
          ('quantity', amount, unit)     EXIF capture settings (0.15.0)
          ('string', text)               plain strings such as P1163
          ('monolingual', text, lang)    alt text (P11265, 0.15.2)
        """
        if isinstance(value, (tuple, list)) and value:
            tag = value[0]
            if tag == 'coord':
                _tag, lat, lon = value
                return {'type': 'globecoordinate', 'value': {
                    'latitude': float(lat),
                    'longitude': float(lon),
                    'altitude': None,
                    # 1e-6 deg is ~0.1 m; the value Commons uses for
                    # camera coordinates by default.
                    'precision': 1e-6,
                    'globe': 'http://www.wikidata.org/entity/Q2',
                }}
            if tag == 'time':
                # Day precision (11) on purpose - that is what the
                # community sets, and the camera clock's minutes add
                # nothing but noise.
                _tag, iso_date = value
                return {'type': 'time', 'value': {
                    'time': f'+{iso_date}T00:00:00Z',
                    'timezone': 0, 'before': 0, 'after': 0,
                    'precision': 11,
                    'calendarmodel':
                        'http://www.wikidata.org/entity/Q1985727',
                }}
            if tag == 'monolingual':
                # Wikibase wants text and language in one value object.
                _tag, text, lang = value
                return {'type': 'monolingualtext',
                        'value': {'text': str(text), 'language': str(lang)}}
            if tag == 'string':
                return {'type': 'string', 'value': str(value[1])}
            if tag == 'quantity':
                # Wikibase wants the amount as a SIGNED STRING and the unit
                # as an entity URI - or the literal string '1' for a
                # dimensionless number, NOT None.
                _tag, amount, unit_qid = value
                unit = ('http://www.wikidata.org/entity/' + unit_qid
                        if unit_qid else '1')
                return {'type': 'quantity',
                        'value': {'amount': '%+.10g' % float(amount),
                                  'unit': unit}}
            return None
        m = re.match(r'^Q(\d+)$', str(value or '').strip(),
                     flags=re.IGNORECASE)
        if not m:
            return None
        numeric_id = int(m.group(1))        # normalizes "q123" -> "Q123"
        return {'type': 'wikibase-entityid',
                'value': {'entity-type': 'item', 'numeric-id': numeric_id,
                          'id': f'Q{numeric_id}'}}

    def set_structured_data(self, page_id, labels, claims):
        """Set labels and claims in a single wbeditentity call."""
        labels_data = {lang: {'language': lang, 'value': val}
                       for lang, val in labels.items() if val}

        claims_data = []
        seen = set()
        for prop, value in claims:
            datavalue = self._datavalue(value)
            if datavalue is None:
                self.log.warning('Invalid value for %s skipped: %r',
                                 prop, value)
                continue
            # 0.18.34: the same statement twice (a QID entered twice, or
            # once in the field and once by the workflow) is sent once.
            key = json.dumps([prop, datavalue], sort_keys=True)
            if key in seen:
                self.log.debug('Duplicate %s claim skipped: %r', prop, value)
                continue
            seen.add(key)
            claims_data.append({
                'mainsnak': {'snaktype': 'value', 'property': prop,
                             'datavalue': datavalue},
                'type': 'statement',
                'rank': 'normal'
            })

        if not labels_data and not claims_data:
            self.log.debug('No SDC data for M%s.', page_id)
            return

        data = {}
        if labels_data:
            data['labels'] = labels_data
        if claims_data:
            data['claims'] = claims_data

        self.log.debug('SDC payload for M%s: %s',
                       page_id, self._trunc(json.dumps(data, ensure_ascii=False)))

        for attempt in (1, 2):
            token = self.get_csrf_token()
            r = self._request('POST', f'wbeditentity M{page_id}', data={
                'action': 'wbeditentity', 'id': f'M{page_id}',
                'data': json.dumps(data), 'token': token,
                'format': 'json', 'assert': 'user'
            })
            result = self._json(r, f'wbeditentity M{page_id}')
            code, info = self._check_error(result, f'wbeditentity M{page_id}')
            if code:
                if code in ('badtoken', 'invalid-csrf-token') and attempt == 1:
                    self.log.warning('SDC badtoken – new token, retrying.')
                    self.clear_token()
                    continue
                if code in ('assertuserfailed', 'mustbeloggedin') and attempt == 1:
                    self._relogin()
                    continue
                raise Exception(f'[{code}] {info}')
            self.log.info('✓ Structured data set for M%s.', page_id)
            return

        raise Exception('wbeditentity failed after badtoken retry.')

    def purge(self, page_title):
        """Purge a page and update its links tables.

        action=purge is POST-only and needs no CSRF token. forcelinkupdate=1
        is essential here: a plain purge only re-renders the page, while the
        links tables (which control category membership, e.g. the "missing
        SDC" maintenance categories) are only refreshed with forcelinkupdate.
        Returns True on success, False otherwise; never raises.
        """
        try:
            r = self._request('POST', f'purge {page_title}', data={
                'action': 'purge',
                'titles': page_title,
                'forcelinkupdate': 1,
                'format': 'json',
            })
            data = self._json(r, 'purge')
            code, info = self._check_error(data, 'purge')
            if code:
                self.log.warning('Purge failed for %s: [%s] %s',
                                 page_title, code, info)
                return False
            entries = data.get('purge', [])
            ok = any('purged' in e for e in entries)
            if ok:
                self.log.info('✓ Purged (with link update): %s', page_title)
            else:
                self.log.warning('Purge response without "purged" for %s: %s',
                                 page_title, entries)
            return ok
        except Exception as e:
            self.log.warning('Purge failed for %s: %s', page_title, e)
            return False

    # ── Gallery ──────────────────────────────────────────────────────────────

    def get_page_content(self, page_title):
        """Raw wikitext of a page, or None if the page DOES NOT EXIST.

        A failed fetch is NOT None - it raises. The distinction matters:
        update_gallery treats None as "create a fresh page", so silently
        turning a transient 503 into None would let it overwrite a grown
        gallery with just the current session's files.
        """
        index_url = self.api_url.replace('api.php', 'index.php')
        r = self._request('GET', f'raw {page_title}', url=index_url,
                          params={'action': 'raw', 'title': page_title})
        if r.status_code == 200:
            return r.text
        if r.status_code == 404:
            self.log.debug('Gallery page "%s" does not exist yet.', page_title)
            return None
        raise Exception(
            f'Could not read page "{page_title}": HTTP {r.status_code}. '
            f'Not editing it, to avoid overwriting existing content.')

    def read_page(self, page_title):
        """-> {'text', 'base', 'start'} for an edit that must not lose
        anyone else's changes (0.18.34).

        text is None when the page DOES NOT EXIST. base is the timestamp of
        the revision that was read, start the server's time of reading;
        passed back with the edit they make MediaWiki refuse it when the
        page changed (or appeared) in between. Read through the API, not
        index.php?action=raw: this is the current revision, never a cached
        copy. A failed fetch raises - see get_page_content for why.
        """
        desc = f'read {page_title}'
        r = self._request('GET', desc, params={
            'action': 'query', 'titles': page_title, 'prop': 'revisions',
            'rvprop': 'content|timestamp', 'rvslots': 'main',
            'curtimestamp': '1', 'format': 'json', 'formatversion': '2'})
        data = self._json(r, desc)
        code, info = self._check_error(data, desc)
        if code:
            raise Exception(f'[{code}] {info}')
        pages = (data.get('query') or {}).get('pages') or []
        page = pages[0] if pages else {}
        start = data.get('curtimestamp') or ''
        if page.get('invalid') or not page:
            raise Exception(
                f'Could not read page "{page_title}". Not editing it, to '
                f'avoid overwriting existing content.')
        if page.get('missing'):
            self.log.debug('Page "%s" does not exist yet.', page_title)
            return {'text': None, 'base': '', 'start': start}
        revs = page.get('revisions') or []
        try:
            rev = revs[0]
            text = rev['slots']['main']['content']
        except (IndexError, KeyError, TypeError):
            raise Exception(
                f'Could not read page "{page_title}" (no content in the '
                f'answer). Not editing it, to avoid overwriting existing '
                f'content.') from None
        return {'text': text, 'base': rev.get('timestamp') or '',
                'start': start}

    def set_page_content(self, page_title, content, comment, base=None,
                         start=None, create=False):
        """Write a page. With base/start (from read_page) the server refuses
        the edit when someone else changed the page in between; create=True
        refuses it when the page appeared in between. Both raise
        EditConflict, so the caller can read again and repeat."""
        for attempt in (1, 2):
            token = self.get_csrf_token()
            data = {
                'action': 'edit', 'title': page_title,
                'text': content, 'summary': comment,
                'token': token, 'format': 'json', 'assert': 'user'
            }
            if base:
                data['basetimestamp'] = base
            if start:
                data['starttimestamp'] = start
            if create:
                data['createonly'] = '1'
            r = self._request('POST', f'edit {page_title}', data=data)
            result = self._json(r, f'edit {page_title}')
            code, info = self._check_error(result, f'edit {page_title}')
            if code:
                if code in ('badtoken', 'invalid-csrf-token') and attempt == 1:
                    self.clear_token()
                    continue
                if code in ('assertuserfailed', 'mustbeloggedin') and attempt == 1:
                    self._relogin()
                    continue
                if code in ('editconflict', 'articleexists', 'pagedeleted'):
                    raise EditConflict(f'[{code}] {info}')
                raise Exception(f'[{code}] {info}')
            self.log.info('✓ Gallery "%s" updated.', page_title)
            return

        raise Exception('Gallery edit failed after badtoken retry.')

    @staticmethod
    def _gallery_text(existing, new_entries):
        """The page text with `new_entries` added to its gallery."""
        gallery_open = '<gallery mode="packed-hover" heights="240">'
        gallery_close = '</gallery>'
        if existing and gallery_close in existing:
            # Normal case: slot the new lines in before the LAST closing tag,
            # so everything else on the page - intro text, other sections,
            # categories below the gallery - is preserved untouched.
            idx = existing.rfind(gallery_close)
            return existing[:idx] + new_entries + existing[idx:]
        if existing:
            # The page exists but has no gallery yet. Append a COMPLETE new
            # gallery block: the opening tag has to be written too, otherwise
            # the file lines end up as plain text followed by a stray closing
            # tag.
            return (existing.rstrip() + '\n\n' + gallery_open + '\n'
                    + new_entries + gallery_close)
        return gallery_open + '\n' + new_entries + gallery_close

    def update_gallery(self, gallery_page, file_entries):
        """Append file entries to gallery page.

        0.18.34: the page is read with its timestamps and written back with
        them. A gallery shared by several photographers used to lose
        whatever a colleague added between this read and this write; now
        the server reports the conflict and the page is read again."""
        comment = f'Uploaded with {APP_NAME}'

        self.log.info('Updating gallery "%s" (%d entries)…',
                      gallery_page, len(file_entries))

        new_entries = ''
        for fname, caption in file_entries:
            name = extract_name_from_caption(caption)
            # Sanitize caption: remove newlines/pipes to prevent wikitext injection
            if name:
                name = name.replace('|', '-').replace('\n', ' ').replace('\r', '')
                # A caption must not close the gallery it sits in.
                name = name.replace('<', '&lt;')
                new_entries += f'File:{fname}|{name}\n'
            else:
                new_entries += f'File:{fname}\n'

        tries = 3
        for attempt in range(1, tries + 1):
            page = self.read_page(gallery_page)
            new_content = self._gallery_text(page['text'], new_entries)
            try:
                self.set_page_content(
                    gallery_page, new_content, comment, base=page['base'],
                    start=page['start'], create=page['text'] is None)
                return
            except EditConflict as e:
                if attempt == tries:
                    raise Exception(
                        f'Gallery "{gallery_page}" kept changing while it '
                        f'was being updated ({e}). The uploads are fine; '
                        f'add the files to the gallery by hand.') from e
                self.log.warning(
                    'Gallery "%s" was changed by someone else meanwhile - '
                    'reading it again (%d/%d).', gallery_page, attempt,
                    tries - 1)


# ── Upload worker thread ───────────────────────────────────────────────────────
