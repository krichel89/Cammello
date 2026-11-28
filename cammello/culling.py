"""Culling data model: folder scan, RAW+JPEG pairing, ratings, color labels,
XMP/sidecar I/O and filtering. NO GUI in here - everything is headless
testable. The viewer (Phase 1b) sits on top of this.

Storage follows the concept document:
  * ratings and labels are standard XMP (Xmp.xmp.Rating / Xmp.xmp.Label),
  * RAW files are NEVER touched - a .xmp sidecar next to the RAW carries the
    metadata (existing Lightroom sidecars are amended, not replaced),
  * JPEGs get the XMP embedded,
  * RAW+JPEG pairs are one item; writes go to sidecar AND JPEG so both stay
    consistent,
  * reject is Rating = -1 (Lightroom/Bridge convention),
  * color labels are localized TEXT; reading matches against all configured
    label sets, writing uses the active set.
"""
import html
import logging
import os
import queue
import re
import shutil
import threading
import time

from .constants import *

# NOTE (0.12.6): this module no longer imports pyexiv2 at all. Ratings and
# labels are read as text and written as text (sidecar XML / JPEG APP1
# segment), so exiv2 cannot take the culling workflow down.

# ── XMP rating/label reading WITHOUT pyexiv2 ────────────────────────────────
#
# The folder scan must never call pyexiv2. exiv2 crashes hard (uncatchable
# Windows access violation) somewhere in the scan - not reproducible in
# isolation (pyexiv2 alone, Qt alone, and pyexiv2+Qt interleaved single-thread
# all pass), so the trigger is some combination we could not pin down. Rather
# than keep chasing it, the read path avoids the native library entirely:
# rating (xmp:Rating) and colour label (xmp:Label) are plain XMP, which is XML
# text. In a sidecar the whole file is that XML; in a JPEG it sits in an APP1
# XMP packet as UTF-8 text. Both are found by locating the <x:xmpmeta> block in
# the raw bytes and matching the two tags (attribute form, as Photo Mechanic /
# Lightroom write, and element form). Writing is pure Python too (write_item_
# metadata), but that is user-triggered and one file at a time, not the scan.

_XMP_META_START = b'<x:xmpmeta'
_XMP_META_END = b'</x:xmpmeta>'
_RE_RATING_ATTR = re.compile(r'xmp:Rating\s*=\s*"(-?\d+(?:\.\d+)?)"')
_RE_RATING_ELEM = re.compile(r'<xmp:Rating>\s*(-?\d+(?:\.\d+)?)\s*</xmp:Rating>')
_RE_LABEL_ATTR = re.compile(r'xmp:Label\s*=\s*"([^"]*)"')
_RE_LABEL_ELEM = re.compile(r'<xmp:Label>\s*([^<]*?)\s*</xmp:Label>')


# The XMP APP1 packet of a JPEG sits in the header segments, i.e. before the
# compressed image data; a bounded read of the file head finds it without
# pulling a 20+ MB camera JPEG fully into memory (the metadata scan of a
# 3000-image card was dominated by exactly that I/O).
#
# 0.12.9: the head read is a LADDER, not one 4 MB gulp. A JPEG APP1 segment
# is at most 64 KiB, and cameras write EXIF + XMP within the first ~100 KiB,
# so the first rung (192 KiB) settles virtually every file; measured on
# 20 MB JPEGs the scan read dropped ~20x. Across a 3000-image card that is
# the difference between ~0.6 GB and ~12 GB pulled off the card reader.
# The 4 MiB rung and the final full read keep correctness unchanged for
# exotic layouts (XMP behind an oversized MPF/preview block, sidecars are
# settled by rung one anyway).
_XMP_HEAD_LADDER = (192 * 1024, 4 * 1024 * 1024)
# Backwards-compatible alias (tests referenced the old name).
_XMP_HEAD_BYTES = _XMP_HEAD_LADDER[-1]


def _xmp_block_complete(data):
    return _XMP_META_START in data and _XMP_META_END in data


def _read_rating_label_text(path):
    """Return (rating_str_or_None, label_str_or_None) by reading the XMP as
    text. No native library. Works for .xmp sidecars and for JPEGs with an
    embedded XMP packet. Returns (None, None) if the file has no XMP or cannot
    be read."""
    try:
        with open(path, 'rb') as f:
            requested = _XMP_HEAD_LADDER[0]
            data = f.read(requested)
            for rung in _XMP_HEAD_LADDER[1:]:
                # Stop climbing when the file is exhausted (the previous read
                # came back short) or the block is already in hand.
                if len(data) < requested or _xmp_block_complete(data):
                    break
                data += f.read(rung - len(data))
                requested = rung
            if (len(data) == _XMP_HEAD_LADDER[-1]
                    and not _xmp_block_complete(data)):
                data += f.read()   # rare: XMP starts or ends beyond the head
    except OSError:
        return None, None
    i = data.find(_XMP_META_START)
    if i < 0:
        return None, None
    j = data.find(_XMP_META_END, i)
    block = data[i:j + len(_XMP_META_END)] if j >= 0 else data[i:]
    text = block.decode('utf-8', 'replace')
    rating = None
    m = _RE_RATING_ATTR.search(text) or _RE_RATING_ELEM.search(text)
    if m:
        rating = m.group(1)
    label = None
    m = _RE_LABEL_ATTR.search(text) or _RE_LABEL_ELEM.search(text)
    if m:
        # 0.18.34: the label is XML text - "&amp;" in the file is "&" for
        # the user. Written back escaped again by _patch_xmp_text.
        label = html.unescape(m.group(1))
    return rating, label

# ── Pure-Python XMP sidecar writer (0.12.6 fix) ──────────────────────────────
#
# pyexiv2 crashes on Windows/Python 3.14 even when opening a harmless .xmp
# file (confirmed 2026-07-18: three consecutive NativeCrash on sidecar
# writes). Since a sidecar is plain XML text — not a binary image container —
# we can write it without any native library. Rating and Label are the only
# two fields Cammello's culling module writes; both live in the xmp: namespace
# and are stored as attributes on the rdf:Description element (the compact
# form that Lightroom, Photo Mechanic and darktable all read).

_NS_XMP = 'xmlns:xmp="http://ns.adobe.com/xap/1.0/"'

_RE_XMP_NS = re.compile(r'xmlns:xmp\s*=\s*"[^"]*"')
_RE_DESC_OPEN = re.compile(r'(<rdf:Description\b.*?)(/>|>)', re.S)


# 0.18.34: the ELEMENT form (<xmp:Rating>2</xmp:Rating>), which the reader
# above accepts. Left in place next to the attribute this writer sets, it
# made the same property appear twice - and the Adobe XMP Toolkit (Lightroom,
# exiv2) then rejects the WHOLE packet: "Duplicate property or field node",
# develop settings included.
_RE_RATING_ELEM_ANY = re.compile(
    r'\s*(?:<xmp:Rating\b[^>]*/>|<xmp:Rating\b[^>]*>.*?</xmp:Rating>)', re.S)
_RE_LABEL_ELEM_ANY = re.compile(
    r'\s*(?:<xmp:Label\b[^>]*/>|<xmp:Label\b[^>]*>.*?</xmp:Label>)', re.S)


def _xml_attr(value):
    """Text escaped for a double-quoted XML attribute."""
    return (str(value).replace('&', '&amp;').replace('<', '&lt;')
            .replace('>', '&gt;').replace('"', '&quot;'))


def _patch_xmp_text(text, rating, label):
    """Return the XMP packet with xmp:Rating / xmp:Label set (or removed).

    Shared by the sidecar and the embedded-JPEG writer. Everything else in
    the packet - whatever Lightroom, Photo Mechanic or the camera wrote -
    is preserved untouched.
    """
    # 0.18.34: drop an element form first; the attribute below replaces it.
    text = _RE_RATING_ELEM_ANY.sub('', text)
    text = _RE_LABEL_ELEM_ANY.sub('', text)
    # Ensure the xmp namespace is declared on rdf:Description.
    if 'xmlns:xmp=' not in text:
        text = _RE_DESC_OPEN.sub(lambda m: m.group(1) + ' ' + _NS_XMP + m.group(2), text, count=1)

    # Update or insert the xmp:Rating attribute.
    if rating is not None and rating != 0:
        val = str(int(rating))
        if 'xmp:Rating=' in text:
            text = _RE_RATING_ATTR.sub(lambda _m: f'xmp:Rating="{val}"', text)
        else:
            text = _RE_DESC_OPEN.sub(lambda m: m.group(1) + f' xmp:Rating="{val}"' + m.group(2), text, count=1)
    else:
        # Remove Rating entirely (0 = unrated in Lightroom).
        text = re.sub(r'\s*xmp:Rating\s*=\s*"[^"]*"', '', text)

    # Update or insert the xmp:Label attribute.
    if label:
        # 0.18.34: escaped - a label with "&" or a quote broke the packet.
        attr = f'xmp:Label="{_xml_attr(label)}"'
        if 'xmp:Label=' in text:
            text = _RE_LABEL_ATTR.sub(lambda _m: attr, text)
        else:
            text = _RE_DESC_OPEN.sub(lambda m: m.group(1) + ' ' + attr + m.group(2), text, count=1)
    else:
        text = re.sub(r'\s*xmp:Label\s*=\s*"[^"]*"', '', text)

    return text


# Names Windows reserves regardless of extension. The app also targets
# Windows, so a Mac-side rename to one of these would produce a file the
# other platform cannot even open (0.14.1).
_WINDOWS_RESERVED = {'con', 'prn', 'aux', 'nul',
                     *(f'com{i}' for i in range(1, 10)),
                     *(f'lpt{i}' for i in range(1, 10))}


#: Scopes for group_paths(). SCOPE_GROUP is the 0.18.2 behaviour and stays
#: the default; SCOPE_RAW is Harald's 0.18.5 request ("Option nur RAW +
#: Sidecar statt der ganzen Gruppe").
SCOPE_GROUP = 'group'
SCOPE_RAW = 'raw'

#: Sort orders for scan_folder().
ORDER_NAME = 'name'
ORDER_TIME = 'time'
#: 0.18.11. Harald asked whether sorting by capture time costs anything.
#: This uses the FILE TIME, not EXIF, and that is the whole point: the file
#: time comes out of the directory entry that the scan reads anyway, so it
#: costs a stat per file - measured at 3 ms against 0.6 ms for 1600 files.
#: Reading DateTimeOriginal would mean opening every CR3 on the card, which
#: is precisely the cost Harald complained about in 0.18.4.
#:
#: On a card the two are the same thing: the camera stamps the file as it
#: writes it. They part company when a file has been rewritten since - some
#: copy tools do not carry the time over. Cammello's own copy and move do
#: (shutil.copy2 / shutil.move).


def group_paths(item, scope=SCOPE_GROUP):
    """Every file that belongs to one strip entry: RAW, JPEG and sidecar.

    0.18.2, for MOVING. Copying may honour the pair selector - taking only
    the JPEG of a pair leaves the original where it is and nothing is lost.
    Moving may not: carrying off half a pair leaves a RAW without its JPEG
    (or the other way round) and an .xmp that describes a file which is no
    longer beside it. So a move took the whole group, always.

    0.18.5 turns that from a rule into a CHOICE, because Harald asked for
    "RAW + sidecar only": with scope=SCOPE_RAW the JPEG of a pair stays
    behind. That is a deliberate half-pair, so it belongs in the dialog and
    not in the default. An entry with no RAW at all still yields its one
    file - dropping it silently would lose pictures rather than leave a
    partner behind, and there is no partner to leave.

    Order is RAW, JPEG, sidecar; missing parts are left out, and each path
    appears once even when a malformed item names the same file twice.
    """
    raw = getattr(item, 'raw_path', None)
    if scope == SCOPE_RAW:
        candidates = ((raw, getattr(item, 'sidecar_path', None)) if raw
                      else (getattr(item, 'display_path', None),
                            getattr(item, 'jpg_path', None),
                            getattr(item, 'sidecar_path', None)))
    else:
        candidates = (raw,
                      getattr(item, 'jpg_path', None),
                      getattr(item, 'display_path', None),
                      getattr(item, 'sidecar_path', None))
    out = []
    for path in candidates:
        if path and path not in out:
            out.append(path)
    return out


def move_collisions(paths, dest_dir):
    """Names in `paths` that already exist in `dest_dir`.

    A move that overwrote something would destroy two files at once - the
    one in the target folder and the only remaining copy of the source. The
    caller stops on any collision rather than skipping the file, because a
    partly moved group is worse than a move that did not happen.
    """
    clash = []
    for path in paths:
        name = os.path.basename(path)
        if os.path.exists(os.path.join(dest_dir, name)):
            clash.append(name)
    return clash


def rename_stem_problem(stem):
    """None if `stem` is a safe cross-platform file stem, else a short
    English reason code: 'reserved' (Windows device name) or 'trailing'
    (ends with a dot or space - Windows strips those silently). The GUI
    maps the code to a translated message."""
    if stem.lower() in _WINDOWS_RESERVED:
        return 'reserved'
    if stem != stem.rstrip('. '):
        return 'trailing'
    return None


_FORBIDDEN_STEM_CHARS = '/\\:*?"<>|'


def companion_paths(path):
    """`path` plus the files that belong to the same picture: same folder,
    same stem, and a RAW, JPEG or .xmp extension (0.18.32). Renaming one
    half of a RAW+JPEG pair, or a RAW without its sidecar, would tear the
    picture apart - the same rule as the culling tab's F2."""
    folder, name = os.path.split(path)
    stem = os.path.splitext(name)[0]
    found = [path]
    try:
        names = os.listdir(folder or '.')
    except OSError:
        return found
    ok = RAW_EXTENSIONS | PICTURE_EXTENSIONS | {'.xmp'}
    for other in sorted(names):
        base, ext = os.path.splitext(other)
        full = os.path.join(folder, other)
        if (base == stem and ext.lower() in ok
                and os.path.normcase(full) != os.path.normcase(path)):
            found.append(full)
    return found


def plan_disk_renames(entries):
    """entries: [(path, new_stem)] -> (plan, problems).

    plan = [(old, new)] for the picture of every entry; problems = list of
    (code, name) with code in 'chars', 'reserved', 'trailing', 'empty',
    'clash' (target exists and is not part of this batch), 'twice' (two
    pictures get the same name). Nothing is touched here. Entries whose
    stem does not change are left out."""
    plan, problems = [], []
    olds = set()
    news = {}
    for path, new_stem in entries:
        new_stem = (new_stem or '').strip()
        stem = os.path.splitext(os.path.basename(path))[0]
        if new_stem == stem:
            continue
        if not new_stem:
            problems.append(('empty', stem))
            continue
        if any(ch in new_stem for ch in _FORBIDDEN_STEM_CHARS):
            problems.append(('chars', new_stem))
            continue
        reason = rename_stem_problem(new_stem)
        if reason:
            problems.append((reason, new_stem))
            continue
        folder = os.path.dirname(path)
        for old in companion_paths(path):
            new = os.path.join(folder, new_stem + os.path.splitext(old)[1])
            key = os.path.normcase(new)
            if key in news and news[key] != os.path.normcase(old):
                problems.append(('twice', os.path.basename(new)))
                continue
            if (old, new) in plan:
                continue                # the other half of a pair, too
            news[key] = os.path.normcase(old)
            olds.add(os.path.normcase(old))
            plan.append((old, new))
    for old, new in plan:
        key = os.path.normcase(new)
        if key in olds:
            continue                    # a name freed by this very batch
        if os.path.exists(new):
            try:
                if os.path.samefile(old, new):
                    continue            # case-only change of the file itself
            except OSError:
                pass
            problems.append(('clash', os.path.basename(new)))
    return plan, problems


def execute_disk_renames(plan):
    """Carry out a plan from plan_disk_renames. -> list of (old, new) done.

    Raises OSError after putting back everything that had moved. When a
    new name equals another file's old name (a batch that shifts names
    along) every file first goes to a temporary name, so nothing is
    overwritten on the way."""
    olds = {os.path.normcase(o) for o, _n in plan}
    overlap = any(os.path.normcase(n) in olds and
                  os.path.normcase(n) != os.path.normcase(o)
                  for o, n in plan)
    done = []                           # (from, to) of every os.rename made
    try:
        if overlap:
            staged = []
            for i, (old, new) in enumerate(plan):
                tmp = os.path.join(os.path.dirname(old),
                                   f'.cammello-rename-{os.getpid()}-{i}.tmp')
                os.rename(old, tmp)
                done.append((old, tmp))
                staged.append((tmp, new))
            for tmp, new in staged:
                os.rename(tmp, new)
                done.append((tmp, new))
        else:
            for old, new in plan:
                os.rename(old, new)
                done.append((old, new))
    except OSError:
        for src, dst in reversed(done):
            try:
                os.rename(dst, src)
            except OSError:
                pass
        raise
    return list(plan)


def read_xmp_text(path):
    """An existing XMP file as text - strictly UTF-8 (0.18.34).

    errors='replace' used to turn every byte that is not UTF-8 into U+FFFD
    and write the damage back. A file that does not decode is refused
    instead (ValueError) and stays as it is.
    """
    with open(path, 'rb') as f:
        data = f.read()
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError as e:
        raise ValueError(f'{os.path.basename(path)} is not UTF-8 text - '
                         f'left unchanged ({e.reason} at byte {e.start})') \
            from None


def write_text_atomic(path, text):
    """Write `text` through a temporary file and move it into place.

    0.18.34: a sidecar was opened with 'w' - truncated first, written
    second. Disk full or a crash in between left an empty or half sidecar,
    and with it the RAW's Lightroom develop settings were gone. Now the
    old file stays complete until the new one is.
    """
    tmp = path + '.cammello-tmp'
    try:
        with open(tmp, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
        if os.path.exists(path):
            try:
                shutil.copymode(path, tmp)
            except OSError:
                pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _write_xmp_sidecar(path, rating, label):
    """Write Rating and Label into a .xmp sidecar in pure Python.

    Creates the file from the skeleton when missing, amends an existing one.
    """
    if os.path.exists(path):
        text = read_xmp_text(path)
    else:
        text = _XMP_SKELETON
    write_text_atomic(path, _patch_xmp_text(text, rating, label))


# ── Embedded XMP in JPEG, in pure Python (0.12.6) ────────────────────────────
#
# A JPEG is a chain of marker segments; XMP lives in an APP1 segment whose
# payload starts with the Adobe namespace header. Rewriting that segment is
# plain byte surgery - no image data is touched and no native library is
# needed, which matters because exiv2 crashes the helper process on Harald's
# Windows for every single JPEG write.

_XMP_APP1_HEADER = b'http://ns.adobe.com/xap/1.0/\x00'
_APP1 = b'\xff\xe1'
_SOI = b'\xff\xd8'
_SOS = b'\xff\xda'
_MAX_SEGMENT = 65533          # 2 length bytes are part of the 65535 limit


def _jpeg_segments(data):
    """Yield (start, end, marker) for each marker segment up to SOS."""
    pos = 2                                   # skip SOI
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            return
        marker = data[pos:pos + 2]
        if marker == _SOS or marker == b'\xff\xd9':
            return
        length = int.from_bytes(data[pos + 2:pos + 4], 'big')
        yield pos, pos + 2 + length, marker
        pos += 2 + length


def _write_xmp_jpeg(path, rating, label):
    """Set xmp:Rating / xmp:Label in a JPEG's embedded XMP packet.

    Replaces an existing XMP APP1 segment, or inserts one after the leading
    APPn block when the file has none. Raises OSError/ValueError on a file
    that is not a readable JPEG.
    """
    with open(path, 'rb') as f:
        data = f.read()
    if not data.startswith(_SOI):
        raise ValueError('not a JPEG')

    xmp_start = xmp_end = None
    insert_at = 2
    for start, end, marker in _jpeg_segments(data):
        if marker == _APP1 and data[start + 4:start + 4 + len(_XMP_APP1_HEADER)] == _XMP_APP1_HEADER:
            xmp_start, xmp_end = start, end
            break
        if marker in (b'\xff\xe0', _APP1):   # APP0/APP1 (JFIF, Exif)
            insert_at = end

    if xmp_start is not None:
        packet = data[xmp_start + 4 + len(_XMP_APP1_HEADER):xmp_end]
        try:
            text = packet.decode('utf-8')
        except UnicodeDecodeError:
            # 0.18.34: never write a damaged packet back (see read_xmp_text)
            raise ValueError('embedded XMP is not UTF-8 - left unchanged') \
                from None
    else:
        text = _XMP_SKELETON

    text = _patch_xmp_text(text, rating, label)
    payload = _XMP_APP1_HEADER + text.encode('utf-8')
    if len(payload) + 2 > _MAX_SEGMENT:
        raise ValueError('XMP packet too large for one APP1 segment')
    segment = _APP1 + (len(payload) + 2).to_bytes(2, 'big') + payload

    if xmp_start is not None:
        out = data[:xmp_start] + segment + data[xmp_end:]
    else:
        out = data[:insert_at] + segment + data[insert_at:]

    tmp = path + '.cammello-tmp'
    with open(tmp, 'wb') as f:
        f.write(out)
    os.replace(tmp, path)


# ── File types ───────────────────────────────────────────────────────────────

RAW_EXTENSIONS = {'.cr3', '.cr2', '.crw', '.nef', '.nrw', '.arw', '.raf',
                  '.orf', '.rw2', '.dng', '.pef', '.srw', '.x3f'}
JPEG_EXTENSIONS = {'.jpg', '.jpeg'}
# 0.18.33: a PNG is a picture the culling view can show and annotate (a
# screenshot for a tutorial). It takes the JPEG's place in an entry
# (jpg_path), but is NOT a JPEG: no embedded XMP is written into it - its
# rating goes to an .xmp sidecar, like a RAW's.
PNG_EXTENSIONS = {'.png'}
PICTURE_EXTENSIONS = JPEG_EXTENSIONS | PNG_EXTENSIONS

# ── Shooting sessions ────────────────────────────────────────────────────────
#
# A festival session runs past midnight: the last frames of the opening gala
# carry the next day's date. Splitting at midnight would tear one evening in
# two, so the day starts at 4 in the morning. Decided with Harald.

DAY_START_HOUR = 4


def session_day(ts, start_hour=DAY_START_HOUR):
    """The calendar day a timestamp belongs to, as 'YYYY-MM-DD'.

    Anything before `start_hour` counts towards the day before. Local time,
    because that is the clock the photographer worked by. Returns '' for a
    timestamp of 0 - a card can report no time at all.
    """
    if not ts:
        return ''
    stamp = time.localtime(int(ts) - int(start_hour) * 3600)
    return time.strftime('%Y-%m-%d', stamp)


def day_counts(items, get_time, start_hour=DAY_START_HOUR):
    """[(day, count)] over the sessions found, oldest first, '' last.

    One helper for both callers - the camera picker now, the card filter
    next - so the day boundary never has to be written down twice.
    """
    counts = {}
    for item in items:
        day = session_day(get_time(item), start_hour)
        counts[day] = counts.get(day, 0) + 1
    named = sorted((d for d in counts if d))
    out = [(d, counts[d]) for d in named]
    if '' in counts:
        out.append(('', counts['']))
    return out


def size_text(num):
    """Bytes as a short human string. Base 1000, like the camera counts."""
    value = float(num or 0)
    for unit in ('B', 'kB', 'MB', 'GB'):
        if value < 1000 or unit == 'GB':
            if unit == 'B':
                return f'{int(value)} {unit}'
            return f'{value:.1f} {unit}'
        value /= 1000.0
    return f'{value:.1f} GB'                       # pragma: no cover


def item_info_text(item):
    """The line the grid shows under the file name when the i key is on.

    Time taken and size, both straight out of the scan - it stats every
    name anyway. No EXIF, so no RAW is opened for a full screen of
    thumbnails; the time is the file time, exactly as for ORDER_TIME.
    """
    parts = []
    if getattr(item, 'taken', 0):
        parts.append(time.strftime('%d.%m. %H:%M',
                                   time.localtime(item.taken)))
    if getattr(item, 'size', 0):
        parts.append(size_text(item.size))
    return '  ·  '.join(parts)


# ── Color label sets ─────────────────────────────────────────────────────────
#
# Lightroom stores the label as text and the text depends on the UI language /
# the active "color label set". A string outside the active set shows up as a
# white marker in LR, so writing must use the set the user's LR expects.
LABEL_SETS = {
    'en': ['Red', 'Yellow', 'Green', 'Blue', 'Purple'],
    'de': ['Rot', 'Gelb', 'Grün', 'Blau', 'Lila'],
}
LABEL_COLORS = ['#d33', '#dc3', '#3a3', '#36c', '#93c']   # UI swatches, index-aligned


def label_text(index, set_name):
    """Label text for color index 0-4 in the given set ('' for None/out of range)."""
    labels = LABEL_SETS.get(set_name) or []
    if index is None or not (0 <= index < len(labels)):
        return ''
    return labels[index]


def label_index(text, extra_sets=None):
    """Color index 0-4 for a label text, matched case-insensitively against
    ALL configured sets (so a German 'Rot' is recognized while the active set
    is English). Returns None for unknown/custom labels - the caller keeps the
    original text so nothing is destroyed on write."""
    if not text:
        return None
    t = text.strip().casefold()
    sets = dict(LABEL_SETS)
    if extra_sets:
        sets.update(extra_sets)
    for labels in sets.values():
        for i, name in enumerate(labels):
            if name.casefold() == t:
                return i
    return None


# ── Items and folder scan ────────────────────────────────────────────────────

class CullItem:
    """One picture = a RAW file, a JPEG, or a RAW+JPEG pair (same stem)."""

    __slots__ = ('stem', 'raw_path', 'jpg_path', 'rating', 'label',
                 'in_table', 'taken', 'size')

    def __init__(self, stem, raw_path=None, jpg_path=None):
        self.stem = stem
        self.raw_path = raw_path
        self.jpg_path = jpg_path
        self.rating = 0          # 0-5, -1 = reject
        self.label = ''          # raw label text as stored in XMP
        self.in_table = False    # badge: already in the upload table
        # 0.18.11: file time of the oldest file of this entry, for sorting
        # by when it was taken. NOT read from EXIF - see ORDER_TIME.
        self.taken = 0.0
        # 0.18.15: bytes of the whole entry - RAW plus JPEG for a pair. The
        # scan already stats every name for `taken`, so this is free.
        self.size = 0

    @property
    def display_path(self):
        """The file whose pixels are shown: the JPEG of a pair (it is already
        a full-size JPEG - cheaper than extracting the RAW preview)."""
        return self.jpg_path or self.raw_path

    @property
    def is_pair(self):
        return bool(self.raw_path and self.jpg_path)

    @property
    def sidecar_path(self):
        if self.raw_path:
            return os.path.splitext(self.raw_path)[0] + '.xmp'
        # A PNG-only entry (0.18.33): nothing can be written INTO a PNG
        # safely, so its rating lives in a sidecar next to it.
        if self.jpg_path and (os.path.splitext(self.jpg_path)[1].lower()
                              in PNG_EXTENSIONS):
            return os.path.splitext(self.jpg_path)[0] + '.xmp'
        return None

    @property
    def label_color_index(self):
        return label_index(self.label)

    def __repr__(self):
        return (f'CullItem({self.stem!r}, raw={bool(self.raw_path)}, '
                f'jpg={bool(self.jpg_path)}, rating={self.rating}, '
                f'label={self.label!r})')


def is_hidden_name(name):
    """A leading dot means the file is not meant to be seen (0.18.7).

    Harald: "Cammello findet da immer noch einige versteckte Dateien, die
    der Finder nicht findet, mit Punkt am Anfang." Those are macOS
    AppleDouble companions - a card that has been in a Mac carries a
    "._IMG_0001.CR3" next to every "IMG_0001.CR3", plus .Trashes and
    .Spotlight-V100. They have picture extensions, so the scan took them,
    and "._IMG_0001" is a DIFFERENT stem from "IMG_0001", so they arrived
    as extra entries with unreadable contents rather than merging.

    The test is the name, not the file system attribute: on Windows a dot
    file carries no hidden flag, and the AppleDouble files are the point.
    """
    return name.startswith('.')


def sort_items(items, order=ORDER_NAME):
    """Order a list of CullItems in place. Name is the default.

    The time order breaks ties on the stem, so two frames written in the
    same second keep the camera's numbering instead of jumping about
    between two scans.
    """
    if order == ORDER_TIME:
        items.sort(key=lambda i: (i.taken, i.stem.casefold(),
                                  (i.display_path or '').casefold()))
    else:
        items.sort(key=lambda i: (i.stem.casefold(),
                                  (i.display_path or '').casefold()))
    return items


def scan_folder(folder, report=None, recursive=False, order=ORDER_NAME):
    """Pair RAW+JPEG by identical stem (case-insensitive) and return
    CullItems sorted by stem. Filenames only; no file is opened.

    Flat by default. `recursive=True` walks subfolders as well (0.18.7),
    because a card is only flat inside one DCIM folder: a full card holds
    100EOSR5, 101EOSR5 and so on, and a card put straight into the reader
    should show all of them.

    Pairing is keyed by FOLDER AND STEM, not by stem alone. Within one
    folder the camera never repeats a number, but across two DCIM folders
    IMG_0001 exists twice, and merging those two would fold four files into
    one entry and silently hide a picture.

    Files whose name starts with a dot are skipped - see is_hidden_name().

    `report`: an optional dict that is FILLED IN with what the scan saw -
    see scan_report_text(). Added because "the folder has 200 pictures but
    only 40 show up" cannot be answered from the outside: the scan can only
    ever drop a file for an unknown extension, or fold several files into one
    entry because they share a stem, and nothing in the UI distinguished the
    two. Counting is cheap (names only, no file is opened), so the numbers
    are always collected and simply ignored when no dict is passed.
    """
    items = {}
    by_ext = {}
    listed = 0
    accepted = 0
    hidden = 0
    folders = []

    def entries(path):
        """(name, is_dir, mtime, size) for one folder. os.scandir carries the
        time along with the name, so ordering by when a picture was taken
        costs a stat and not a file read - 3 ms against 0.6 ms for 1600
        names, measured. The size rides along in the same stat (0.18.15)."""
        out = []
        with os.scandir(path) as it:
            for entry in it:
                try:
                    info = entry.stat(follow_symlinks=False)
                    mtime, size = info.st_mtime, info.st_size
                except OSError:
                    mtime, size = 0.0, 0
                out.append((entry.name, entry.is_dir(), mtime, size))
        return sorted(out)

    try:
        if recursive:
            stack = [folder]
            while stack:
                root = stack.pop()
                found = entries(root)
                folders.append((root, found))
                # Hidden folders are pruned here rather than counted: the
                # scan must not descend into .Trashes or .Spotlight-V100.
                stack.extend(os.path.join(root, name)
                             for name, is_dir, _m, _s in found
                             if is_dir and not is_hidden_name(name))
        else:
            folders.append((folder, entries(folder)))
    except OSError as exc:
        if report is not None:
            report.update({'error': str(exc), 'listed': 0, 'accepted': 0,
                           'items': 0, 'by_ext': {}, 'hidden': 0})
        return []
    for root, found in folders:
        for name, is_dir, mtime, size in found:
            if is_dir:
                # Folders are not names the user is missing pictures from,
                # so they stay out of the counts entirely.
                continue
            listed += 1
            if is_hidden_name(name):
                hidden += 1
                continue
            path = os.path.join(root, name)
            stem, ext = os.path.splitext(name)
            ext = ext.lower()
            by_ext[ext] = by_ext.get(ext, 0) + 1
            if ext not in RAW_EXTENSIONS and ext not in PICTURE_EXTENSIONS:
                continue
            accepted += 1
            key = (root.casefold(), stem.casefold())
            item = items.get(key)
            if item is None:
                item = items[key] = CullItem(stem)
                item.taken = mtime
            elif mtime and (not item.taken or mtime < item.taken):
                # The pair is one picture: the older of the two files is
                # when it was taken, whatever order they were written in.
                item.taken = mtime
            item.size += size
            if ext in RAW_EXTENSIONS:
                item.raw_path = path
            else:
                item.jpg_path = path
    out = sort_items(list(items.values()), order)
    if report is not None:
        report.update({'error': None, 'listed': listed, 'accepted': accepted,
                       'items': len(out), 'by_ext': by_ext, 'hidden': hidden})
    return out


def scan_report_text(report):
    """One log line explaining a scan result: how many names the folder
    listed, how many were picture files, how many entries came out, and the
    extension histogram. The histogram is the part that answers the question
    in practice - an unexpected extension (or a pile of hidden placeholder
    files from a cloud drive) shows up immediately."""
    if not report:
        return ''
    if report.get('error'):
        return f"scan failed: {report['error']}"
    hist = ', '.join(f'{e or "(no ext)"}={n}'
                     for e, n in sorted(report.get('by_ext', {}).items(),
                                        key=lambda kv: (-kv[1], kv[0])))
    hidden = report.get('hidden', 0)
    dropped = report['listed'] - report['accepted'] - hidden
    folded = report['accepted'] - report['items']
    return (f"{report['listed']} name(s) listed, {hidden} hidden (leading "
            f"dot), {report['accepted']} picture file(s), {dropped} skipped "
            f"(unknown extension), {folded} folded into pairs -> "
            f"{report['items']} entries; extensions: {hist}")


# ── XMP I/O ──────────────────────────────────────────────────────────────────

_XMP_SKELETON = ('<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
                 '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
                 '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
                 '<rdf:Description rdf:about=""/></rdf:RDF></x:xmpmeta>\n'
                 '<?xpacket end="w"?>')


def rating_label_for_path(path):
    """(rating, label_text) for ONE file path, without pyexiv2 (0.16.1).

    read_item_metadata() needs a CullItem, which only the culling module
    has. The upload list works with bare paths, so the filter bar needs
    this way in. Same precedence and same sources as read_item_metadata:
    an XMP sidecar next to the file wins over the file's own embedded XMP,
    and a RAW file is never opened.

    Returns (0, '') for anything unrated or unreadable - a file that cannot
    be read must look "unrated" to the filter, never raise.
    """
    stem, ext = os.path.splitext(path)
    sources = []
    sidecar = stem + '.xmp'
    if os.path.exists(sidecar):
        sources.append(sidecar)
    if ext.lower() in PICTURE_EXTENSIONS:
        sources.append(path)
    for src in sources:
        rating, label = _read_rating_label_text(src)
        if rating is None and label is None:
            continue
        try:
            value = int(float(rating)) if rating is not None else 0
        except (TypeError, ValueError):
            value = 0
        return max(-1, min(5, value)), label or ''
    return 0, ''


def read_item_metadata(item):
    """Fill item.rating / item.label from disk WITHOUT pyexiv2.

    Precedence: sidecar (the Photo Mechanic / Lightroom source of truth) >
    embedded XMP in the JPEG. The RAW file is never read - exiv2 crashes on
    some RAW formats and the scan avoids the native library entirely (see
    _read_rating_label_text). A RAW rated only in-camera, with no sidecar and
    no JPEG partner, reads as unrated.
    """
    sources = []
    sc = item.sidecar_path
    if sc and os.path.exists(sc):
        sources.append(sc)
    if item.jpg_path:
        sources.append(item.jpg_path)
    for src in sources:
        rating, label = _read_rating_label_text(src)
        if rating is None and label is None:
            continue
        # 0.12.7: CLAMP to the valid range. Harald hit a file that showed an
        # endless row of stars while its XMP said 1 - the exact cause could
        # not be reconstructed (the sidecar was overwritten before it could
        # be inspected), so this does two things: it makes any out-of-range
        # value harmless, and it writes the RAW string to the log so a
        # recurrence is diagnosable instead of merely visible.
        # -1 is "rejected", 0..5 are the stars; everything else is bogus.
        try:
            value = int(float(rating)) if rating is not None else 0
        except (TypeError, ValueError):
            logging.getLogger('Cammello').warning(
                'XMP rating of "%s" is not a number (raw value: %r) - '
                'treated as unrated.', src, rating)
            value = 0
        if value < -1 or value > 5:
            logging.getLogger('Cammello').warning(
                'XMP rating of "%s" out of range (raw value: %r) - '
                'clamped to %d.', src, rating,
                max(-1, min(5, value)))
            value = max(-1, min(5, value))
        item.rating = value
        item.label = label or ''
        return item
    item.rating = 0
    item.label = ''
    return item


def write_item_metadata(item):
    """Write rating/label: sidecar for the RAW (created if missing, existing
    ones amended), embedded for the JPEG. The RAW file itself is not touched.
    Returns the list of paths written.

    Sidecars (.xmp) are written in PURE PYTHON (no native library): they are
    plain text, and pyexiv2 crashes on Windows even on harmless .xmp files.
    The JPEG's embedded XMP is written the same way (APP1 segment surgery),
    so a JPEG-only picture - which has no sidecar - keeps its rating too.
    """
    written = []
    sc = item.sidecar_path
    if sc:
        _write_xmp_sidecar(sc, item.rating, item.label)
        written.append(sc)
    if (item.jpg_path and os.path.splitext(item.jpg_path)[1].lower()
            in JPEG_EXTENSIONS):
        # Embedded XMP in the JPEG - also pure Python (0.12.6). exiv2 is no
        # longer involved anywhere in the culling write path, so a
        # JPEG-only picture (which has NO sidecar) keeps its rating too.
        try:
            _write_xmp_jpeg(item.jpg_path, item.rating, item.label)
            written.append(item.jpg_path)
        except Exception as e:
            logging.getLogger('Cammello').warning(
                'XMP write to JPEG failed for "%s": %s', item.stem, e)
    return written


# ── Write-behind queue ───────────────────────────────────────────────────────

class WriteBehind:
    """Coalescing background writer: the keyboard never waits for disk I/O.

    enqueue(item) marks the item dirty; a worker thread writes the LATEST
    state per item (rapid re-rating of the same picture collapses into one
    write). flush() blocks until everything queued so far is on disk - used
    on folder change, app exit and in tests. Errors land in .errors and the
    logger; they must never crash the worker."""

    def __init__(self, logger=None):
        self._pending = {}                 # id(item) -> item (latest state)
        self._lock = threading.Lock()
        self._kick = queue.Queue()
        self._idle = threading.Event()
        self._idle.set()
        self._stop = False
        self.errors = []
        self.log = logger
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def enqueue(self, item):
        with self._lock:
            self._pending[id(item)] = item
            self._idle.clear()
        self._kick.put(None)

    def flush(self, timeout=30):
        return self._idle.wait(timeout)

    def stop(self):
        self.flush()
        self._stop = True
        self._kick.put(None)
        self._thread.join(timeout=5)

    def _run(self):
        while True:
            self._kick.get()
            if self._stop:
                return
            while True:
                with self._lock:
                    if not self._pending:
                        self._idle.set()
                        break
                    _key, item = self._pending.popitem()
                try:
                    write_item_metadata(item)
                except Exception as e:
                    self.errors.append((item.stem, str(e)))
                    if self.log:
                        self.log.error('XMP write failed for "%s": %s',
                                       item.stem, e, exc_info=True)


# ── Filtering ────────────────────────────────────────────────────────────────

def filter_items(items, min_rating=0, exclude_rejects=True, label_indices=None,
                 day=None):
    """label_indices: None = all labels, else a set of color indices 0-4;
    include -1 in the set to also match items without any label.

    `day` (0.18.15): a session day as session_day() spells it, or None for
    every day. The card of a festival holds several evenings; this is what
    shows only today's. The day comes from the file time the scan already
    read - no file is opened for it.
    """
    out = []
    for it in items:
        if day is not None and session_day(getattr(it, 'taken', 0)) != day:
            continue
        if it.rating == -1:
            # A reject has no meaningful star count. Until 0.12.6 the rejects
            # switch alone decided; since 0.12.7 rejects are shown BY DEFAULT
            # (Harald), and that made an active star filter show every reject
            # alongside the selects - "3 stars and up" would have listed the
            # discarded frames. So an active minimum rating now hides them as
            # well: with no star filter they stay visible (greyed, red X),
            # with one they drop out.
            if exclude_rejects or min_rating > 0:
                continue
        elif it.rating < min_rating:
            continue
        if label_indices is not None:
            idx = it.label_color_index
            key = -1 if idx is None else idx
            if key not in label_indices:
                continue
        out.append(it)
    return out
