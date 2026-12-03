"""Campaigns from Commons (0.19.3).

The upload campaigns of Commons (pages "Campaign:<name>", a JSON each) already
say what a campaign sets: the categories, the templates added to every file,
the licence. Cammello reads them instead of keeping a second copy by hand,
and writes each one as an ordinary .cammello file into workflows.d - so
sorting, hiding of old ones, editing and deleting all work as for any other
campaign.

Which campaigns are on offer is decided by a LIST PAGE on Commons that the
maintainer keeps (LIST_PAGE, one campaign per bullet). The user then ticks
which of them should appear in the dropdown.

What the JSON does not know - the event ("created during", P10408) and its
date - comes from Wikidata: the item whose Commons category (P373) is the
campaign's first category. Exactly one item -> its Q-number; none or several
-> the field stays empty and a note says so.

No Qt in here. Every network call has a timeout and failures become
SyncError / a message in the result; nothing here raises into the GUI.
"""
import json
import os
import re

import requests

from . import workflow_config
from .constants import WD_USER_AGENT

COMMONS_API = 'https://commons.wikimedia.org/w/api.php'
WIKIDATA_SPARQL = 'https://query.wikidata.org/sparql'
LIST_PAGE = 'Commons:Cammello/campaigns'
TRACKING_PREFIX = 'Uploaded via Campaign:'
TIMEOUT = 25
MAX_JSON_BYTES = 200 * 1024
# The first line of a file written here. Only such files are ever replaced
# or removed by this module - a file the user made or edited is not touched.
MARK = '# cammello-commons-campaign:'

# Commons licence ids of a campaign -> the wikitext Cammello puts in the
# "Licence" field. Anything else is left alone (Cammello keeps its default).
LICENSE_TEMPLATES = {
    'cc-by-sa-4.0': '{{Cc-by-sa-4.0}}',
    'cc-by-4.0': '{{Cc-by-4.0}}',
    'cc-zero': '{{Cc-zero}}',
}
DEFAULT_LICENSE = 'cc-by-sa-4.0'


class SyncError(Exception):
    """A readable reason, shown to the user."""


# ── network ──────────────────────────────────────────────────────────────

def _session():
    s = requests.Session()
    s.headers['User-Agent'] = WD_USER_AGENT
    return s


def _get_json(session, url, params):
    try:
        r = session.get(url, params=params, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise SyncError(f'no connection to {url.split("/")[2]}: {e}')
    if r.status_code != 200:
        raise SyncError(f'{url.split("/")[2]}: HTTP {r.status_code}')
    if len(r.content) > 5 * 1024 * 1024:
        raise SyncError(f'{url.split("/")[2]}: answer too large')
    try:
        return r.json()
    except ValueError:
        raise SyncError(f'{url.split("/")[2]}: not a JSON answer')


def page_text(title, session=None):
    """The wikitext/JSON text of a Commons page, or None if it is missing."""
    session = session or _session()
    data = _get_json(session, COMMONS_API, {
        'action': 'query', 'format': 'json', 'formatversion': '2',
        'prop': 'revisions', 'rvprop': 'content', 'rvslots': 'main',
        'titles': title})
    pages = (data.get('query') or {}).get('pages') or []
    if not pages or pages[0].get('missing') or pages[0].get('invalid'):
        return None
    revs = pages[0].get('revisions') or []
    if not revs:
        return None
    slot = (revs[0].get('slots') or {}).get('main') or {}
    text = slot.get('content')
    return text if isinstance(text, str) else None


def page_exists(title, session=None):
    session = session or _session()
    data = _get_json(session, COMMONS_API, {
        'action': 'query', 'format': 'json', 'formatversion': '2',
        'titles': title})
    pages = (data.get('query') or {}).get('pages') or []
    return bool(pages) and not pages[0].get('missing') \
        and not pages[0].get('invalid')


def wikidata_event(category, session=None):
    """(qid, 'YYYY-MM-DD' or None, note) for the item whose Commons category
    (P373) is `category`. Start time (P580) wins over point in time (P585)."""
    session = session or _session()
    quoted = category.replace('\\', '\\\\').replace('"', '\\"')
    query = ('SELECT ?item ?start ?point WHERE { '
             f'?item wdt:P373 "{quoted}". '
             'OPTIONAL { ?item wdt:P580 ?start } '
             'OPTIONAL { ?item wdt:P585 ?point } } LIMIT 5')
    data = _get_json(session, WIKIDATA_SPARQL,
                     {'query': query, 'format': 'json'})
    rows = (data.get('results') or {}).get('bindings') or []
    items = {}
    for row in rows:
        uri = (row.get('item') or {}).get('value', '')
        m = re.search(r'/(Q\d+)$', uri)
        if not m:
            continue
        cur = items.setdefault(m.group(1), [])
        for k in ('start', 'point'):
            v = (row.get(k) or {}).get('value', '')
            if re.match(r'^\d{4}-\d{2}-\d{2}', v):
                cur.append((0 if k == 'start' else 1, v[:10]))
    if len(items) == 1:
        qid, dates = next(iter(items.items()))
        dates.sort()
        return qid, (dates[0][1] if dates else None), ''
    if not items:
        return None, None, (f'no Wikidata item has the Commons category '
                            f'"{category}" - "created during" stays empty')
    return None, None, (f'several Wikidata items have the Commons category '
                        f'"{category}" ({", ".join(sorted(items))}) - '
                        f'"created during" stays empty')


# ── the list page ────────────────────────────────────────────────────────

_LINK_RE = re.compile(r'\[\[\s*:?\s*([^\]|#]+?)\s*(?:\|[^\]]*)?\]\]')


_CAMPAIGN_LINK_RE = re.compile(
    r'\[\[\s*:?\s*Campaign\s*:\s*([^\]|#]+?)\s*(?:\|[^\]]*)?\]\]', re.I)


def parse_list(text):
    """Campaign names from the wikitext of the list page.

    Any link [[Campaign:Name]] counts, wherever it stands (bullet, table,
    running text; HTML comments and <nowiki> are ignored). A bullet or
    numbered line without such a link names a campaign in plain text
    ("Name" or "Campaign:Name"). In page order, without duplicates."""
    text = re.sub(r'<!--.*?-->', '', text or '', flags=re.S)
    text = re.sub(r'<nowiki>.*?</nowiki>', '', text, flags=re.S | re.I)
    names = []

    def add(name):
        name = re.sub(r'^Campaign\s*:\s*', '', name.strip(),
                      flags=re.I).strip().replace('_', ' ')
        if name and name not in names:
            names.append(name)

    for line in text.splitlines():
        found = list(_CAMPAIGN_LINK_RE.finditer(line))
        for m in found:
            add(m.group(1))
        if found:
            continue
        line = line.strip()
        if not line or line[0] not in '*#':
            continue
        body = line.lstrip('*# ').strip()
        m = _LINK_RE.search(body)
        add(m.group(1) if m else body)
    return names


def fetch_list(session=None):
    """The campaign names of the list page. SyncError if it is missing."""
    text = page_text(LIST_PAGE, session)
    if text is None:
        raise SyncError(f'The list page "{LIST_PAGE}" does not exist (yet).')
    names = parse_list(text)
    if not names:
        raise SyncError(f'The list page "{LIST_PAGE}" names no campaign. '
                        f'Write one per line: * [[Campaign:Name]]')
    return names


# ── one campaign -> a .cammello file ─────────────────────────────────────

def slug(name):
    s = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
    return s or 'campaign'


def _strs(value):
    return [v.strip() for v in value if isinstance(v, str) and v.strip()] \
        if isinstance(value, list) else []


def title_of(cfg, fallback):
    """The campaign's title for the dropdown, from display.headerLabel.

    On Commons that label is usually a template call such as
    {{WikiPortraits Upload Campaign|Dakar Biennial 2026}}: the last
    positional argument is the title. Plain text is taken as it is; links
    and bold/italic marks are reduced to their text. Anything unusable (or
    nothing) gives `fallback`, the page name."""
    display = cfg.get('display') if isinstance(cfg, dict) else None
    label = display.get('headerLabel') if isinstance(display, dict) else None
    if not isinstance(label, str):
        return fallback
    text = label.strip()
    m = re.fullmatch(r'\{\{([^{}]*)\}\}', text)
    if m:
        args = [a.strip() for a in m.group(1).split('|')[1:]]
        args = [a for a in args if a and '=' not in a.split('{{')[0]]
        text = args[-1] if args else ''
    text = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', text)
    text = re.sub(r"'{2,}", '', text)
    text = re.sub(r'<[^>]*>', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    if not text or '{{' in text or '}}' in text or len(text) > 120:
        return fallback
    return text


def build(name, cfg, qid=None, date=None, tracking=False, notes=None):
    """The workflow dict (what the file will say) for campaign `name`
    from its parsed JSON `cfg`. `notes` collects what was not carried over."""
    notes = notes if notes is not None else []
    if not isinstance(cfg, dict):
        raise SyncError('the campaign page is not a JSON object')
    defaults = cfg.get('defaults') if isinstance(cfg.get('defaults'),
                                                 dict) else {}
    auto = cfg.get('autoAdd') if isinstance(cfg.get('autoAdd'), dict) else {}
    cats = []
    for c in _strs(defaults.get('categories')) + _strs(auto.get('categories')):
        if c not in cats:
            cats.append(c)
    if tracking:
        cats.append(TRACKING_PREFIX + name)
    wikitext = auto.get('wikitext')
    templates = wikitext.strip() if isinstance(wikitext, str) else ''
    lic = None
    licensing = cfg.get('licensing') if isinstance(cfg.get('licensing'),
                                                   dict) else {}
    own = licensing.get('ownWork') if isinstance(licensing.get('ownWork'),
                                                 dict) else {}
    listed = _strs(own.get('licenses'))
    if listed and licensing.get('ownWorkDefault', 'choice') != 'notown':
        first = listed[0]
        if first in LICENSE_TEMPLATES and first != DEFAULT_LICENSE:
            lic = LICENSE_TEMPLATES[first]
        elif first not in LICENSE_TEMPLATES:
            notes.append(f'licence "{first}" is not known to Cammello - '
                         f'left at its default')
    for key in ('description', 'caption', 'lat', 'lon'):
        if defaults.get(key) not in (None, ''):
            notes.append(f'defaults.{key} is not carried over')
    if cfg.get('fields'):
        notes.append('custom input fields ("fields") are not carried over')
    if cfg.get('enabled') is False:
        notes.append('the campaign is switched off on Commons')
    sets = {}
    if templates:
        sets['templates'] = templates
    if cats:
        sets['categories'] = '; '.join(cats)
    if qid:
        sets['created_during'] = qid
    if lic:
        sets['license'] = lic
    return {'key': 'commons-' + slug(name), 'name': title_of(cfg, name),
            'date': date,
            'set': sets, 'source': name}


def _q(value):
    return json.dumps(value, ensure_ascii=False)


def render(wf, today=None):
    """The text of the .cammello file for workflow dict `wf` (from build)."""
    import datetime
    today = today or datetime.date.today()
    lines = [
        f'{MARK} {wf["source"]}',
        f'# Written by Cammello from the Commons page "Campaign:{wf["source"]}"'
        f' on {today.isoformat()}.',
        '# Edit freely: this file is only replaced when you pick the campaign',
        '# again in "Campaigns from Commons".',
        '',
        '[[workflow]]',
        f'key  = {_q(wf["key"])}',
        f'name = {_q(wf["name"])}',
    ]
    if wf.get('date'):
        lines.append(f'date = {_q(wf["date"])}')
    lines += ['hide_fields = []', 'show_fields = []', '', '  [workflow.set]']
    for k, v in wf['set'].items():
        lines.append(f'  {k} = {_q(v)}')
    return '\n'.join(lines) + '\n'


def fetch_one(name, session=None):
    """Fetch and convert one campaign. Returns a result dict:
    {name, ok, error, notes, wf, text}."""
    session = session or _session()
    res = {'name': name, 'ok': False, 'error': '', 'notes': [], 'wf': None,
           'text': ''}
    try:
        raw = page_text('Campaign:' + name, session)
        if raw is None:
            raise SyncError(f'the page "Campaign:{name}" does not exist')
        if len(raw.encode('utf-8')) > MAX_JSON_BYTES:
            raise SyncError('the campaign page is too large')
        try:
            cfg = json.loads(raw)
        except ValueError as e:
            raise SyncError(f'the campaign page is not valid JSON: {e}')
        first = ''
        if isinstance(cfg, dict) and isinstance(cfg.get('defaults'), dict):
            cats = _strs(cfg['defaults'].get('categories'))
            first = cats[0] if cats else ''
        qid = date = None
        if first:
            try:
                qid, date, note = wikidata_event(first, session)
                if note:
                    res['notes'].append(note)
            except SyncError as e:
                res['notes'].append(f'Wikidata: {e} - "created during" '
                                    f'stays empty')
        else:
            res['notes'].append('the campaign has no default category - '
                                '"created during" stays empty')
        tracking = False
        try:
            tracking = page_exists('Category:' + TRACKING_PREFIX + name,
                                   session)
        except SyncError:
            pass
        wf = build(name, cfg, qid, date, tracking, res['notes'])
        res['wf'] = wf
        res['text'] = render(wf)
        # The same parser Cammello uses for every file: never write
        # something it would reject.
        _e, _w, err = workflow_config._parse_bytes(
            res['text'].encode('utf-8'), name)
        if err:
            raise SyncError(err)
        res['ok'] = True
    except SyncError as e:
        res['error'] = str(e)
    return res


# ── what is installed ────────────────────────────────────────────────────

def installed():
    """{campaign name: file name} of the files this module wrote."""
    out = {}
    folder = workflow_config.extras_dir()
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return out
    for fn in names:
        if not fn.lower().endswith(workflow_config.EXT):
            continue
        try:
            with open(os.path.join(folder, fn), encoding='utf-8') as fh:
                first = fh.readline().strip()
        except (OSError, UnicodeDecodeError):
            continue
        if first.startswith(MARK):
            out[first[len(MARK):].strip()] = fn
    return out


def file_name(name):
    return workflow_config.safe_name('commons_' + slug(name))


def install(result):
    """Write a fetched campaign into workflows.d. Replaces the file this
    module wrote before for it; a file of the same name that is NOT ours is
    left alone. Returns (file name, error)."""
    if not result.get('ok'):
        return None, result.get('error') or 'nothing to write'
    fn = file_name(result['name'])
    dest = os.path.join(workflow_config.extras_dir(), fn)
    if os.path.exists(dest) and installed().get(result['name']) != fn:
        return None, f'{fn} exists and is not from Commons - not replaced'
    tmp = dest + '.part'
    try:
        os.makedirs(workflow_config.extras_dir(), exist_ok=True)
        with open(tmp, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(result['text'])
        os.replace(tmp, dest)
    except OSError as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return None, str(e)
    remember_written(result['name'], result['text'])
    return fn, None


def remove(name):
    """Delete the file this module wrote for `name`. True if one was."""
    fn = installed().get(name)
    if not fn:
        return False
    try:
        os.remove(os.path.join(workflow_config.extras_dir(), fn))
    except OSError:
        return False
    remember_declined(name)
    return True


# ── at start (0.19.4) ────────────────────────────────────────────────────
#
# The list page is the maintainer's choice of what to offer, so at start
# Cammello adds what is new on it and refreshes what it wrote earlier and
# the user did not touch. Two things are remembered in STATE_FILE (beside
# workflows.toml): `declined` - campaigns the user unticked or removed, which
# never come back by themselves - and `hashes` - what each written file
# said, so a file that was edited since is left alone.

STATE_FILE = 'commons_campaigns.json'
ENV_NO_AUTO = 'CAMMELLO_NO_CAMPAIGNS'


def _state_path():
    return os.path.join(os.path.dirname(workflow_config.path()), STATE_FILE)


def load_state():
    try:
        with open(_state_path(), encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    declined = data.get('declined')
    hashes = data.get('hashes')
    return {'declined': [d for d in declined if isinstance(d, str)]
            if isinstance(declined, list) else [],
            'hashes': {k: v for k, v in hashes.items()
                       if isinstance(k, str) and isinstance(v, str)}
            if isinstance(hashes, dict) else {}}


def save_state(state):
    path = _state_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + '.part'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(state, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except OSError:
        pass


def _hash_of(text):
    import hashlib
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def remember_written(name, text):
    """Record what was written for `name`; ticking again lifts a decline."""
    st = load_state()
    st['hashes'][name] = _hash_of(text)
    if name in st['declined']:
        st['declined'].remove(name)
    save_state(st)


def remember_declined(name):
    """The user unticked / removed `name`: do not bring it back by itself."""
    st = load_state()
    st['hashes'].pop(name, None)
    if name not in st['declined']:
        st['declined'].append(name)
    save_state(st)


def lift_decline(name):
    st = load_state()
    if name in st['declined']:
        st['declined'].remove(name)
        save_state(st)


def _file_unchanged(name, fn, st):
    want = st['hashes'].get(name)
    if not want:
        return False
    try:
        with open(os.path.join(workflow_config.extras_dir(), fn),
                  encoding='utf-8') as fh:
            return _hash_of(fh.read()) == want
    except (OSError, UnicodeDecodeError):
        return False


def auto_sync(session=None):
    """Add the new campaigns of the list page, refresh untouched ones.
    Never raises. -> {'added': [...], 'refreshed': [...], 'problems': [...]}
    ('problems' holds one line per thing that did not work)."""
    out = {'added': [], 'refreshed': [], 'problems': []}
    try:
        session = session or _session()
        names = fetch_list(session)
    except SyncError as e:
        out['problems'].append(str(e))
        return out
    st = load_state()
    have = installed()
    for name in names:
        if name in st['declined']:
            continue
        fn = have.get(name)
        if fn is None:
            todo = 'added'
        elif _file_unchanged(name, fn, st):
            todo = 'refreshed'
        else:
            continue            # edited by the user: theirs
        res = fetch_one(name, session)
        if not res['ok']:
            out['problems'].append(f'{name}: {res["error"]}')
            continue
        # The date line of the header changes every day; compare what the
        # file SETS, not its header, so an unchanged campaign is not
        # reported as refreshed every start.
        if todo == 'refreshed' and _body(res['text']) == _body_of_file(fn):
            continue
        written, err = install(res)
        if written:
            out[todo].append(name)
        else:
            out['problems'].append(f'{name}: {err}')
    return out


def _body(text):
    return '\n'.join(line for line in text.splitlines()
                     if not line.startswith('# Written by Cammello'))


def _body_of_file(fn):
    try:
        with open(os.path.join(workflow_config.extras_dir(), fn),
                  encoding='utf-8') as fh:
            return _body(fh.read())
    except (OSError, UnicodeDecodeError):
        return None


def auto_sync_enabled():
    """Only in the real user folder (same rule as the seeding): tests and
    CAMMELLO_WORKFLOWS never touch the network."""
    return (not os.environ.get(ENV_NO_AUTO)
            and workflow_config.path() == os.path.join(
                workflow_config.user_dir(), workflow_config.FILENAME))
