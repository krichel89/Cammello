"""Non-destructive per-image edits (0.13): crop and exposure correction.

The design mirrors channels.py: one JSON object in QSettings, keyed by the
normalized absolute path, defensive against corrupt or future data, and with
NO Qt import so the logic is testable on its own. The QSettings object is
passed in by the caller.

An edit record is:
    {'crop':  (x, y, w, h) | None,  # normalized 0..1, fraction of the image
     'ev':    float,                # -3.0 .. +3.0 exposure stops, 0 = none
     'wb':    (r, g, b) | None,     # channel gains, green = 1.0
     'notes': [note, ...]}          # arrows, outlines, highlights (0.18.33,
                                    # see annotations.py for the note format)

Nothing here touches the source file. Edits are applied only when a file
LEAVES Cammello - Commons upload, FTP, Flickr, or a culling folder export -
by rendering an edited copy to a temporary path and handing THAT to the
uploader. effective_upload_path() is the single entry point the upload
paths call; render_edited() does the pixel work.

Crop is stored in normalized coordinates on purpose: it stays correct
whether it is later applied to the full-size RAW render or to an embedded
preview of a different pixel size.
"""
import json
import os

try:
    from . import annotations
except ImportError:                       # standalone use of the module
    import annotations

try:
    from PIL import Image, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# rawpy is optional; only needed to render RAW originals with an EV change.
try:
    import rawpy
    HAS_RAWPY = True
except ImportError:
    HAS_RAWPY = False

_SETTINGS_KEY = 'edits'

EV_MIN = -3.0
EV_MAX = 3.0
# Harald works in sixths of a stop (0.14) - finer than the third-stop steps
# a camera dial offers, which is the point of correcting on screen.
EV_STEP = 1.0 / 6.0

# White balance is stored as per-channel gains with green pinned to 1.0, so
# the value is independent of how it was picked and can be applied to any
# rendering of the same file.
WB_MIN = 0.2
WB_MAX = 5.0

# Suffix for rendered copies in a folder export (Harald, 0.13: the export
# gets the edited copy, not the original).
EDIT_SUFFIX = '_edit'

RAW_EXTENSIONS = {'.cr2', '.cr3', '.nef', '.arw', '.dng', '.raf', '.rw2',
                  '.orf', '.pef', '.srw', '.raw'}


def norm(path):
    """Normalized absolute path used as the edit key (matches channels.norm
    and MWFilesMixin._norm_path)."""
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def _clamp_ev(value):
    try:
        ev = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(EV_MIN, min(EV_MAX, ev))


def _valid_wb(wb):
    """Three positive gains in a sane range, green normalized to 1.0.
    Anything else -> None, so a hand-edited or future value cannot break the
    renderer. Neutral gains are not an edit."""
    if wb is None:
        return None
    try:
        r, g, b = (float(v) for v in wb)
    except (TypeError, ValueError):
        return None
    if g <= 0:
        return None
    r, b = r / g, b / g
    if not (WB_MIN <= r <= WB_MAX) or not (WB_MIN <= b <= WB_MAX):
        return None
    if abs(r - 1.0) < 1e-4 and abs(b - 1.0) < 1e-4:
        return None
    return (r, 1.0, b)


def _srgb_to_linear(value):
    """One 0-255 channel value as linear light (0..1)."""
    c = value / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def wb_from_neutral(r, g, b):
    """Gains that turn the sampled pixel (0-255 each) into a neutral grey.

    Computed in LINEAR light, because that is where the gains are applied -
    deriving them from the encoded values would leave a visible part of the
    cast behind. Green is the reference (it carries most of the luminance
    and is the least noisy), so green stays at 1.0 and only red and blue
    move. Returns None for a pixel too dark to judge, where the gains would
    only amplify sensor noise.
    """
    if min(r, g, b) < 8 or g <= 0:
        return None
    r_lin, g_lin, b_lin = (_srgb_to_linear(v) for v in (r, g, b))
    if r_lin <= 0 or b_lin <= 0:
        return None
    return _valid_wb((g_lin / r_lin, 1.0, g_lin / b_lin))


def _valid_crop(crop):
    """A crop must be four numbers in 0..1 with a positive, in-bounds box.
    Anything else -> None, so a manual edit or a future format cannot crash
    the renderer."""
    if crop is None:
        return None
    try:
        x, y, w, h = (float(v) for v in crop)
    except (TypeError, ValueError):
        return None
    if w <= 0 or h <= 0:
        return None
    if x < 0 or y < 0 or x + w > 1.0001 or y + h > 1.0001:
        return None
    # A full-frame crop is not a crop.
    if x <= 0 and y <= 0 and w >= 1 and h >= 1:
        return None
    return (x, y, min(w, 1.0 - x), min(h, 1.0 - y))


def _normalize_record(rec):
    """A stored record, cleaned. Returns None when it carries no real edit,
    so empty records never accumulate in the settings."""
    if not isinstance(rec, dict):
        return None
    crop = _valid_crop(rec.get('crop'))
    ev = _clamp_ev(rec.get('ev', 0.0))
    wb = _valid_wb(rec.get('wb'))
    notes = annotations.clean_notes(rec.get('notes'))
    if crop is None and ev == 0.0 and wb is None and not notes:
        return None
    out = {}
    if crop is not None:
        out['crop'] = list(crop)
    if ev != 0.0:
        out['ev'] = ev
    if wb is not None:
        out['wb'] = list(wb)
    if notes:
        out['notes'] = notes
    return out


def load_edits(settings):
    """-> {normalized_path: record} from QSettings; unusable entries dropped
    rather than raising."""
    raw = settings.value(_SETTINGS_KEY, '') or ''
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    out = {}
    for k, v in data.items():
        rec = _normalize_record(v)
        if rec is not None:
            out[str(k)] = rec
    return out


def save_edits(settings, edits):
    settings.setValue(_SETTINGS_KEY, json.dumps(edits, ensure_ascii=False))
    settings.sync()


def get_edit(edits, path):
    """The record for one path, or None."""
    return edits.get(norm(path))


def set_crop(edits, path, crop):
    """Set (or, with crop=None, clear) the crop for a path, in place.
    Returns True if anything changed. An edit that ends up empty is removed
    entirely."""
    return _update(edits, path, crop=('set', _valid_crop(crop)))


def set_ev(edits, path, ev):
    """Set the EV for a path, in place. ev=0 clears it. Returns True on
    change."""
    return _update(edits, path, ev=('set', _clamp_ev(ev)))


def set_wb(edits, path, wb):
    """Set (or, with wb=None, clear) the white balance gains. -> True on
    change."""
    return _update(edits, path, wb=('set', _valid_wb(wb)))


def get_notes(edits, path):
    """The annotations of one path as a list (empty when there are none)."""
    rec = get_edit(edits, path)
    return list(rec.get('notes') or []) if rec else []


def set_notes(edits, path, notes):
    """Replace the annotations of a path (an empty list clears them), in
    place. -> True on change."""
    return _update(edits, path, notes=('set', annotations.clean_notes(notes)))


def add_note(edits, path, note):
    """Append one annotation. -> True when it was added (False for an
    unusable note or when the picture already carries MAX_NOTES)."""
    cleaned = annotations.clean_note(note)
    current = get_notes(edits, path)
    if cleaned is None or len(current) >= annotations.MAX_NOTES:
        return False
    current.append(cleaned)
    return set_notes(edits, path, current)


def remove_last_note(edits, path):
    """Take the newest annotation away. -> True when there was one."""
    current = get_notes(edits, path)
    if not current:
        return False
    current.pop()
    return set_notes(edits, path, current)


def get_ev(edits, path):
    rec = get_edit(edits, path)
    return rec.get('ev', 0.0) if rec else 0.0


def get_wb(edits, path):
    rec = get_edit(edits, path)
    return tuple(rec['wb']) if rec and 'wb' in rec else None


def clear_edit(edits, path):
    """Remove all edits for a path. Returns True if there was one."""
    key = norm(path)
    if key in edits:
        del edits[key]
        return True
    return False


def _update(edits, path, crop=None, ev=None, wb=None, notes=None):
    key = norm(path)
    rec = dict(edits.get(key) or {})
    if notes is not None:
        _tag, value = notes
        if value:
            rec['notes'] = list(value)
        else:
            rec.pop('notes', None)
    if crop is not None:
        _tag, value = crop
        if value is None:
            rec.pop('crop', None)
        else:
            rec['crop'] = list(value)
    if wb is not None:
        _tag, value = wb
        if value is None:
            rec.pop('wb', None)
        else:
            rec['wb'] = list(value)
    if ev is not None:
        _tag, value = ev
        if value == 0.0:
            rec.pop('ev', None)
        else:
            rec['ev'] = value
    cleaned = _normalize_record(rec)
    before = edits.get(key)
    if cleaned is None:
        if key in edits:
            del edits[key]
            return True
        return False
    if cleaned != before:
        edits[key] = cleaned
        return True
    return False


def has_edit(edits, path):
    return norm(path) in edits


# ── Rendering ───────────────────────────────────────────────────────────

def _ev_lut(ev):
    """A 256-entry 8-bit lookup table for an exposure change of `ev` stops,
    applied in LINEAR light: decode sRGB -> multiply by 2**ev -> re-encode,
    clipping highlights. Returned as a flat list for PIL's point().

    EV 0 returns the identity table, so callers can apply it unconditionally.
    """
    factor = 2.0 ** ev
    table = []
    for i in range(256):
        c = i / 255.0
        # sRGB decode
        lin = c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        lin *= factor
        lin = 0.0 if lin < 0 else (1.0 if lin > 1 else lin)
        # sRGB encode
        enc = (lin * 12.92 if lin <= 0.0031308
               else 1.055 * (lin ** (1 / 2.4)) - 0.055)
        table.append(max(0, min(255, round(enc * 255))))
    return table


def _apply_ev_image(img, ev):
    """Apply an EV change to a PIL image via the LUT. RGB and greyscale only;
    an alpha channel is preserved untouched."""
    if ev == 0.0:
        return img
    lut = _ev_lut(ev)
    if img.mode in ('RGB',):
        return img.point(lut * 3)
    if img.mode == 'RGBA':
        r, g, b, a = img.split()
        r, g, b = (ch.point(lut) for ch in (r, g, b))
        return Image.merge('RGBA', (r, g, b, a))
    if img.mode == 'L':
        return img.point(lut)
    return img.convert('RGB').point(lut * 3)


def _wb_lut(gain):
    """A 256-entry table for one channel gain, applied in LINEAR light for
    the same reason as the exposure LUT: scaling the encoded values would
    shift the tone curve, not just the colour."""
    table = []
    for i in range(256):
        c = i / 255.0
        lin = c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        lin *= gain
        lin = 0.0 if lin < 0 else (1.0 if lin > 1 else lin)
        enc = (lin * 12.92 if lin <= 0.0031308
               else 1.055 * (lin ** (1 / 2.4)) - 0.055)
        table.append(max(0, min(255, round(enc * 255))))
    return table


def _apply_wb_image(img, wb):
    """Apply per-channel gains. Greyscale has no colour to balance, so it is
    returned untouched."""
    if not wb:
        return img
    r_gain, g_gain, b_gain = wb
    if img.mode == 'L':
        return img
    if img.mode not in ('RGB', 'RGBA'):
        img = img.convert('RGB')
    luts = [_wb_lut(g) for g in (r_gain, g_gain, b_gain)]
    if img.mode == 'RGBA':
        r, g, b, a = img.split()
        r, g, b = (ch.point(l) for ch, l in zip((r, g, b), luts))
        return Image.merge('RGBA', (r, g, b, a))
    return img.point(luts[0] + luts[1] + luts[2])


def _combined_lut(gain, ev):
    """One 256-entry table for channel gain AND exposure together: decode
    sRGB once, scale by gain*2**ev in linear light, re-encode once. Doing WB
    and EV as ONE pass avoids the second 8-bit quantization that two chained
    LUTs would add (0.14.1)."""
    factor = gain * (2.0 ** ev)
    table = []
    for i in range(256):
        c = i / 255.0
        lin = c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        lin *= factor
        lin = 0.0 if lin < 0 else (1.0 if lin > 1 else lin)
        enc = (lin * 12.92 if lin <= 0.0031308
               else 1.055 * (lin ** (1 / 2.4)) - 0.055)
        table.append(max(0, min(255, round(enc * 255))))
    return table


def _apply_wb_ev_image(img, wb, ev):
    """Apply white balance and exposure in a single LUT pass. Either may be
    absent (wb=None / ev=0.0); with both absent the image is returned as is.
    Greyscale gets exposure only - it has no colour to balance."""
    if not wb and ev == 0.0:
        return img
    if img.mode == 'L' or (img.mode not in ('RGB', 'RGBA') and not wb):
        return _apply_ev_image(img, ev)
    if not wb:
        return _apply_ev_image(img, ev)
    r_gain, g_gain, b_gain = wb
    if img.mode not in ('RGB', 'RGBA'):
        img = img.convert('RGB')
    luts = [_combined_lut(g, ev) for g in (r_gain, g_gain, b_gain)]
    if img.mode == 'RGBA':
        r, g, b, a = img.split()
        r, g, b = (ch.point(l) for ch, l in zip((r, g, b), luts))
        return Image.merge('RGBA', (r, g, b, a))
    return img.point(luts[0] + luts[1] + luts[2])


_ORIENTATION_TAG = 274                  # EXIF 0x0112


def _exif_upright(exif_bytes):
    """EXIF bytes with the orientation tag reset to 1 (upright).

    Rendered copies get their pixels rotated upright (exif_transpose /
    rawpy flip), so a surviving orientation flag would make viewers rotate
    the already-rotated result a second time. Returns the input unchanged
    when it cannot be parsed - a stale flag is still better than dropping
    the camera metadata."""
    if not exif_bytes:
        return exif_bytes
    try:
        exif = Image.Exif()
        exif.load(exif_bytes)
        if exif.get(_ORIENTATION_TAG, 1) != 1:
            exif[_ORIENTATION_TAG] = 1
            return exif.tobytes()
        return exif_bytes
    except Exception:
        return exif_bytes


def _crop_box_px(size, crop):
    """The pixel box (left, upper, right, lower) a normalized crop makes on
    an image of `size`, or None without a crop. Shared by the crop itself
    and by the annotations, which need the same offset (0.18.33)."""
    if crop is None:
        return None
    x, y, w, h = crop
    W, H = size
    left = int(round(x * W))
    upper = int(round(y * H))
    right = int(round((x + w) * W))
    lower = int(round((y + h) * H))
    left = max(0, min(left, W - 1))
    upper = max(0, min(upper, H - 1))
    right = max(left + 1, min(right, W))
    lower = max(upper + 1, min(lower, H))
    return (left, upper, right, lower)


def _apply_crop_image(img, crop):
    """Crop a PIL image with a normalized (x, y, w, h) box."""
    box = _crop_box_px(img.size, crop)
    if box is None:
        return img
    return img.crop(box)


def _is_raw(path):
    return os.path.splitext(path)[1].lower() in RAW_EXTENSIONS


def _is_png(path):
    return os.path.splitext(path)[1].lower() == '.png'


def render_extension(path):
    """The extension a rendered copy of `path` gets: a PNG stays a PNG (a
    screenshot saved as JPEG would smear its text), everything else becomes
    a JPEG (0.18.33)."""
    return '.png' if _is_png(path) else '.jpg'


def _save_atomic(img, out_path, fmt, save_kwargs):
    """Save to "<out_path>.part" and move it into place (0.18.34).

    Written straight to its final name, a render that died halfway (disk
    full, crash) left a truncated picture behind - and the folder export
    then skipped it for good as "exists". An existing out_path is replaced,
    as before; whoever must not overwrite checks before rendering.
    """
    part = out_path + '.part'
    try:
        img.save(part, fmt, **save_kwargs)
        os.replace(part, out_path)
    except BaseException:
        try:
            os.remove(part)
        except OSError:
            pass
        raise


def render_edited(path, record, out_path, log=None):
    """Render an edited copy of `path` to `out_path` (a JPEG, or a PNG when
    the source is a PNG). Returns out_path on success, or None if nothing
    could be rendered (the caller then uploads the original).

    - JPEG/other Pillow-readable source: open -> crop -> EV/WB ->
      annotations -> save (JPEG q95 with the EXIF passed through; a PNG
      keeps its transparency and colour profile).
    - RAW source with an EV change: rawpy postprocess with exp_shift for a
      true raw-domain exposure where the range allows (exp_shift 0.25..8.0 =
      -2..+3 EV); outside that, fall back to the sRGB-domain LUT.
    - RAW source, crop only: crop the embedded preview if one is available,
      else the full postprocessed image.

    The annotations come LAST, after the tone change: a red arrow must stay
    red, not be shifted by the white balance of the picture under it.
    """
    if not HAS_PIL:
        return None
    rec = _normalize_record(record)
    if rec is None:
        return None
    crop = tuple(rec['crop']) if 'crop' in rec else None
    ev = rec.get('ev', 0.0)
    wb = tuple(rec['wb']) if 'wb' in rec else None
    notes = rec.get('notes') or None
    png = _is_png(path)

    try:
        icc = None
        if _is_raw(path):
            # rawpy applies the camera flip during postprocess, so the pixels
            # already match what the culling view showed; the crop box (drawn
            # on that view) applies directly. The embedded-preview fallback
            # goes through the same upright step as the JPEG branch.
            img, ev_done, exif = _render_raw(path, ev, log)
            if img is None:
                return None
        else:
            img = Image.open(path)
            # The culling view shows the image UPRIGHT (previews.py applies
            # the EXIF orientation), and the crop box is normalized against
            # that upright frame. Rotate here too, or a portrait shot gets
            # the box applied to the unrotated axes - the wrong region
            # (0.14.1; reproduced with an orientation-6 test image).
            img = ImageOps.exif_transpose(img)
            exif = img.info.get('exif')
            icc = img.info.get('icc_profile')
            ev_done = False
        if png:
            # Palette and 1-bit PNGs are widened first, so transparency
            # survives the tone and annotation passes.
            if img.mode in ('P', 'PA'):
                img = img.convert('RGBA' if (img.mode == 'PA' or
                                             'transparency' in img.info)
                                  else 'RGB')
            elif img.mode == '1':
                img = img.convert('L')
        full_size = img.size
        crop_box = _crop_box_px(full_size, crop)
        img = _apply_crop_image(img, crop)
        img = _apply_wb_ev_image(img, wb, 0.0 if ev_done else ev)
        if notes:
            offset = (crop_box[0], crop_box[1]) if crop_box else (0, 0)
            img = annotations.draw_notes(img, notes, full_size, offset)
        if png:
            if img.mode not in ('RGB', 'RGBA', 'L', 'LA'):
                img = img.convert('RGBA' if 'A' in img.mode else 'RGB')
            save_kwargs = {}
            if icc:
                save_kwargs['icc_profile'] = icc
            _save_atomic(img, out_path, 'PNG', save_kwargs)
            return out_path
        if img.mode not in ('RGB', 'L'):
            img = img.convert('RGB')
        save_kwargs = {'quality': 95}
        exif = _exif_upright(exif)
        if exif:
            save_kwargs['exif'] = exif
        _save_atomic(img, out_path, 'JPEG', save_kwargs)
        return out_path
    except Exception as e:
        if log:
            log.warning('Could not render edited copy of %s: %s', path, e)
        return None


def _render_raw(path, ev, log=None):
    """-> (PIL image, ev_applied_bool, exif_bytes_or_None). Uses rawpy when
    present; falls back to the embedded preview via Pillow if rawpy is
    missing.

    The rawpy render carries no metadata of its own, which used to mean the
    exported edit lost the camera EXIF entirely (date, camera, GPS). The
    embedded preview JPEG usually holds the full camera EXIF, so it is read
    from there (0.14.1); orientation is reset by the caller because the
    rendered pixels are already upright."""
    if HAS_RAWPY:
        try:
            with rawpy.imread(path) as raw:
                exif = _raw_embedded_exif(raw, log)
                kwargs = dict(use_camera_wb=True, no_auto_bright=True,
                              output_bps=8)
                ev_done = False
                if ev != 0.0:
                    shift = 2.0 ** ev
                    if 0.25 <= shift <= 8.0:
                        kwargs['exp_shift'] = shift
                        kwargs['exp_correc'] = True
                        ev_done = True
                rgb = raw.postprocess(**kwargs)
            return Image.fromarray(rgb), ev_done, exif
        except Exception as e:
            if log:
                log.debug('rawpy render failed for %s: %s', path, e)
    # Fallback: the embedded preview (no EV in the raw domain). Rotate it
    # upright so the crop box matches the culling view, like the JPEG branch.
    try:
        img = ImageOps.exif_transpose(Image.open(path))
        return img, False, img.info.get('exif')
    except Exception:
        return None, False, None


def _raw_embedded_exif(raw, log=None):
    """EXIF bytes from an open rawpy file's embedded JPEG preview, or None.
    Bitmap thumbnails carry no EXIF; every failure is non-fatal - the render
    then simply ships without metadata, as before."""
    try:
        thumb = raw.extract_thumb()
        if thumb.format == rawpy.ThumbFormat.JPEG:
            import io
            with Image.open(io.BytesIO(thumb.data)) as t:
                return t.info.get('exif')
    except Exception as e:
        if log:
            log.debug('No EXIF from embedded preview: %s', e)
    return None


def effective_upload_path(path, edits, tmp_dir, log=None):
    """The path an uploader should send for `path`.

    No edit -> the original path, unchanged (zero cost, the common case).
    An edit -> a rendered temp copy in tmp_dir; on any render failure the
    original path is returned, so an upload never silently produces nothing.
    """
    rec = get_edit(edits, path)
    if rec is None:
        return path
    stem = os.path.splitext(os.path.basename(path))[0]
    out_path = os.path.join(tmp_dir,
                            stem + EDIT_SUFFIX + render_extension(path))
    rendered = render_edited(path, rec, out_path, log)
    return rendered or path


def export_name(path):
    """The filename an edited copy gets in a folder export: '<stem>_edit.jpg'
    ('.png' for a PNG source, 0.18.33; Harald, 0.13). Unedited files keep
    their own name - the caller decides which to use via has_edit()."""
    stem = os.path.splitext(os.path.basename(path))[0]
    return stem + EDIT_SUFFIX + render_extension(path)


# ── Undo (0.15.0) ────────────────────────────────────────────────────────────
# Harald: "Command-Z bzw. CTRL-Z für einen Schritt zurück", scope "nur
# Bildbearbeitung". So this covers crop, exposure and white balance - not
# ratings, not renames, not coordinates. Those have their own consequences
# (a rename touches the file system) and would need their own machinery.
#
# The history stores the record as it was BEFORE a change, together with the
# path it belonged to. Undo therefore restores a whole record rather than
# replaying an inverse operation: with three independent values that is both
# simpler and impossible to get out of step.
UNDO_DEPTH = 50


class EditHistory:
    """Bounded stack of previous edit records. Qt-free on purpose."""

    def __init__(self, depth=UNDO_DEPTH):
        self._depth = max(1, int(depth))
        self._stack = []

    def __len__(self):
        return len(self._stack)

    def clear(self):
        self._stack.clear()

    def push(self, path, record):
        """Remember the state BEFORE a change. `record` may be None, which
        is the honest representation of "this file had no edits yet" - undo
        then removes the edit again instead of leaving a stale one."""
        key = norm(path)
        self._stack.append((key, dict(record) if record else None))
        if len(self._stack) > self._depth:
            del self._stack[0]

    def pop(self):
        """-> (path, record_or_None), or None when there is nothing left."""
        if not self._stack:
            return None
        return self._stack.pop()

    def peek_path(self):
        """Which file the next undo would touch, without consuming it."""
        return self._stack[-1][0] if self._stack else None


# ── Action history (0.18.23) ─────────────────────────────────────────────
# A user's complaint made this necessary: "I was doing a lot of rejecting
# when I accidentally bulk-rejected the whole thing". Ctrl+Z existed since
# 0.15.0 but covered image edits ONLY - ratings and colour labels were
# deliberately left off that stack, which is exactly what he needed back.
#
# This class is bookkeeping and nothing else: it stores a LABEL and a list
# of opaque steps per action, and knows nothing about what a step means.
# Reading and writing the actual values stays in the culling module, which
# is the only place that knows about items, sidecars and the strip. That
# is what keeps this testable without Qt.
#
# One ACTION is one undo step. Rejecting 200 images in one keypress is one
# entry, not two hundred - undoing it must give all 200 back at once, or
# the feature does not answer the complaint it was built for.
ACTION_DEPTH = 10


class ActionHistory:
    """Bounded undo/redo of labelled actions. Qt-free on purpose."""

    def __init__(self, depth=ACTION_DEPTH):
        self._depth = max(1, int(depth))
        self._undo = []
        self._redo = []

    def __len__(self):
        return len(self._undo)

    def clear(self):
        self._undo.clear()
        self._redo.clear()

    def push(self, label, steps):
        """Remember an action that HAS happened. `steps` describe how to get
        back; their shape is the caller's business.

        A fresh action invalidates the redo branch - the usual rule, and the
        honest one: redoing something that was recorded against a different
        state would put back values that no longer fit.
        """
        steps = list(steps or [])
        if not steps:
            return None
        entry = (str(label), steps)
        self._undo.append(entry)
        if len(self._undo) > self._depth:
            del self._undo[0]
        self._redo.clear()
        return entry

    def can_undo(self):
        return bool(self._undo)

    def can_redo(self):
        return bool(self._redo)

    def undo_label(self):
        return self._undo[-1][0] if self._undo else ''

    def redo_label(self):
        return self._redo[-1][0] if self._redo else ''

    def pop_undo(self):
        """-> (label, steps) or None. The caller applies them and hands the
        CURRENT values back through push_redo, so the two stacks can never
        drift apart."""
        return self._undo.pop() if self._undo else None

    def push_redo(self, label, steps):
        steps = list(steps or [])
        if steps:
            self._redo.append((str(label), steps))
            if len(self._redo) > self._depth:
                del self._redo[0]

    def pop_redo(self):
        return self._redo.pop() if self._redo else None

    def push_undo_only(self, label, steps):
        """Put an entry back on the undo stack WITHOUT clearing redo - used
        while redoing, where the redo branch must survive."""
        steps = list(steps or [])
        if steps:
            self._undo.append((str(label), steps))
            if len(self._undo) > self._depth:
                del self._undo[0]


def apply_record(edits, path, record):
    """Put a whole record back (undo). Returns True when something changed."""
    key = norm(path)
    before = edits.get(key)
    if record:
        clean = _normalize_record(record)
        if clean is None:
            edits.pop(key, None)
        else:
            edits[key] = clean
    else:
        edits.pop(key, None)
    return edits.get(key) != before
