"""Small custom widgets (grip, collapsible group, drop table, delegates, login)."""
import json
import logging
import os
import urllib.parse
from PyQt5.QtWidgets import (QWidget, QLabel, QLineEdit, QPushButton,
                             QToolButton, QFrame, QHeaderView,
                             QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
                             QTextEdit, QDialog, QDialogButtonBox, QCheckBox,
                             QTableWidget, QTableWidgetItem, QStyledItemDelegate,
                             QAbstractItemView, QProgressBar, QComboBox,
                             QApplication, QLayout, QSizePolicy, QSpinBox)
from PyQt5.QtCore import (Qt, QEvent, pyqtSignal, QUrl, QSize, QSettings,
                          QRectF, QPointF,
                          QObject, QRect, QPoint)
from PyQt5.QtGui import (QDesktopServices, QPixmap, QIcon, QPainter,
                         QPen, QColor, QPolygonF)
try:
    # Only needed for the Lucide icons. Guarded because a frozen build
    # that failed to bundle QtSvg must still start - lucide() then falls
    # back to the hand-drawn pictograms below.
    from PyQt5.QtSvg import QSvgRenderer
except Exception:                       # pragma: no cover - platform issue
    QSvgRenderer = None
from .constants import *
from .i18n import tr
from .sdc import *
from . import sdc
from . import credentials
from . import channels
from . import mw_oauth2
from . import filters
# The colour-label swatches must match the culling module's exactly -
# same colours, same order - so one swatch means one thing app-wide.
from .culling import LABEL_COLORS as LABEL_COLORS_UI


class FilenameDelegate(QStyledItemDelegate):
    """Editor for the target-filename column.

    While editing, only the base name (without extension) is shown; the source
    file's extension is firmly re-appended on commit and therefore cannot be
    changed.
    """

    def __init__(self, ext_for_row, parent=None):
        super().__init__(parent)
        self.ext_for_row = ext_for_row  # callable(row) -> '.jpg'

    @staticmethod
    def _strip_image_ext(text):
        root, ext = os.path.splitext(text)
        return root if ext.lower() in IMAGE_EXTS else text

    def createEditor(self, parent, option, index):
        return QLineEdit(parent)

    def setEditorData(self, editor, index):
        editor.setText(self._strip_image_ext(index.data() or ''))

    def setModelData(self, editor, model, index):
        base = self._strip_image_ext(editor.text().strip())
        if not base:
            return  # empty name -> keep the previous value
        ext = self.ext_for_row(index.row()) or ''
        model.setData(index, base + ext)


# ── Bulk rename dialog (F2 with several rows selected) ────────────────────────


class CaptionNameOptions(QWidget):
    """The three controls that shape a name built from a caption (0.18.21).

    One widget, used by BOTH the naming button's preview and the rename
    dialog, so the two cannot offer different options or remember different
    things. It carries:

      * the caption LANGUAGE (English preselected - a Commons filename is
        English by convention),
      * the ORDER of person and event,
      * the CONNECTOR between them, free text with the last ones offered
        as a list, the way the category history works in the SDC editor.

    Everything is remembered in QSettings(APP_NAME, 'CaptionNames'), so it
    is the same set of choices whichever of the two ways is used.
    """

    changed = pyqtSignal()
    HISTORY_MAX = 8

    def __init__(self, languages=(), parent=None):
        super().__init__(parent)
        self.settings = QSettings(APP_NAME, 'CaptionNames')
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)

        row.addWidget(QLabel(tr('Caption language:')))
        self.lang_combo = QComboBox()
        for code in (languages or ['en']):
            self.lang_combo.addItem(code, code)
        if self.lang_combo.count() == 0:
            self.lang_combo.addItem('en', 'en')
        # English first if the selection has it - see the class docstring.
        # A remembered language only wins when this selection HAS it.
        want = self.settings.value('lang', 'en')
        idx = self.lang_combo.findData(want)
        if idx < 0:
            idx = self.lang_combo.findData('en')
        self.lang_combo.setCurrentIndex(max(0, idx))
        row.addWidget(self.lang_combo)

        row.addSpacing(10)
        row.addWidget(QLabel(tr('Order:')))
        self.order_combo = QComboBox()
        self.order_combo.addItem(tr('Person, then event'), True)
        self.order_combo.addItem(tr('Event, then person'), False)
        first = self.settings.value('person_first', True, type=bool)
        self.order_combo.setCurrentIndex(0 if first else 1)
        row.addWidget(self.order_combo)

        row.addSpacing(10)
        row.addWidget(QLabel(tr('Joined by:')))
        self.conn_combo = QComboBox()
        self.conn_combo.setEditable(True)
        self.conn_combo.setMinimumWidth(90)
        self.conn_combo.setToolTip(tr(
            'What stands between the two, spaces and all. Examples: '
            '" at ", " - ", ", ".'))
        for text in self.history():
            # Quoted in the LIST so the spaces are visible; the quotes are
            # stripped again in connector().
            self.conn_combo.addItem(f'"{text}"', text)
        self.conn_combo.setCurrentIndex(0)
        self.conn_combo.setEditText(self.history()[0])
        row.addWidget(self.conn_combo)
        row.addStretch(1)

        self.lang_combo.currentIndexChanged.connect(
            lambda _i: self.changed.emit())
        self.order_combo.currentIndexChanged.connect(
            lambda _i: self.changed.emit())
        self.conn_combo.editTextChanged.connect(
            lambda _t: self.changed.emit())

    # ── values ───────────────────────────────────────────────────────────
    def history(self):
        """The remembered connectors, most recent first, never empty."""
        stored = self.settings.value('connectors', None)
        if isinstance(stored, str):
            stored = [stored]
        out = [c for c in (stored or []) if isinstance(c, str) and c]
        for fallback in (sdc.NAME_CONNECTOR_DEFAULT, ' - ', ', '):
            if fallback not in out:
                out.append(fallback)
        return out[:self.HISTORY_MAX]

    def language(self):
        return self.lang_combo.currentData() or 'en'

    def person_first(self):
        return bool(self.order_combo.currentData())

    def connector(self):
        """The connector as typed - a chosen list entry loses its quotes."""
        text = self.conn_combo.currentText()
        idx = self.conn_combo.findText(text)
        if idx >= 0 and self.conn_combo.itemData(idx) is not None:
            return self.conn_combo.itemData(idx)
        if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
            return text[1:-1]
        return text

    def remember(self):
        """Store the three choices. Call it when the dialog is accepted -
        not while typing, or a half-typed connector would be learned."""
        self.settings.setValue('lang', self.language())
        self.settings.setValue('person_first', self.person_first())
        conn = self.connector()
        if conn:
            hist = [conn] + [c for c in self.history() if c != conn]
            self.settings.setValue('connectors', hist[:self.HISTORY_MAX])


class NamesFromDescriptionDialog(QDialog):
    """Shows what the naming button would write, before it writes it.

    The button rewrites a whole column, and a column of hand-made names is
    not something to overwrite on a mis-click - so the old and the new name
    stand side by side and the run has to be confirmed. Rows without a
    caption are listed with an empty right-hand side and stay untouched.

    0.18.21: the three caption options sit above the list and the list is
    rebuilt while they are changed, so the effect of another order or
    another connector is visible before anything is written.
    """

    def __init__(self, rows, parent=None, digits=0, exts=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Names from descriptions') + f' - {APP_NAME}')
        self.setMinimumSize(760, 460)
        self.setStyleSheet(current_input_style())
        self._rows = list(rows or [])
        self._digits = digits
        self._exts = list(exts or [])
        self._names = []
        layout = QVBoxLayout(self)

        self.options = CaptionNameOptions(
            sdc.caption_languages([r.get('captions') or {}
                                   for r in self._rows]), self)
        layout.addWidget(self.options)

        self.head = QLabel()
        layout.addWidget(self.head)

        self.table = QTableWidget(len(self._rows), 2, self)
        self.table.setHorizontalHeaderLabels([tr('Now'), tr('New')])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        self.note = QLabel()
        self.note.setStyleSheet('color: gray;')
        layout.addWidget(self.note)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok
                                        | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText(tr('Rename'))
        self.buttons.accepted.connect(self._on_accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

        self.options.changed.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        self._names = sdc.propose_names(
            self._rows, lang=self.options.language(),
            connector=self.options.connector(),
            person_first=self.options.person_first(),
            digits=self._digits)
        named = sum(1 for n in self._names if n)
        without = len(self._names) - named
        self.head.setText(tr('{n} of {total} file(s) get a name from their '
                             'caption.').format(n=named,
                                                total=len(self._names)))
        for row, new in enumerate(self._names):
            old = self._rows[row].get('old') or ''
            ext = self._exts[row] if row < len(self._exts) else ''
            left = QTableWidgetItem(old)
            right = QTableWidgetItem((new + ext) if new
                                     else tr('(no caption - unchanged)'))
            if not new:
                for cell in (left, right):
                    cell.setForeground(QColor('#909090'))
            self.table.setItem(row, 0, left)
            self.table.setItem(row, 1, right)
        self.note.setText(
            tr('{n} file(s) have no caption and keep the name they have.')
            .format(n=without) if without else '')
        self.note.setVisible(bool(without))
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(bool(named))

    def names(self):
        """The proposed base names, '' for a row that is to be left alone."""
        return list(self._names)

    def _on_accept(self):
        self.options.remember()
        self.accept()


class GenerateCaptionsDialog(QDialog):
    """Review the captions before they are written (0.18.24).

    Captions in a whole column are like target names: not something to
    overwrite on a mis-click, so the run is shown and confirmed first. The
    dialog is where the per-event, per-language conjunction is seen and
    corrected - the connector ("bei der") and the event's inflected form
    ("Berlinale") sit in two editable columns, prefilled from what was
    learned before and from the captions already in the selection. A
    language left without a conjunction falls back to the caseless "Name,
    Event", which is shown in the example so nothing is a surprise.

    The dialog computes nothing itself: every caption comes from
    captions.build_caption, so what is previewed is exactly what is written.
    """

    def __init__(self, entities, rows, table, langs, parent=None):
        super().__init__(parent)
        from . import captions as _cap
        self._cap = _cap
        self.setWindowTitle(tr('Generate captions') + f' - {APP_NAME}')
        self.setMinimumSize(820, 560)
        self.setStyleSheet(current_input_style())
        self._entities = entities or {}
        self._rows = list(rows or [])
        self._table = table                       # a captions.FuegungTable
        self._all_langs = list(langs or [])
        self._building = False
        # event QID -> the depicts of the first row that carries it, so an
        # example name and the subject for a language can be shown.
        self._event_depicts = {}
        for row in self._rows:
            ev = (row.get('event') or '').strip()
            if ev and ev not in self._event_depicts:
                self._event_depicts[ev] = row.get('depicts') or []

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            tr('A caption is built for each ticked language from the '
               'depicts and the event. Where a conjunction is known the '
               'caption reads as a sentence; otherwise it is the plain '
               '"Name, Event".')))

        # ── language picker ──────────────────────────────────────────────
        lang_box = QGroupBox(tr('Languages'))
        grid = QHBoxLayout(lang_box)
        self._lang_boxes = {}
        col = QVBoxLayout()
        grid.addLayout(col)
        for i, code in enumerate(self._all_langs):
            cb = QCheckBox(code)
            cb.setChecked(True)
            cb.stateChanged.connect(self._refresh)
            self._lang_boxes[code] = cb
            col.addWidget(cb)
            if (i + 1) % 7 == 0:               # a fresh column every 7
                col = QVBoxLayout()
                grid.addLayout(col)
        grid.addStretch(1)
        layout.addWidget(lang_box)

        # ── the conjunctions, editable ───────────────────────────────────
        layout.addWidget(QLabel(tr('Conjunctions (edit to correct a '
                                   'sentence; leave blank for "Name, '
                                   'Event"):')))
        self.conj = QTableWidget(0, 5, self)
        self.conj.setHorizontalHeaderLabels(
            [tr('Event'), tr('Lang'), tr('Connector'), tr('Event form'),
             tr('Example')])
        self.conj.verticalHeader().setVisible(False)
        self.conj.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.conj.cellChanged.connect(self._on_cell_changed)
        layout.addWidget(self.conj, 1)

        self.links_cb = QCheckBox(
            tr('Also write linked descriptions (Information templates with '
               'Wikipedia links)'))
        layout.addWidget(self.links_cb)

        self.note = QLabel()
        self.note.setStyleSheet('color: gray;')
        layout.addWidget(self.note)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok
                                        | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText(tr('Write captions'))
        self.buttons.accepted.connect(self._on_accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

        self._refresh()

    # The (event, lang) pairs to show: every event in the selection crossed
    # with the ticked languages. An event of '' (a picture with no event) has
    # no conjunction to learn, so it is not listed.
    def languages(self):
        return [c for c in self._all_langs if self._lang_boxes[c].isChecked()]

    def _example_subject(self, event_qid, lang):
        depicts = self._event_depicts.get(event_qid) or []
        return self._cap.subject_name(depicts, self._entities, lang)

    def _refresh(self):
        self._building = True
        langs = self.languages()
        events = sorted(self._event_depicts)
        pairs = [(ev, lang) for ev in events for lang in langs]
        self.conj.setRowCount(len(pairs))
        self._pairs = pairs
        for r, (ev, lang) in enumerate(pairs):
            ev_label = self._cap.entity_label(self._entities.get(ev), lang) \
                or ev
            pair = self._table.get(ev, lang)
            conn = pair[0] if pair else ''
            form = pair[1] if pair else ''
            ev_item = QTableWidgetItem(ev_label)
            lang_item = QTableWidgetItem(lang)
            for it in (ev_item, lang_item):
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.conj.setItem(r, 0, ev_item)
            self.conj.setItem(r, 1, lang_item)
            self.conj.setItem(r, 2, QTableWidgetItem(conn))
            self.conj.setItem(r, 3, QTableWidgetItem(form))
            ex = QTableWidgetItem(self._example_for(r))
            ex.setFlags(ex.flags() & ~Qt.ItemIsEditable)
            ex.setForeground(QColor('#909090'))
            self.conj.setItem(r, 4, ex)
        self._building = False
        # A count of what will be written. The table is read from the grid
        # ONCE, not per row - _effective_table walks the whole grid.
        eff = self._effective_table()
        total = sum(len(self._cap.all_captions(
            row.get('depicts') or [], (row.get('event') or '').strip(),
            self._entities, eff, langs))
            for row in self._rows)
        self.note.setText(tr('{n} caption(s) across {f} file(s) and {l} '
                             'language(s).').format(
            n=total, f=len(self._rows), l=len(langs)))
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(bool(langs))

    def _effective_table(self):
        """A FuegungTable built from what is currently typed in the grid,
        so the preview and the write use the edited values, not the ones the
        dialog opened with."""
        table = self._cap.FuegungTable()
        for r, (ev, lang) in enumerate(getattr(self, '_pairs', [])):
            conn = self.conj.item(r, 2).text() if self.conj.item(r, 2) else ''
            form = self.conj.item(r, 3).text() if self.conj.item(r, 3) else ''
            if conn.strip() or form.strip():
                table.learn(ev, lang, conn, form)
        return table

    def _example_for(self, r):
        ev, lang = self._pairs[r]
        subject = self._example_subject(ev, lang) or tr('(name)')
        ev_label = self._cap.entity_label(self._entities.get(ev), lang) or ev
        return self._cap.build_caption(subject, ev, ev_label, lang,
                                       self._effective_table())

    def _on_cell_changed(self, row, col):
        if self._building or col not in (2, 3):
            return
        self._building = True
        ex = self.conj.item(row, 4)
        if ex is not None:
            ex.setText(self._example_for(row))
        self._building = False

    def result_table(self):
        """The FuegungTable to remember: the edited values."""
        return self._effective_table()

    def with_links(self):
        return self.links_cb.isChecked()

    def _on_accept(self):
        self.accept()


class BulkRenameDialog(QDialog):
    """Bulk rename for the target Commons filenames, in the shape macOS
    Photos and Lightroom use (0.16.0, Harald): you PICK A SCHEME instead of
    writing a template with placeholders.

    The schemes are a table (SCHEMES) - a new one is an entry, not a
    rewrite. Each says which inputs it needs, so the custom text and the
    start number enable themselves only where they mean something; the rest
    stay greyed out the way Photos greys "Anfangsnummer".

    How many trailing digits of the original file name are used is NOT a
    setting any more (0.16.0, Harald: "die Stellenzahl automatisch, im
    Bereich 3-6"). It is derived from the selection - see auto_digits.

    The free template survives as the last entry for anyone who wants
    {name}, {c}, {n}, {date} in an order no scheme offers.

    Extensions are NOT part of a name; the caller re-appends each row's own.
    The example line shows them anyway, because that is what the user will
    see in the table afterwards.
    """

    # key -> (label, builder, needs_text, needs_start)
    # builder(ctx) -> str, with ctx carrying everything a scheme may use.
    SCHEMES = [
        ('text_orig', 'Custom name - original file number',
         lambda c: f"{c['text']}-{c['cam'] or c['seq']}", True, False),
        ('text_seq', 'Custom name - sequence',
         lambda c: f"{c['text']}-{c['seq']}", True, True),
        ('text_xofy', 'Custom name (x of y)',
         lambda c: f"{c['text']} ({c['index']} of {c['total']})",
         True, False),
        # 0.18.19: built from the caption instead of from typed text. The
        # builder falls back on its own - no caption means no person, and
        # the row keeps the running number rather than a name of nothing.
        # 0.18.21: person from the caption, event from the file's own
        # created_during field, joined by whatever the caption options say.
        ('caption_person_event', 'Person and event - original file number',
         lambda c: c['from_caption'] or c['name'] or c['seq'], False, True),
        # 0.19.6 (Harald): the event typed once for the whole series, the
        # person from the caption without the profession, a number per
        # person - "Málaga Film Festival 2026 - Ángela Cervantes - 1".
        ('caption_event_person', 'Event + person',
         lambda c: c['event_person'], False, True),
        ('caption_person', 'Person - original file number',
         lambda c: c['from_caption_only'] or c['name'] or c['seq'],
         False, True),
        ('orig', 'Original file name',
         lambda c: c['name'] or c['seq'], False, False),
        ('orig_seq', 'Original file name - sequence',
         lambda c: f"{c['name']}-{c['seq']}" if c['name'] else c['seq'],
         False, True),
        # The two date schemes are gone (0.18.21, Harald): a capture date
        # in a Commons filename is noise - the date is in the metadata and
        # on the file page. {date} survives in the free template for
        # anyone who does want it.
        ('template', 'Custom template\u2026', None, False, True),
    ]

    # Apple's own range for a camera counter: fewer than 3 digits is not a
    # counter any more, more than 6 no camera writes. Harald: Lumix counts
    # with 6, Canon always with 4.
    DIGITS_MIN = 3
    DIGITS_MAX = 6

    def __init__(self, count, parent=None, sources=None, exts=None,
                 dates=None, captions=None, caption_rows=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Rename {count} files').format(count=count))
        self.setMinimumWidth(520)
        self._count = count
        # Per-row source data, same order as the names this returns.
        self._sources = list(sources or [])
        self._exts = list(exts or [])
        self._dates = list(dates or [])
        # 0.18.19: the caption of each row, for the two caption schemes.
        self._captions = list(captions or [])
        # 0.18.21: the full per-row material for the caption schemes -
        # every language's caption plus the created_during field. Built
        # from `captions` when a caller still passes only the plain text,
        # so the older call sites keep working.
        self._caption_rows = list(caption_rows or [
            {'captions': {'en': c}, 'event': '', 'source': ''}
            for c in self._captions])
        # Padded to `count`: a caller may pass fewer caption rows than rows
        # (or none at all - the dialog is used for schemes that never touch
        # a caption), and _context() indexes this per row. Without the
        # padding the caption schemes raised IndexError the moment the
        # dialog was built without captions - caught by test_folder_0160.
        while len(self._caption_rows) < count:
            self._caption_rows.append({'captions': {}, 'event': '',
                                       'source': ''})
        for i, row in enumerate(self._caption_rows):
            if not row.get('source') and i < len(self._sources):
                row['source'] = self._sources[i]
        # Derived once from the selection, not asked for (0.16.0).
        self._digits = self.auto_digits(self._sources)
        self.settings = QSettings(APP_NAME, 'BulkRename')

        form = QFormLayout(self)

        self.scheme_combo = QComboBox()
        for key, label, _b, _t, _s in self.SCHEMES:
            self.scheme_combo.addItem(tr(label), key)
        want = self.settings.value('scheme', 'text_seq')
        idx = self.scheme_combo.findData(want)
        self.scheme_combo.setCurrentIndex(idx if idx >= 0 else 0)
        form.addRow(tr('File naming:'), self.scheme_combo)

        self.text_edit = QLineEdit(self.settings.value('text', '') or '')
        self.text_edit.setPlaceholderText(
            tr('e.g.') + ' Berlinale 2026 Press Conference')
        form.addRow(tr('Custom text:'), self.text_edit)

        # 0.19.6: the event of the "Event + person" scheme. Its own field
        # and its own memory, so the custom text of the other schemes is
        # not overwritten by it (and the other way round).
        self.event_edit = QLineEdit(self.settings.value('event', '') or '')
        self.event_edit.setPlaceholderText(
            tr('e.g.') + ' M\u00e1laga Film Festival 2026')
        self.event_row_label = QLabel(tr('Event:'))
        form.addRow(self.event_row_label, self.event_edit)

        self.start_spin = QSpinBox()
        self.start_spin.setRange(0, 999999)
        self.start_spin.setValue(int(self.settings.value('start', 1)))
        form.addRow(tr('Start number:'), self.start_spin)

        self.template_edit = QLineEdit(self.settings.value('template', '')
                                       or '')
        self.template_edit.setPlaceholderText('{date} {text} {c}')
        # 0.18.21 (Harald): the placeholders have to be explained where
        # they are typed. On BOTH the field and its caption - a tooltip
        # only on the field is missed by anyone who reads the label first.
        # Dashes, not padded columns: a tooltip is drawn in the
        # proportional interface font, where aligned columns fray.
        tpl_help = tr(
            'Placeholders for the free template:\n'
            '{name} - the original file name, without extension\n'
            '{c} - the number the camera wrote into that name\n'
            '{n} - a running number, starting at the start number\n'
            '{text} - whatever stands in the custom text field\n'
            '{date} - the capture date, as YYYY-MM-DD\n'
            'Anything else is taken over as it is.\n'
            'Example: {text} {c} becomes Berlinale 2026 4711')
        self.template_edit.setToolTip(tpl_help)
        self.template_row_label = QLabel(tr('Template:'))
        self.template_row_label.setToolTip(tpl_help)
        form.addRow(self.template_row_label, self.template_edit)

        # The three caption controls, the same widget the naming button
        # shows - one place, one memory (0.18.21).
        self.caption_options = CaptionNameOptions(
            sdc.caption_languages([r.get('captions') or {}
                                   for r in self._caption_rows]), self)
        self.caption_row_label = QLabel(tr('From the caption:'))
        form.addRow(self.caption_row_label, self.caption_options)

        self.preview_lbl = QLabel()
        self.preview_lbl.setWordWrap(True)
        self.preview_lbl.setStyleSheet('color: gray;')
        form.addRow(tr('Example:'), self.preview_lbl)

        self.scheme_combo.currentIndexChanged.connect(self._update_enabled)
        for w in (self.text_edit, self.template_edit):
            w.textChanged.connect(self._update_preview)
        self.event_edit.textChanged.connect(self._invalidate_names)
        self.start_spin.valueChanged.connect(self._update_preview)
        self.caption_options.changed.connect(self._invalidate_names)
        self._update_enabled()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok |
                                   QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    # ── scheme plumbing ──────────────────────────────────────────────────
    def _scheme(self):
        key = self.scheme_combo.currentData()
        for entry in self.SCHEMES:
            if entry[0] == key:
                return entry
        return self.SCHEMES[0]

    def _update_enabled(self):
        """Grey out what the chosen scheme does not use - the same courtesy
        Photos does with its start number."""
        key, _label, _b, needs_text, needs_start = self._scheme()
        is_template = key == 'template'
        self.text_edit.setEnabled(needs_text or is_template)
        self.start_spin.setEnabled(needs_start)
        self.template_edit.setVisible(is_template)
        self.template_row_label.setVisible(is_template)
        is_event_person = key == 'caption_event_person'
        self.event_edit.setVisible(is_event_person)
        self.event_row_label.setVisible(is_event_person)
        from_caption = key.startswith('caption_')
        self.caption_options.setVisible(from_caption)
        self.caption_row_label.setVisible(from_caption)
        # Only the two-part scheme has anything to join or to order.
        self.caption_options.order_combo.setEnabled(key
                                                    == 'caption_person_event')
        self.caption_options.conn_combo.setEnabled(key
                                                   == 'caption_person_event')
        self._invalidate_names()

    @classmethod
    def auto_digits(cls, sources):
        """How many trailing digits to take from the original file names.

        The LARGEST COMMON RUN: every file has to be able to supply the
        digits, so the length of the shortest trailing digit run in the
        selection decides, clamped to DIGITS_MIN..DIGITS_MAX. Names with no
        trailing digits at all are left out of the vote - they can supply
        nothing and fall back to the running number anyway; letting them
        count would drag a set of six-digit Lumix names down to three.

        Returns 0 ("take the whole number") when nothing in the selection
        ends in a digit.
        """
        runs = [len(cls.camera_number(s)) for s in (sources or [])]
        runs = [r for r in runs if r]
        if not runs:
            return 0
        return max(cls.DIGITS_MIN, min(cls.DIGITS_MAX, min(runs)))

    # 0.18.19: the implementation moved to sdc.camera_number so the naming
    # button can use it too. The name stays here - auto_digits and the
    # schemes call it, and so do the tests from 0.16.0.
    camera_number = staticmethod(sdc.camera_number)

    def _context(self, i):
        start = self.start_spin.value()
        width = len(str(start + self._count - 1))
        name = self._sources[i] if i < len(self._sources) else ''
        date = self._dates[i] if i < len(self._dates) else ''
        return {
            'seq': str(start + i).zfill(width),
            'index': str(i + 1),
            'total': str(self._count),
            'name': name,
            'cam': self.camera_number(name, self._digits),
            'date': (date or '')[:10],
            'text': self.text_edit.text().strip(),
            'caption': (self._captions[i]
                        if i < len(self._captions) else ''),
            # Built by sdc.propose_names for the whole selection at once -
            # it is what resolves the collisions, which cannot be decided
            # one row at a time.
            'from_caption': self._caption_names(True)[i],
            'from_caption_only': self._caption_names(False)[i],
            'event_person': self._event_person_names()[i],
        }

    def _invalidate_names(self):
        """Forget the cached caption names and redraw the example."""
        self._caption_cache = {}
        self._update_preview()

    def _caption_names(self, with_event):
        """The caption-built names for the whole selection, cached.

        Cached because _context() asks per row while the preview and
        names() walk every row - without it the whole selection would be
        recomputed once per row.
        """
        cache = getattr(self, '_caption_cache', None)
        if cache is None:
            cache = self._caption_cache = {}
        key = (with_event, self.caption_options.language(),
               self.caption_options.connector(),
               self.caption_options.person_first(),
               self.start_spin.value())
        hit = cache.get(key)
        if hit is None:
            hit = cache[key] = sdc.propose_names(
                self._caption_rows,
                lang=self.caption_options.language(),
                connector=self.caption_options.connector(),
                person_first=self.caption_options.person_first(),
                with_event=with_event, digits=self._digits,
                start=self.start_spin.value())
        return hit

    def _event_person_names(self):
        """The "Event + person" names for the whole selection, cached
        alongside the caption names (same invalidation)."""
        cache = getattr(self, '_caption_cache', None)
        if cache is None:
            cache = self._caption_cache = {}
        key = ('event_person', self.event_edit.text().strip(),
               self.caption_options.language(), self.start_spin.value())
        hit = cache.get(key)
        if hit is None:
            hit = cache[key] = sdc.propose_event_person_names(
                self._caption_rows, self.event_edit.text(),
                lang=self.caption_options.language(),
                start=self.start_spin.value())
        return hit

    def names(self):
        """The final base names (without extension), one per selected row."""
        key, _label, builder, _t, _s = self._scheme()
        out = []
        for i in range(self._count):
            ctx = self._context(i)
            if key == 'template':
                tpl = self.template_edit.text().strip() or '{text} {n}'
                name = (tpl.replace('{n}', ctx['seq'])
                        .replace('{c}', ctx['cam'] or ctx['seq'])
                        .replace('{name}', ctx['name'])
                        .replace('{date}', ctx['date'])
                        .replace('{text}', ctx['text']))
            else:
                name = builder(ctx)
            out.append(' '.join(name.split()).strip(' -') or ctx['seq'])
        # Identical target names collide on Commons, so a scheme that did
        # not separate them gets the running number appended - to ALL of
        # them, otherwise the numbering would look arbitrary.
        if len(set(out)) != len(out):
            out = [f'{n} {self._context(i)["seq"]}'
                   for i, n in enumerate(out)]
        return out

    def _update_preview(self):
        names = self.names()
        if not names:
            self.preview_lbl.setText('')
            return
        first = names[0] + (self._exts[0] if self._exts else '')
        if self._count > 1:
            last = names[-1] + (self._exts[-1] if len(self._exts) ==
                                self._count else '')
            self.preview_lbl.setText(f'{first}  \u2026  {last}')
        else:
            self.preview_lbl.setText(first)

    def _on_accept(self):
        key, _label, _b, needs_text, _s = self._scheme()
        if needs_text and not self.text_edit.text().strip():
            self.text_edit.setFocus()
            return
        if key == 'template' and not self.template_edit.text().strip():
            self.template_edit.setFocus()
            return
        if (key == 'caption_event_person'
                and not self.event_edit.text().strip()):
            self.event_edit.setFocus()
            return
        self.settings.setValue('scheme', key)
        if key == 'caption_event_person':
            self.settings.setValue('event', self.event_edit.text().strip())
        self.settings.setValue('text', self.text_edit.text().strip())
        self.settings.setValue('template', self.template_edit.text().strip())
        self.settings.setValue('start', self.start_spin.value())
        if key.startswith('caption_'):
            self.caption_options.remember()
        self.accept()


# ── Login dialog ───────────────────────────────────────────────────────────────


class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Login – Wikimedia Commons'))
        self.setMinimumWidth(420)
        self.settings = QSettings(APP_NAME, 'Login')

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.url_edit = QLineEdit(self.settings.value(
            'api_url', 'https://commons.wikimedia.org/w/api.php'))
        self.url_edit.setVisible(False)  # hidden; always Commons by default
        self.user_edit = QLineEdit(self.settings.value('username', ''))
        self.user_edit.setPlaceholderText(tr('e.g.') + ' Seewolf@Cammello')
        # Prefilled when a password is stored via Settings -> MediaWiki
        # account; otherwise empty = asked per session (old behavior).
        self.pass_edit = QLineEdit(
            credentials.load_mediawiki_password(
                self.settings, self.user_edit.text()))
        self.pass_edit.setEchoMode(QLineEdit.Password)

        form.addRow(tr('Username:'), self.user_edit)
        form.addRow(tr('Password:'), self.pass_edit)
        layout.addLayout(form)

        hint = QLabel(
            tr('Use a <b>BotPassword</b>: create one at '
            '<a href="https://commons.wikimedia.org/wiki/Special:BotPasswords">'
            'Special:BotPasswords</a> and log in with the name shown there '
            '(e.g. <i>YourName@Cammello</i>).<br><br>'
            'Required grants:'
            '<ul style="margin-top:2px;">'
            '<li>Edit existing pages</li>'
            '<li>Create, edit, and move pages</li>'
            '<li>Upload new files</li>'
            '<li>Upload, replace, and move files</li>'
            '</ul>'))
        hint.setStyleSheet('color: gray; font-size: 11px;')
        hint.setWordWrap(True)
        hint.setOpenExternalLinks(True)
        hint.setTextInteractionFlags(Qt.TextBrowserInteraction)
        layout.addWidget(hint)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_credentials(self):
        self.settings.setValue('api_url', self.url_edit.text())
        self.settings.setValue('username', self.user_edit.text())
        return self.url_edit.text(), self.user_edit.text(), self.pass_edit.text()


# ── OAuth sign-in ────────────────────────────────────────────────────────────
# 0.18.22: only OAuth 2.0 (PKCE) is left. The 1.0a module, its manual "oob"
# code flow and the verifier parser that belonged to it are gone; the
# equivalent for 2.0 is mw_oauth2.code_from_input, which reads the code out
# of a pasted address-bar line.


def store_oauth2_tokens(access, refresh):
    """OAuth 2.0: write the CURRENT pair as one keyring entry. -> bool.

    Called after every refresh too - the server rotates the refresh token,
    so persisting the response pair is what keeps the sign-in alive.

    0.19.4: when the keyring refuses the write (macOS: an entry made by an
    earlier build of the app cannot be changed or deleted by a newer one),
    the pair goes to the settings - and stored_oauth2_tokens() prefers it
    over the keyring. Before, the old, dead pair in the keyring kept being
    read, so every new authorization was followed by "Jwt is expired"."""
    blob = json.dumps({'access': access, 'refresh': refresh})
    s = QSettings(APP_NAME, 'Login')
    if credentials.store(credentials.mw_oauth2_slot(), blob):
        s.remove('oauth2_tokens')       # no stale second copy
        return True
    s.setValue('oauth2_tokens', blob)          # no-backend fallback
    s.sync()
    return False


def stored_oauth2_tokens():
    """-> (access, refresh), ('', '') when not authorized.

    The settings copy exists only while the keyring refused a write, so it
    is always the newer one and wins over the keyring entry."""
    blob = QSettings(APP_NAME, 'Login').value('oauth2_tokens', '')
    if not blob:
        blob = credentials.load(credentials.mw_oauth2_slot())
    if blob:
        try:
            data = json.loads(blob)
            return data.get('access', '') or '', data.get('refresh', '') or ''
        except ValueError:
            pass
    return '', ''


def clear_stored_oauth2():
    credentials.delete(credentials.mw_oauth2_slot())
    credentials.clear_cache()
    s = QSettings(APP_NAME, 'Login')
    s.remove('oauth2_tokens')
    s.sync()


def store_oauth_tokens(token, secret):
    """Write both halves as ONE keyring entry. -> bool success."""
    blob = json.dumps({'token': token, 'secret': secret})
    return credentials.store(credentials.mw_oauth_slot('tokens'), blob)


# 0.18.19 (Harald, after an evening of keychain prompts): once the two
# pre-0.14 slots have been looked for and are gone, stop looking. Each
# lookup is a keychain prompt of its own on macOS, and an installation that
# never had them - or was migrated years ago - paid two of them at every
# single start. The flag is only set after a probe that actually found
# nothing, or after a migration whose deletes were CONFIRMED; never
# speculatively, because a wrong flag would hide a real authorization.
LEGACY_OAUTH_KEY = 'oauth_legacy_slots_gone'


def _legacy_slots_gone(settings=None):
    s = settings or QSettings(APP_NAME, 'Login')
    return bool(s.value(LEGACY_OAUTH_KEY, False, type=bool))


def _mark_legacy_slots_gone(settings=None):
    s = settings or QSettings(APP_NAME, 'Login')
    s.setValue(LEGACY_OAUTH_KEY, True)
    s.sync()


def stored_oauth_tokens():
    """-> (access_token, access_secret), ('', '') if not authorized.

    0.14: both halves live in ONE keyring entry, so this costs a single
    prompt instead of two. Installations from before that still have the two
    separate slots; they are read once and migrated - and since 0.18.19 the
    fact that they are gone is written down, so the next start does not ask
    for them again.
    """
    blob = credentials.load(credentials.mw_oauth_slot('tokens'))
    if blob:
        try:
            data = json.loads(blob)
            if data.get('token') and data.get('secret'):
                return data['token'], data['secret']
        except ValueError:
            pass                    # corrupt entry: fall through and rebuild
    s = QSettings(APP_NAME, 'Login')
    if _legacy_slots_gone(s):
        return (s.value('oauth_token', '') or '',
                s.value('oauth_secret', '') or '')
    tok = credentials.load(credentials.mw_oauth_slot('token'))
    sec = credentials.load(credentials.mw_oauth_slot('secret'))
    if tok and sec:
        # Migrate to the combined entry, then drop the old slots so the next
        # start only ever touches one. The deletes are CHECKED (0.18.19): a
        # delete that quietly failed left the old slots in place, and they
        # were probed again at every start for ever after - which is exactly
        # what Harald ran into.
        if store_oauth_tokens(tok, sec):
            gone_tok = credentials.delete(credentials.mw_oauth_slot('token'))
            gone_sec = credentials.delete(credentials.mw_oauth_slot('secret'))
            if gone_tok and gone_sec:
                _mark_legacy_slots_gone(s)
            else:
                logging.getLogger('Cammello').warning(
                    'The pre-0.14 OAuth keyring entries could not be '
                    'removed; they will be looked for again next time.')
        return tok, sec
    # Nothing there - and nothing there is a permanent answer, because this
    # process is the only writer of those slots.
    _mark_legacy_slots_gone(s)
    return (s.value('oauth_token', '') or '',
            s.value('oauth_secret', '') or '')


def clear_stored_oauth():
    """Remove the authorization locally (keyring + QSettings fallback).

    The server-side grant stays until the user revokes it on
    Special:OAuthManageMyGrants - worth mentioning in the docs."""
    credentials.delete(credentials.mw_oauth_slot('tokens'))
    gone_tok = credentials.delete(credentials.mw_oauth_slot('token'))
    gone_sec = credentials.delete(credentials.mw_oauth_slot('secret'))
    credentials.clear_cache()
    s = QSettings(APP_NAME, 'Login')
    for key in ('oauth_token', 'oauth_secret', 'oauth_username'):
        s.remove(key)
    # 0.18.19: removing the authorization also settles the legacy question -
    # but only when both deletes actually reported success.
    if gone_tok and gone_sec:
        _mark_legacy_slots_gone(s)
    else:
        s.remove(LEGACY_OAUTH_KEY)
    s.sync()


# Authorize threads that refused to stop in time. They are kept here so
# neither Python nor Qt deletes a RUNNING QThread, which is a qFatal and
# takes the whole program with it (Harald's crash, 2026-09-23). Each one
# ends by itself once its run loop notices the stop flag.
_LIVE_WORKERS = []


def _sweep_live_workers():
    """Drop the parked threads that have finished. Cheap, no waiting."""
    for worker in list(_LIVE_WORKERS):
        try:
            running = worker.isRunning()
        except RuntimeError:                 # pragma: no cover - already gone
            running = False
        if not running:
            _LIVE_WORKERS.remove(worker)


def open_in_browser(url, log=None):
    """Open `url` in the default browser; return True if one was started.

    QDesktopServices.openUrl alone is not enough on Linux: it can return
    without anything happening (no xdg-open, or a bundled-library
    environment that breaks the browser launcher). So on Linux the
    launchers are tried with the original (un-bundled) environment first,
    then Qt, then the standard library.
    """
    import shutil
    import subprocess
    import sys
    if sys.platform.startswith('linux'):
        env = dict(os.environ)
        for key in ('LD_LIBRARY_PATH', 'LD_PRELOAD', 'QT_PLUGIN_PATH',
                    'QT_QPA_PLATFORM_PLUGIN_PATH', 'PYTHONHOME',
                    'PYTHONPATH'):
            orig = env.pop(key + '_ORIG', None)
            if orig is not None:
                env[key] = orig
            else:
                env.pop(key, None)
        for cmd in (['xdg-open'], ['gio', 'open'], ['sensible-browser'],
                    ['x-www-browser']):
            if not shutil.which(cmd[0]):
                continue
            try:
                r = subprocess.run(cmd + [url], env=env, timeout=5,
                                   stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
                if r.returncode == 0:
                    return True
                if log:
                    log.info('OAuth: %s exited with %s.', cmd[0],
                             r.returncode)
            except subprocess.TimeoutExpired:
                return True  # launcher is waiting on the browser: started
            except Exception as exc:
                if log:
                    log.info('OAuth: %s failed: %s', cmd[0], exc)
    try:
        if QDesktopServices.openUrl(QUrl(url)):
            return True
    except Exception:
        pass
    try:
        import webbrowser
        return bool(webbrowser.open(url))
    except Exception:
        return False


class OAuthLoginDialog(QDialog):
    """Browser-based OAuth 2.0 sign-in with a copyable authorize link.

    0.18.22: OAuth 1.0a is gone. The consumer is approved for other users,
    OAuth 2 has been the default since 0.17.0 and has carried Harald's own
    uploads since; keeping a second signing path alive meant keeping a
    second set of secrets and a second set of failure modes.

    The loopback callback listens on 127.0.0.1 and is reached from ANY
    browser on this machine, so the link works in a second browser that
    holds a different wiki session. Since 0.18.22 that second browser can
    be CHOSEN instead of copied into - Harald's Firefox is signed in as
    "Seewolf" while the uploads go out as "Harald Krichel" in Vivaldi.

    On success the tokens are stored, the username lands in QSettings
    'Login'/'oauth_username', and the dialog accepts; the caller reads
    .username afterwards.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Wikimedia sign-in (OAuth)'))
        self.setMinimumWidth(520)
        self.settings = QSettings(APP_NAME, 'Login')
        self.username = ''
        self._worker = None
        # 0.12.8: this window is now THE sign-in place, reached from the
        # MediaWiki page and from Settings alike. The bot password is the
        # fallback inside it, so there is no second door with a different
        # room behind it. The caller checks this flag after exec().
        self.use_botpassword = False
        # 0.12.7: the authorization flow used to log NOTHING - Harald's log
        # of a failed sign-in contained not one line about it, so the cause
        # could not be told from the outside. Every station now leaves a
        # trace. No secrets are logged.
        self._log = logging.getLogger('Cammello')

        v = QVBoxLayout(self)
        intro = QLabel(tr(
            'Cammello asks Wikimedia for permission to upload and edit on '
            'Commons in your name. No password is entered in Cammello. '
            'Your browser opens the Wikimedia page; confirm there with '
            '"Allow" and Cammello receives the confirmation automatically.'))
        intro.setWordWrap(True)
        v.addWidget(intro)

        # 0.18.22 (Harald): the dialog is down to ONE way in. The browser
        # chooser (tried and dropped - it did not work on his Mac), the
        # copyable authorization link, the "show the link only" switch and
        # its Copy/Open buttons are all gone: "das Programm soll ja
        # moeglichst einfach fuer Benutzer sein". Press the button, the
        # default browser opens, done. What is left for the rare case is
        # the paste field below, which the browser's own address bar feeds.
        self.start_btn = QPushButton(tr('Start authorization'))
        self.start_btn.clicked.connect(self._start)
        v.addWidget(self.start_btn)

        # Revealed once the authorize URL is shown: if the loopback catch
        # fails, the code sits in the browser's address bar and pasting the
        # whole line works (mw_oauth2.code_from_input).
        self.verifier_row = QWidget()
        vr = QHBoxLayout(self.verifier_row)
        vr.setContentsMargins(0, 0, 0, 0)
        vr.addWidget(QLabel(tr('Confirmation code or URL:')))
        self.verifier_edit = QLineEdit()
        self.verifier_edit.setPlaceholderText(
            tr('paste the code - or the whole address from the browser'))
        self.verifier_edit.setToolTip(tr(
            'If the browser jumps to a 127.0.0.1 address - even one that '
            'fails to load - copy that entire address from the address bar '
            'and paste it here; Cammello reads the confirmation out of it.'))
        self.verifier_edit.returnPressed.connect(self._finish_paste)
        vr.addWidget(self.verifier_edit, 1)
        self.finish_btn = QPushButton(tr('Finish'))
        self.finish_btn.clicked.connect(self._finish_paste)
        vr.addWidget(self.finish_btn)
        self.verifier_row.setVisible(False)
        # Only shown when no browser could be started (see _on_oauth2_url).
        self.link_edit = QLineEdit()
        self.link_edit.setReadOnly(True)
        self.link_edit.setVisible(False)
        v.addWidget(self.link_edit)
        v.addWidget(self.verifier_row)

        self.status_label = QLabel('')
        self.status_label.setWordWrap(True)
        v.addWidget(self.status_label)

        # Fallback, deliberately small and at the bottom: OAuth is the way
        # in, the bot password is what remains when a consumer is blocked or
        # unavailable.
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.botpassword_btn = QPushButton(tr('Sign in with a bot password…'))
        self.botpassword_btn.setToolTip(
            tr('Fallback: sign in with a bot password instead of the '
               'browser authorization.'))
        self.botpassword_btn.clicked.connect(self._choose_botpassword)
        buttons.addButton(self.botpassword_btn, QDialogButtonBox.ActionRole)
        buttons.rejected.connect(self.reject)
        v.addWidget(buttons)

    # ── worker plumbing ──────────────────────────────────────────────────

    def _start(self):
        # Deliberately NOT persisted (0.12.8): see the constructor. The old
        # keys are dropped so a later re-read cannot resurrect a state the
        # user set once and forgot.
        self.settings.remove('oauth_show_only')
        self.settings.remove('oauth_oob')
        self.settings.sync()
        # 0.18.22: a previous attempt may still have a worker on the wire -
        # its loopback server holds port 8127, and it can deliver a late
        # succeeded/failed into a dialog that has moved on. Harald's log of
        # 2026-09-23 shows exactly that sequence: one attempt fails with
        # HTTP 403, the next succeeds 15 seconds later, and the app dies
        # right after. Stop the old one before starting a new one.
        self._stop_worker()
        self.start_btn.setEnabled(False)
        self._set_status(tr('Starting…'), 'orange')
        self._log.info('OAuth sign-in started.')
        self._start_oauth2()

    def _start_oauth2(self):
        self._set_status(tr('Waiting for authorization in the browser…'),
                         'orange')
        # NO parent (0.18.23). With parent=self the worker was a CHILD of
        # the dialog, so tearing the dialog down deleted the QThread - and
        # Qt calls qFatal("QThread: Destroyed while thread is still
        # running"), which is abort(), not an exception. That is exactly
        # what Harald's crash log of 2026-09-23 shows. Python keeps it
        # alive through self._worker and _LIVE_WORKERS instead.
        self._worker = mw_oauth2.OAuth2AuthorizeWorker()
        self._worker.ready.connect(self._on_oauth2_url)
        self._worker.succeeded.connect(self._on_oauth2_success)
        self._worker.failed.connect(self._on_failure)
        self._worker.start()

    def _on_oauth2_url(self, url):
        self._log.info('OAuth: authorization link ready (%s).',
                       url.split('?', 1)[0] if url else '-')
        opened = open_in_browser(url, self._log) if url else False
        if url and not opened:
            # 0.18.31: nothing could start a browser (seen on Fedora: the
            # button did nothing). Show the link so it can be copied by hand.
            self.link_edit.setText(url)
            self.link_edit.setVisible(True)
            self._set_status(tr('Could not open the browser. Copy the link '
                                'below into a browser, then paste the '
                                'result here.'), 'red')
        self.verifier_row.setVisible(True)
        self.verifier_edit.setPlaceholderText(
            tr('If nothing happens: paste the address bar line here'))

    def _finish_paste(self):
        worker = self._worker
        if worker is not None and hasattr(worker, 'finish_with_code'):
            if not worker.finish_with_code(self.verifier_edit.text()):
                self._set_status(tr('No authorization code found in the '
                                    'pasted text.'), 'red')

    def _on_oauth2_success(self, access, refresh, username):
        self._log.info('OAuth 2.0: authorization completed for user '
                       '"%s".', username)
        store_oauth2_tokens(access, refresh)
        self.settings.setValue('oauth_username', username)
        self.settings.sync()
        self.username = username
        self.accept()

    def _on_failure(self, message):
        self._log.warning('OAuth: authorization failed: %s', message)
        self._set_status(message, 'red')
        # 0.18.22: the failed worker is stopped here, not left running.
        # Before, it kept its loopback server (and the port) and could
        # still deliver a late result after a second attempt had started.
        self._stop_worker()
        self.start_btn.setEnabled(True)

    def _set_status(self, text, color):
        self.status_label.setText(text)
        self.status_label.setStyleSheet(f'color: {color}')

    def _choose_botpassword(self):
        """Leave for the bot-password path; the caller reads the flag."""
        self._log.info('OAuth: user chose the bot-password fallback.')
        self.use_botpassword = True
        self.reject()

    def _stop_worker(self):
        """Stop the authorize worker and release the port (idempotent).

        Disconnects first: a worker that is being torn down must not be
        able to fire succeeded/failed into a dialog that no longer expects
        it. Then cancel/stop, then wait - the port stays bound until the
        thread is really gone.

        A thread that does NOT stop in time is parked in _LIVE_WORKERS
        rather than dropped. Dropping it would let Python collect it, and
        deleting a running QThread is a qFatal - the abort() in Harald's
        crash log. Parked threads end on their own (the run loop has a
        timeout) and are swept up on the next call.
        """
        _sweep_live_workers()
        worker = self._worker
        self._worker = None
        if worker is None:
            return
        for signal in ('ready', 'succeeded', 'failed'):
            sig = getattr(worker, signal, None)
            if sig is not None:
                try:
                    sig.disconnect()
                except TypeError:            # nothing was connected
                    pass
        for name in ('cancel', 'stop'):
            fn = getattr(worker, name, None)
            if callable(fn):
                try:
                    fn()
                except Exception:            # pragma: no cover
                    pass
        if worker.isRunning():
            worker.wait(2000)
        if worker.isRunning():
            self._log.warning('OAuth: the authorization thread did not stop '
                              'in time; it is parked until it does.')
            setter = getattr(worker, 'setParent', None)
            if callable(setter):
                setter(None)
            _LIVE_WORKERS.append(worker)

    def done(self, result):
        """Every way out of this dialog goes through here.

        accept(), reject(), Escape and the window's close button all call
        done(), so this is the ONE place that is guaranteed to run before
        the dialog is torn down - and the worker must be gone by then.
        """
        self._stop_worker()
        super().done(result)

    def reject(self):
        if self._worker is not None and self._worker.isRunning():
            self._log.info('OAuth: sign-in cancelled by the user.')
        # done() does the stopping; the port must not stay bound after a
        # cancelled sign-in, or the next attempt cannot bind it.
        super().reject()


# ── Structured editor: language list, example, captions editor ──────────────────

# Curated language list for the caption dropdown (code, display name).

class FocusOutTextEdit(QTextEdit):
    """QTextEdit that emits editingFinished when it loses focus.

    QTextEdit has no built-in editingFinished (unlike QLineEdit); this lets the
    raw description editor commit to the table on field switch instead of per
    keystroke.
    """
    editingFinished = pyqtSignal()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.editingFinished.emit()



class _VGrip(QWidget):
    """A thin horizontal grip strip that lets the user drag-resize the height of
    a target widget. Used to make the extra-wikitext box resizable."""

    def __init__(self, target, min_height, parent=None):
        super().__init__(parent)
        self._target = target
        self._min_height = min_height
        self.setFixedHeight(7)
        self.setCursor(Qt.SizeVerCursor)
        self.setToolTip(tr('Drag to resize the field'))
        self.setStyleSheet('background:#b0b0b0; border-radius:3px; margin:1px 0;')
        self._press_y = None
        self._start_h = 0

    def mousePressEvent(self, event):
        self._press_y = event.globalPos().y()
        self._start_h = self._target.height()

    def mouseMoveEvent(self, event):
        if self._press_y is None:
            return
        delta = event.globalPos().y() - self._press_y
        self._target.setFixedHeight(max(self._min_height, self._start_h + delta))

    def mouseReleaseEvent(self, event):
        self._press_y = None



class NoWheelComboBox(QComboBox):
    """A combo box that IGNORES the mouse wheel (0.12.8).

    Inside a scrollable form, Qt's default is a trap: the wheel over a combo
    changes its VALUE instead of scrolling the page. Harald hit the worst
    version of it - the caption-language combos carry two ACTION entries
    ("Other (ISO code)…", "Remove saved language…"), so scrolling the
    MediaWiki page with the touchpad kept landing on one and popping up the
    ISO-code dialog.

    Ignoring the event lets it fall through to the scroll area, which is
    what the gesture meant. The value can still be changed by clicking,
    by keyboard, and by the wheel once the popup is OPEN - only the
    accidental path is closed.
    """

    def wheelEvent(self, event):
        event.ignore()


class PresetComboBox(NoWheelComboBox):
    """An editable combo that behaves like the QLineEdit it replaces.

    Built for the license and copyright-status fields (0.12.14): the values
    are a short, well-known set, but they are Q-numbers and template names
    that nobody recites from memory. The DROPDOWN shows readable entries
    ("CC BY-SA 4.0 (Q18199165)"); picking one puts the bare VALUE in the
    field, so everything downstream - settings, description export, upload -
    keeps seeing exactly the same string as before. Typing something else
    stays possible: unusual licenses must not become unreachable.

    The QLineEdit surface below (text/setText/textChanged/placeholder) is
    what makes this a drop-in replacement; several modules and the settings
    mirror talk to these fields as if they were line edits.
    """

    textChanged = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.activated.connect(self._apply_choice)
        self.lineEdit().textChanged.connect(self.textChanged)

    def add_choice(self, label, value):
        """Add one dropdown entry: readable label, bare value behind it."""
        self.addItem(f'{label} ({value})', value)

    def _apply_choice(self, index):
        value = self.itemData(index)
        if value is not None:
            self.setEditText(value)

    # ── QLineEdit-compatible surface ────────────────────────────────────
    def text(self):
        return self.currentText()

    def setText(self, text):
        self.setEditText(text)

    def placeholderText(self):
        return self.lineEdit().placeholderText()

    def setPlaceholderText(self, text):
        self.lineEdit().setPlaceholderText(text)

    def echoMode(self):
        return self.lineEdit().echoMode()

    def setEchoMode(self, mode):
        self.lineEdit().setEchoMode(mode)


def mirror_preset_combo(primary):
    """A second PresetComboBox with the same entries, kept in sync.

    mirror_line_edit would hand back a plain QLineEdit - the Settings page
    would then show a text box where the module shows a dropdown.
    """
    m = PresetComboBox()
    for i in range(primary.count()):
        m.addItem(primary.itemText(i), primary.itemData(i))
    m.setEditText(primary.text())
    m.setPlaceholderText(primary.placeholderText())
    link_line_edits(primary, m)
    return m


class CollapsibleGroupBox(QWidget):
    """A section with a simple collapse arrow.

    The header is a checkable QToolButton showing an arrow (down = expanded,
    right = collapsed) plus the section title; clicking it toggles the framed
    content widget. Keeps the isCheckable/setChecked/isChecked/title interface
    of the previous QGroupBox-based version.

    0.12.8: the arrow is a TEXT glyph, not QToolButton.setArrowType. The
    style-drawn arrow is tiny and grey - Harald asked for something more
    noticeable - and its size is decided by the platform style, so there is
    no reliable way to enlarge it. A glyph in the button text scales with
    the heading font and takes the heading's accent colour, which makes it
    visible in both colour schemes for free. title() still returns the
    plain title; the glyph never enters it.
    """

    # Heading size relative to the UI font. History, because it was tuned by
    # eye: 1.25 was too loud, 1.0 too quiet - Harald asked for the step in
    # between, so 1.125. Keep it a factor, never a pt value: the UI font is
    # adjustable (0.12.7) and the headings must follow it.
    TITLE_FONT_FACTOR = 1.125
    ARROW_EXPANDED = '▼'
    ARROW_COLLAPSED = '▶'

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self._btn = QToolButton(self)
        self._btn.setObjectName('groupTitle')
        self._title = title
        self._btn.setCheckable(True)
        self._btn.setChecked(True)
        self._btn.setArrowType(Qt.NoArrow)
        self._btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self._apply_title(True)
        self._btn.setCursor(Qt.PointingHandCursor)
        # Size: a touch above the body text (TITLE_FONT_FACTOR), together
        # with the weight and the accent colour from
        # constants.group_title_style. Rounded to a whole point so the
        # heading does not land on a fractional size that the platform
        # renders at an unpredictable weight.
        f = self._btn.font()
        base = f.pointSizeF() if f.pointSizeF() > 0 else f.pointSize()
        if base > 0 and self.TITLE_FONT_FACTOR != 1.0:
            f.setPointSizeF(round(base * self.TITLE_FONT_FACTOR))
        f.setBold(True)
        self._btn.setFont(f)

        self.content = QFrame(self)
        self.content.setObjectName('groupContent')

        # 0.15.0: the red missing-fields dot is its own label NEXT TO the
        # title button - QToolButton text is single-colour, so a coloured
        # dot inside the title itself is impossible without an icon file.
        self._dot = QLabel(self.ATTENTION_DOT, self)
        self._dot.setStyleSheet('color:#d03030;')
        self._dot.setToolTip(tr('Strongly recommended fields in this '
                                'section are still empty.'))
        self._dot.hide()

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(4)
        head.addWidget(self._btn)
        head.addWidget(self._dot)
        head.addStretch()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 4, 0, 4)
        outer.setSpacing(4)
        outer.addLayout(head)
        outer.addWidget(self.content)

        self._btn.toggled.connect(self._on_toggled)

    # 0.15.0 (Harald): a red dot on the heading when a strongly recommended
    # field inside is still empty - so the group can START COLLAPSED
    # without hiding that something is missing. A text glyph for the same
    # reason the arrow is one (0.12.8): it scales with the heading font.
    ATTENTION_DOT = '●'

    def _apply_title(self, expanded):
        arrow = self.ARROW_EXPANDED if expanded else self.ARROW_COLLAPSED
        self._btn.setText(f'{arrow}  {self._title}')

    def set_attention(self, on):
        """Show or clear the red missing-fields dot beside the heading."""
        self._dot.setVisible(bool(on))

    def attention(self):
        # isHidden, not isVisible: inside a non-current module page
        # isVisible() answers False for everything (known Qt trap).
        return not self._dot.isHidden()

    def _on_toggled(self, expanded):
        self.content.setVisible(expanded)
        self._apply_title(expanded)

    # Interface compatibility with the previous QGroupBox-based version.
    def title(self):
        """The plain title, WITHOUT the arrow glyph."""
        return self._title

    def setTitle(self, title):
        self._title = title
        self._apply_title(self._btn.isChecked())

    def setToolTip(self, text):
        """Explain the SECTION - set on the header button as well.

        Qt propagates an unhandled tooltip event to the parent, so setting
        it on the group alone would usually work; but the header is the
        thing a reader points at, and an explicit tooltip there also
        survives if the button ever gets one of its own.
        """
        super().setToolTip(text)
        self._btn.setToolTip(text)

    def isCheckable(self):
        return True

    def isChecked(self):
        return self._btn.isChecked()

    def setChecked(self, on):
        self._btn.setChecked(bool(on))


# ── Mirrored settings widgets ──────────────────────────────────────────────────
#
# A Qt widget can live in exactly ONE layout, but several settings groups are
# wanted in TWO tabs at once (the functional tab AND the Settings tab). The
# solution is a second, independent widget instance ("mirror") that is kept in
# sync with the primary bidirectionally. Persistence (QSettings) stays with
# the primary widgets only, so all existing save/load code is untouched; the
# mirrors write through to the primaries, which also re-fires any slots
# connected to the primaries (e.g. the effective-wikitext refresh).
#
# Every sync handler compares before setting, so the update chain terminates
# regardless of whether the setter emits its change signal unconditionally.


def link_line_edits(a, b):
    """Keep two QLineEdits' text in sync, in both directions."""
    def _to(dst):
        def _h(text):
            if dst.text() != text:
                dst.setText(text)
        return _h
    a.textChanged.connect(_to(b))
    b.textChanged.connect(_to(a))


def link_checkboxes(a, b):
    def _to(dst):
        def _h(checked):
            if dst.isChecked() != checked:
                dst.setChecked(checked)
        return _h
    a.toggled.connect(_to(b))
    b.toggled.connect(_to(a))


def link_combos(a, b):
    def _to(dst):
        def _h(index):
            if dst.currentIndex() != index:
                dst.setCurrentIndex(index)
        return _h
    a.currentIndexChanged.connect(_to(b))
    b.currentIndexChanged.connect(_to(a))


def mirror_line_edit(primary):
    """A new QLineEdit mirroring the primary (text, placeholder, echo mode)."""
    m = QLineEdit(primary.text())
    m.setPlaceholderText(primary.placeholderText())
    m.setEchoMode(primary.echoMode())
    link_line_edits(primary, m)
    return m


def mirror_checkbox(primary, text=None):
    m = QCheckBox(text if text is not None else primary.text())
    m.setChecked(primary.isChecked())
    m.setToolTip(primary.toolTip())
    link_checkboxes(primary, m)
    return m


def mirror_combo(primary):
    m = QComboBox()
    m.setSizeAdjustPolicy(primary.sizeAdjustPolicy())
    for i in range(primary.count()):
        m.addItem(primary.itemText(i), primary.itemData(i))
    m.setCurrentIndex(primary.currentIndex())
    m.setToolTip(primary.toolTip())
    link_combos(primary, m)
    return m


def apply_form_ratio(form, label_width=FORM_LABEL_WIDTH):
    """Give a QFormLayout narrow labels and wide fields (~30:70).

    QFormLayout has no column-stretch API, so this fixes each label to
    label_width (with word wrap) and lets the field column take the rest.
    Call after all rows have been added.
    """
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    for i in range(form.rowCount()):
        item = form.itemAt(i, QFormLayout.LabelRole)
        if item is None:
            continue
        lbl = item.widget()
        if isinstance(lbl, QLabel):
            lbl.setFixedWidth(label_width)
            lbl.setWordWrap(True)
        elif lbl is not None:
            # A composite label (e.g. caption + "Suggest" button, see
            # _label_with_button): pin it to the same column width so the
            # 30:70 ratio holds for those rows too.
            lbl.setFixedWidth(label_width)



class HeaderResizeCursorFilter(QObject):
    """Shows a horizontal-split cursor when the mouse hovers a draggable
    column boundary of a QHeaderView. Qt does this natively in most setups,
    but not reliably with app-level stylesheets on macOS; this filter makes
    it deterministic."""

    MARGIN = 5

    def __init__(self, header):
        super().__init__(header)
        self._header = header
        header.setMouseTracking(True)
        header.installEventFilter(self)

    def _on_boundary(self, x):
        h = self._header
        for i in range(h.count()):
            if h.isSectionHidden(i):
                continue
            edge = h.sectionViewportPosition(i) + h.sectionSize(i)
            if abs(x - edge) <= self.MARGIN:
                # The edge is draggable if the section left of it is
                # Interactive (Fixed/Stretch edges cannot be dragged).
                if h.sectionResizeMode(i) == QHeaderView.Interactive:
                    return True
        return False

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseMove:
            if self._on_boundary(event.pos().x()):
                self._header.setCursor(Qt.SplitHCursor)
            else:
                self._header.unsetCursor()
        elif event.type() == QEvent.Leave:
            self._header.unsetCursor()
        return False


class CappedRowHeightDelegate(QStyledItemDelegate):
    """Item delegate that limits how tall a word-wrapped cell may become.

    The table's vertical header uses QHeaderView.ResizeToContents, so a row
    grows until the whole wrapped text of every cell fits. For the Wikitext
    column (the effective description) that can be dozens of lines. This
    delegate reports at most max_lines lines as its size hint; text beyond
    that is clipped by the painter. The complete text remains available in
    the cell's tooltip, which is set in MWEditorMixin._refresh_effective.
    """

    def __init__(self, max_lines=WIKITEXT_MAX_LINES, parent=None):
        super().__init__(parent)
        self.max_lines = max(1, int(max_lines))

    def sizeHint(self, option, index):
        hint = super().sizeHint(option, index)
        # Padding: same top/bottom margin Qt adds around the text (2 x 4 px).
        cap = option.fontMetrics.lineSpacing() * self.max_lines + 8
        if hint.height() > cap:
            hint.setHeight(cap)
        return hint


class UploadProgressDialog(QDialog):
    """Modeless progress window shown while an upload run is going on.

    Cancel does not kill the worker thread; it asks it to stop after the file
    it is currently working on (see UploadWorker.cancel), so no file is left
    half-uploaded on Commons. The dialog has no close button in its title bar:
    it is closed by the upload finishing or by Cancel + finishing.
    """

    cancel_requested = pyqtSignal()

    def __init__(self, total, parent=None, verb=None, title=None):
        """verb/title are optional and default to the upload wording, so all
        existing call sites are unchanged; the culling folder export passes
        verb='Copying'."""
        super().__init__(parent)
        self.setWindowTitle(title or tr('Upload') + f' - {APP_NAME}')
        self.setMinimumWidth(460)
        self.setWindowFlags(
            (self.windowFlags() | Qt.CustomizeWindowHint)
            & ~Qt.WindowCloseButtonHint)
        self.setStyleSheet(current_input_style())
        self.total = total
        self._verb = verb or tr('Uploading')
        self._cancelling = False
        # QDialog.close() raises a close event, and QDialog handles it by
        # calling reject(). Since reject() is overridden below to mean "the
        # user wants to cancel", close() alone would NOT close this window
        # (0.9.11 bug: the progress window stayed on screen after the upload
        # had finished). force_close() is the way out for the caller.
        self._closable = False

        layout = QVBoxLayout(self)
        self.headline = QLabel(tr('{verb} {i} of {total} file(s)…').format(
            verb=self._verb, i=0, total=total))
        f = self.headline.font()
        f.setBold(True)
        self.headline.setFont(f)
        layout.addWidget(self.headline)

        self.detail = QLabel(tr('Preparing…'))
        self.detail.setWordWrap(True)
        self.detail.setStyleSheet('color: gray;')
        layout.addWidget(self.detail)

        self.bar = QProgressBar()
        self.bar.setMinimum(0)
        self.bar.setMaximum(max(1, total))
        self.bar.setValue(0)
        layout.addWidget(self.bar)

        row = QHBoxLayout()
        row.addStretch()
        self.cancel_btn = QPushButton(tr('Cancel'))
        self.cancel_btn.clicked.connect(self._on_cancel)
        row.addWidget(self.cancel_btn)
        layout.addLayout(row)

    def _on_cancel(self):
        if self._cancelling:
            return
        self._cancelling = True
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setText(tr('Cancelling…'))
        self.detail.setText(tr('Cancelling: the file currently being uploaded is '
                            'finished first, then the run stops.'))
        self.cancel_requested.emit()

    def set_current(self, index, filename):
        """index is 0-based; called when a file starts uploading."""
        if self._cancelling:
            return
        self.headline.setText(tr('{verb} {i} of {total} file(s)…').format(
            verb=self._verb, i=index + 1, total=self.total))
        self.detail.setText(filename)

    def set_done(self, count):
        self.bar.setValue(min(count, self.bar.maximum()))

    def set_total(self, total):
        """0.18.3: the camera import does not know how many files it will
        copy until it has walked the card, so the dialog opens with 0 and
        learns the real number here."""
        self.total = total
        self.bar.setMaximum(max(1, total))
        self.headline.setText(tr('{verb} {i} of {total} file(s)…').format(
            verb=self._verb, i=0, total=total))

    def set_detail(self, text):
        """Free-text second line, used while a run is still preparing."""
        if not self._cancelling:
            self.detail.setText(text)

    def force_close(self):
        """Close the window for real. Called by MainWindow.on_finished."""
        self._closable = True
        self.accept()

    def reject(self):
        # Esc must not close the window and leave the upload running blind: it
        # means "cancel" instead. Only force_close() gets through.
        if self._closable:
            super().reject()
        else:
            self._on_cancel()

    def closeEvent(self, event):
        if self._closable:
            event.accept()
        else:
            self._on_cancel()
            event.ignore()


class FileDropTableWidget(QTableWidget):
    """QTableWidget that accepts image files dropped onto it.

    Dropped files with a known image extension (and immediate image files
    inside a dropped folder) are passed to on_files_dropped as a list of
    absolute paths. Files with unsupported extensions, non-existent paths
    and per-URL exceptions are skipped so a single bad entry does not abort
    the whole drop.
    """

    def __init__(self, rows, cols, on_files_dropped=None, logger=None,
                 on_rename=None, parent=None, on_workflow_dropped=None):
        super().__init__(rows, cols, parent)
        self._on_files_dropped = on_files_dropped
        # 0.18.29: a dropped .cammello file is a workflow, not a picture.
        self._on_workflow_dropped = on_workflow_dropped
        self._logger = logger
        # F2 = rename (Lightroom habit): one selected row edits its target
        # filename inline, several open the bulk-rename dialog. The callback
        # lives in MainWindow; None keeps Qt's default F2 (edit current cell).
        self._on_rename = on_rename
        # IMPORTANT: only accept drops on the widget itself. This is exactly
        # the configuration that worked in 0.7.2. Do NOT additionally call
        # viewport().setAcceptDrops(True) or setDragDropMode(...): doing so
        # lets QAbstractItemView's built-in item-drop handling intercept the
        # drop and collapse a multi-file drop down to a single item.
        self.setAcceptDrops(True)

    def _collect(self, urls):
        paths = []
        skipped = 0
        for url in urls:
            try:
                path = url.toLocalFile()
                if not path:
                    skipped += 1
                    continue
                if os.path.isdir(path):
                    # Immediate image files inside a dropped folder (not recursive).
                    try:
                        entries = sorted(os.listdir(path))
                    except OSError as e:
                        if self._logger:
                            self._logger.warning(
                                'Could not list dropped folder %r: %s', path, e)
                        continue
                    for name in entries:
                        full = os.path.join(path, name)
                        try:
                            if (os.path.isfile(full)
                                    and os.path.splitext(name)[1].lower()
                                        in IMAGE_EXTS):
                                paths.append(full)
                        except OSError:
                            pass
                elif (os.path.isfile(path)
                        and os.path.splitext(path)[1].lower() in IMAGE_EXTS):
                    paths.append(path)
                else:
                    skipped += 1
            except Exception as e:
                skipped += 1
                if self._logger:
                    self._logger.warning(
                        'Skipping dropped URL %r: %s', url, e)
        if skipped and self._logger:
            self._logger.debug(
                '%d dropped item(s) skipped (unsupported / not a file).', skipped)
        return paths

    def keyPressEvent(self, event):
        # F2 = rename, before Qt's default (edit whatever cell is current):
        # the callback decides between inline single rename and bulk dialog.
        if (self._on_rename is not None and event.key() == Qt.Key_F2
                and not event.modifiers()):
            event.accept()
            self._on_rename()
            return
        super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            workflows = [u.toLocalFile() for u in event.mimeData().urls()
                         if u.isLocalFile()
                         and u.toLocalFile().lower().endswith('.cammello')]
            if workflows and self._on_workflow_dropped:
                event.acceptProposedAction()
                self._on_workflow_dropped(workflows[0])
                return
            paths = self._collect(event.mimeData().urls())
            if paths and self._on_files_dropped:
                self._on_files_dropped(paths)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class FlowLayout(QLayout):
    """A layout that arranges its items left-to-right and wraps to the next
    line when the width runs out (like word wrapping). Used for button rows so
    they never force a wide minimum width that would push neighbours off-screen.

    Adapted from Qt's official FlowLayout example.
    """

    def __init__(self, parent=None, margin=0, spacing=8):
        super().__init__(parent)
        if parent is not None:
            self.setContentsMargins(margin, margin, margin, margin)
        self._spacing = spacing
        self._items = []

    def addItem(self, item):        # noqa: N802 (Qt override)
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):        # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):        # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientations(Qt.Orientation(0))

    def hasHeightForWidth(self):    # noqa: N802
        return True

    def heightForWidth(self, width):    # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect):    # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self):             # noqa: N802
        return self.minimumSize()

    def minimumSize(self):          # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def _do_layout(self, rect, test_only):
        x, y = rect.x(), rect.y()
        line_height = 0
        for item in self._items:
            # Use the LARGER of sizeHint and minimumSize: a squeezed row used
            # to hand a button less width than it paints, which made the
            # neighbours visually overlap (0.12.5).
            size = item.sizeHint().expandedTo(item.minimumSize())
            w, h = size.width(), size.height()
            next_x = x + w + self._spacing
            if next_x - self._spacing > rect.right() and line_height > 0:
                x = rect.x()
                y = y + line_height + self._spacing
                next_x = x + w + self._spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), size))
            x = next_x
            line_height = max(line_height, h)
        return y + line_height - rect.y()


# ── Toolbar helpers (0.12.4) ─────────────────────────────────────────────────

TOOLBAR_HEIGHT = 24        # compact control height for the tab toolbars


TOOLBAR_SEPARATOR_NAME = 'cammelloToolbarSeparator'


# ── Toolbar pictograms (0.18.18) ─────────────────────────────────────────────
#
# Harald: "Die Tool-Leiste ist zu breit, wir muessen Text-Buttons in Symbole
# aendern." Four of the labels are the wide ones, and only one of them has a
# usable system icon (the folder). Qt's standard set has nothing for a
# camera, an eject or a filter, and a font glyph was already tried once in
# 0.18.x - the reload arrow rendered as a hairline, and as tofu where the
# fallback font had no such character. So these are PAINTED, like the colour
# swatches: no asset files, no font dependency, and they take the current
# text colour so they stay legible in both schemes.

# ── Lucide icons (0.18.20) ───────────────────────────────────────────────
# One drawn set instead of the hand-made pictograms below, so every symbol
# in the app comes from the same hand. Lucide is the set RapidRaw uses:
# single-colour 24x24 strokes on `currentColor`, ISC licence (the licence
# file ships next to the SVGs). Only the icons actually used are in the
# repo - a few hundred bytes each, no new dependency beyond PyQt5.QtSvg.
LUCIDE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          'assets', 'icons')
# name used in the code -> file name in assets/icons
LUCIDE_NAMES = {
    'camera': 'camera',
    'eject': 'eject',
    'filter': 'funnel',
    'filter_dot': 'funnel',          # same funnel, plus a drawn dot
    'filter_off': 'funnel-x',
    'nametag': 'tag',
    'pencil': 'pencil',
    'folder': 'folder-open',
    'reload': 'refresh-cw',
}
_LUCIDE_CACHE = {}


def lucide(kind, color, size=18):
    """A QIcon from the bundled Lucide SVG, inked in `color`.

    Falls back to pictogram() when QtSvg is missing or the file cannot be
    read, so a build that lost the assets still shows a symbol instead of
    an empty button. Results are cached: the icons are repainted on every
    colour-scheme change and on every filter toggle.
    """
    key = (kind, QColor(color).name(), int(size))
    hit = _LUCIDE_CACHE.get(key)
    if hit is not None:
        return hit
    icon = _lucide_draw(kind, color, size)
    if icon is None:
        icon = pictogram(kind if kind in PICTOGRAMS else 'camera', color, size)
    _LUCIDE_CACHE[key] = icon
    return icon


def _lucide_draw(kind, color, size):
    """The actual render; None when it cannot be done."""
    if QSvgRenderer is None:
        return None
    fname = LUCIDE_NAMES.get(kind)
    if not fname:
        return None
    try:
        with open(os.path.join(LUCIDE_DIR, fname + '.svg'),
                  encoding='utf-8') as fh:
            svg = fh.read()
    except OSError:
        logging.debug('Lucide icon %s not readable', fname)
        return None
    ink = QColor(color)
    # The SVG paints with `currentColor`, which QSvgRenderer does not
    # resolve - substituting the literal colour is what inks the icon, and
    # it is what lets the same file serve the light and the dark scheme.
    svg = svg.replace('currentColor', ink.name())
    renderer = QSvgRenderer(svg.encode('utf-8'))
    if not renderer.isValid():
        return None
    scale = 4
    pm = QPixmap(int(size * scale), int(size * scale))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(p, QRectF(0, 0, size * scale, size * scale))
    if kind == 'filter_dot':
        # "folded away AND something is filtered" - see _cull_update_icons.
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        r = size * scale
        p.drawEllipse(QPointF(r * 0.78, r * 0.78), r * 0.20, r * 0.20)
    p.end()
    pm.setDevicePixelRatio(float(scale))
    return QIcon(pm)


PICTOGRAMS = ('camera', 'eject', 'filter', 'filter_dot', 'filter_off',
              'nametag')


def pictogram(kind, color, size=18):
    """A QIcon drawn on the fly. `color` is anything QColor accepts.

    Drawn at 4x and handed to QIcon as a device-pixel-ratio pixmap, which
    is what keeps the diagonals smooth on a Retina display instead of
    stair-stepping like a 18 px bitmap would.
    """
    scale = 4
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.scale(scale, scale)
    ink = QColor(color)
    pen = QPen(ink)
    pen.setWidthF(1.6)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    s = float(size)

    if kind == 'camera':
        # Body, lens, and the little viewfinder bump - the shape reads as a
        # camera even at 18 px, which a detailed drawing would not.
        body = QRectF(s * 0.12, s * 0.30, s * 0.76, s * 0.50)
        p.drawRoundedRect(body, s * 0.10, s * 0.10)
        p.drawEllipse(QPointF(s * 0.50, s * 0.55), s * 0.16, s * 0.16)
        p.drawLine(QPointF(s * 0.34, s * 0.30), QPointF(s * 0.40, s * 0.20))
        p.drawLine(QPointF(s * 0.40, s * 0.20), QPointF(s * 0.60, s * 0.20))
        p.drawLine(QPointF(s * 0.60, s * 0.20), QPointF(s * 0.66, s * 0.30))
    elif kind == 'eject':
        # The universal eject mark: triangle over a bar.
        tri = QPolygonF([QPointF(s * 0.50, s * 0.18),
                         QPointF(s * 0.86, s * 0.58),
                         QPointF(s * 0.14, s * 0.58)])
        p.setBrush(ink)
        p.drawPolygon(tri)
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.70, s * 0.72, s * 0.14),
                          s * 0.06, s * 0.06)
    elif kind in ('filter', 'filter_dot', 'filter_off'):
        # A funnel. `filter_dot` adds a filled mark for "collapsed, and
        # something IS filtered" - the state where hidden controls would
        # otherwise hide the reason images are missing. `filter_off` strikes
        # the funnel through, for the switch that clears the filter.
        funnel = QPolygonF([QPointF(s * 0.16, s * 0.22),
                            QPointF(s * 0.84, s * 0.22),
                            QPointF(s * 0.57, s * 0.54),
                            QPointF(s * 0.57, s * 0.86),
                            QPointF(s * 0.43, s * 0.78),
                            QPointF(s * 0.43, s * 0.54)])
        p.drawPolygon(funnel)
        if kind == 'filter_dot':
            p.setBrush(ink)
            p.drawEllipse(QPointF(s * 0.80, s * 0.76), s * 0.14, s * 0.14)
        elif kind == 'filter_off':
            p.drawLine(QPointF(s * 0.16, s * 0.86), QPointF(s * 0.86, s * 0.16))
    elif kind == 'nametag':
        # A luggage tag: the shape of "this thing gets a name" (0.18.19).
        tag = QPolygonF([QPointF(s * 0.10, s * 0.46),
                         QPointF(s * 0.44, s * 0.12),
                         QPointF(s * 0.88, s * 0.12),
                         QPointF(s * 0.88, s * 0.56),
                         QPointF(s * 0.54, s * 0.90),
                         QPointF(s * 0.10, s * 0.46)])
        p.drawPolygon(tag)
        p.setBrush(ink)
        p.drawEllipse(QPointF(s * 0.72, s * 0.28), s * 0.07, s * 0.07)
    else:                                    # pragma: no cover - guarded below
        p.end()
        raise ValueError(f'unknown pictogram: {kind}')

    p.end()
    pm.setDevicePixelRatio(float(scale))
    return QIcon(pm)


def icon_button(icon, tooltip, size=18, box=(32, 28)):
    """A compact icon button that keeps its label in the tooltip.

    The label is NOT dropped, it moves: every one of these buttons is also
    reachable from the menu, and the tooltip names the action in words.
    """
    btn = QToolButton()
    btn.setIcon(icon)
    btn.setIconSize(QSize(size, size))
    btn.setMinimumSize(*box)
    btn.setProperty('cammelloCompact', True)
    btn.setToolTip(tooltip)
    return btn


def toolbar_separator():
    """Thin vertical rule that sets a toolbar cluster apart from its
    neighbours (used around the culling filter block).

    Tagged by objectName rather than by type: QLabel inherits QFrame, so a
    type check would also catch every caption in the row."""
    line = QFrame()
    line.setObjectName(TOOLBAR_SEPARATOR_NAME)
    line.setFrameShape(QFrame.VLine)
    line.setFrameShadow(QFrame.Sunken)
    line.setFixedHeight(TOOLBAR_HEIGHT)
    return line


def slim_toolbar(layout, height=TOOLBAR_HEIGHT):
    """Make a toolbar row as short as it can be.

    setMaximumHeight alone does NOT work: a Qt widget never shrinks below its
    minimumSizeHint (29 px for a plain button, more with the native macOS
    bezel), so the cap was silently ignored and the row stayed tall. The
    controls are therefore tagged with the dynamic property `cammelloSlim`,
    which the application stylesheet answers with `min-height: 0` and tight
    padding - only then does a fixed height actually take effect, and the
    stylesheet box model also stops the native bezel from painting over the
    neighbouring control.

    Fixed-size widgets (the colour swatches) and separators are left alone.
    """
    layout.setContentsMargins(0, 0, 0, 2)
    layout.setSpacing(6)
    for i in range(layout.count()):
        w = layout.itemAt(i).widget()
        if w is None or w.objectName() == TOOLBAR_SEPARATOR_NAME:
            continue                      # already fixed to the row height
        if w.minimumWidth() == w.maximumWidth() and w.minimumWidth() > 0:
            continue                      # fixed-size swatch: leave as is
        w.setProperty('cammelloSlim', True)
        w.setFixedHeight(height)


class ModuleStrip(QWidget):
    """Lightroom-style module picker (0.12.6): a flat, right-aligned row of
    text buttons above the pages - Culling · MediaWiki · IPTC · FTP/Flickr.

    Deliberately NOT the Qt tab bar: that widget is visually heavy and cannot
    look like Lightroom's module strip on any platform. This is a plain row
    of flat checkable buttons, kept in sync with the (bar-hidden) QTabWidget
    in both directions. Only the pages IN the tab widget appear here - the
    dialog pages (Settings/Log/About) never show up.
    """

    def __init__(self, tabs, parent=None):
        super().__init__(parent)
        self._tabs = tabs
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(8, 4, 12, 2)
        self._lay.setSpacing(2)
        self._lay.addStretch(1)               # pushes the modules RIGHT
        self._buttons = []
        tabs.currentChanged.connect(self._sync)
        # The strip is created BEFORE the pages are added (it must sit above
        # the tab widget in the layout), so the buttons are built later via
        # rebuild(), once every addTab has run.

    def rebuild(self):
        """(Re)build the module buttons from the tab widget's CURRENT pages.
        Called once after the pages exist; safe to call again."""
        while self._lay.count() > 1:          # keep the leading stretch
            item = self._lay.takeAt(1)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._buttons = []
        tabs = self._tabs
        for i in range(tabs.count()):
            if i:
                sep = QLabel('·')
                sep.setStyleSheet('color: #888; padding: 0 4px;')
                self._lay.addWidget(sep)
            b = QPushButton(tabs.tabText(i))
            b.setFlat(True)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)      # keyboard stays with the page
            # 0.12.7: EVERY title is bold, permanently; active vs inactive is
            # a COLOUR difference only.
            #
            # 0.12.6 made only the active title bold and widened the button by
            # a measured bold text width - Harald still saw clipped titles.
            # Measuring is the wrong tool here: the drawn width depends on
            # padding, platform painter and font hinting, so any computed
            # margin is a guess that can be too small. With a constant weight
            # the width simply never changes when switching modules, and the
            # bug cannot come back.
            #
            # The colours come from the PALETTE, not from literals: hard-coded
            # white would be invisible in light mode. Active = the normal text
            # colour (white in dark mode, near-black in light mode), inactive =
            # the disabled text colour, which is exactly the platform's own
            # "muted" grey.
            bold = b.font()
            bold.setBold(True)
            b.setFont(bold)
            b.setProperty('cammelloModule', True)
            # palette(mid) is the platform's muted grey; palette(window-text)
            # the normal foreground. Both are real stylesheet colour roles -
            # the Disabled palette GROUP is not addressable from a style
            # sheet, so it must not be used here.
            b.setStyleSheet(
                'QPushButton { border: none; padding: 2px 10px;'
                ' background: transparent; min-width: 0;'
                ' color: palette(mid); }'
                'QPushButton:checked { color: palette(window-text);'
                ' background: transparent; border: none; }'
                'QPushButton:hover { color: palette(window-text);'
                ' background: transparent; border: none; }'
                'QPushButton:pressed { background: transparent;'
                ' border: none; }')
            b.clicked.connect(lambda _c, idx=i: tabs.setCurrentIndex(idx))
            self._lay.addWidget(b)
            self._buttons.append(b)
        self._sync(tabs.currentIndex())

    def _sync(self, index):
        for i, b in enumerate(self._buttons):
            b.setChecked(i == index)


class FilterBar(QWidget):
    """Stars, colour swatches and channel dots for the upload list (0.16.1).

    Harald: "im Kopf der Bilderspalte noch Filtermoeglichkeiten nach
    Sternen, Farben und Kanaelen ... Sterne als und, farben als oder, wie
    Lightroom."

    Deliberately built to LOOK AND FEEL like the culling toolbar's filter
    cluster, down to the ★/☆ toggle and the swatch styling: the same gesture
    should mean the same thing in both modules. What differs is the effect -
    the culling bar hides what does not match, this one drives the
    SELECTION and leaves everything visible but greyed (Harald: "Die Filter
    sollen die Auswahl steuern, nicht gewaehlte Bilder werden leicht
    gegraut").

    Emits `changed` with a filters.FileFilter whenever the user touches
    anything. The widget owns no file list - the module that embeds it
    decides what to do with the filter.
    """

    changed = pyqtSignal(object)

    def __init__(self, parent=None, with_channels=True):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self._min_rating = 0

        row.addWidget(QLabel(tr('Filter:')))

        # ── Stars: a threshold, exactly like the culling bar ─────────────
        self.star_btns = []
        for n in range(1, filters.MAX_STARS + 1):
            b = QToolButton()
            b.setText('☆')
            b.setCheckable(True)
            b.setAutoRaise(True)
            b.setFixedSize(22, 22)
            b.setProperty('cammelloCompact', True)
            b.setToolTip(tr('Select images with {n} stars or more '
                            '(click again to switch it off).').format(n=n))
            b.clicked.connect(lambda _c, n=n: self._on_star(n))
            self.star_btns.append(b)
            row.addWidget(b)

        # ── Colours: OR ──────────────────────────────────────────────────
        row.addSpacing(8)
        self.color_btns = []
        swatches = list(LABEL_COLORS_UI) + ['#888']       # last = no label
        for i, col in enumerate(swatches):
            b = QToolButton()
            b.setCheckable(True)
            b.setFixedSize(20, 20)
            b.setProperty('cammelloSwatch', True)
            b.setProperty('cammelloCompact', True)
            # Repeating the :checked variant is required - see the same
            # comment in mw_culling: the generic "checked = blue" rule would
            # otherwise paint the swatch blue.
            b.setStyleSheet(f'QToolButton, QToolButton:checked,'
                            f' QToolButton:hover, QToolButton:pressed'
                            f' {{background:{col};}}')
            b.setToolTip(tr('no label') if i == len(swatches) - 1
                         else tr('colour {n}').format(n=i + 1))
            b.clicked.connect(self._emit)
            self.color_btns.append(b)
            row.addWidget(b)

        # ── Channels: OR ─────────────────────────────────────────────────
        self.channel_btns = []
        if with_channels:
            row.addSpacing(8)
            for key, col, tip in (
                    (channels.MARK_COMMONS, channels.COLOR_COMMONS,
                     tr('Marked for Commons (CC)')),
                    (channels.MARK_COMMERCIAL, channels.COLOR_COMMERCIAL,
                     tr('Marked for commercial use')),
                    (filters.NO_CHANNEL, '#888', tr('No channel mark'))):
                b = QToolButton()
                b.setCheckable(True)
                b.setFixedSize(20, 20)
                b.setProperty('cammelloSwatch', True)
                b.setProperty('cammelloCompact', True)
                b.setStyleSheet(f'QToolButton, QToolButton:checked,'
                                f' QToolButton:hover, QToolButton:pressed'
                                f' {{background:{col};'
                                f' border-radius:10px;}}')
                b.setToolTip(tip)
                b.setProperty('cammelloChannelKey', key)
                b.clicked.connect(self._emit)
                self.channel_btns.append(b)
                row.addWidget(b)

        row.addSpacing(8)
        self.clear_btn = QToolButton()
        self.clear_btn.setText('\u2715')
        self.clear_btn.setAutoRaise(True)
        self.clear_btn.setFixedSize(22, 22)
        self.clear_btn.setProperty('cammelloCompact', True)
        self.clear_btn.setToolTip(tr('Switch the filter off'))
        self.clear_btn.clicked.connect(self.clear)
        row.addWidget(self.clear_btn)
        row.addStretch(1)

        self._update_stars()

    # ── Reading the state ────────────────────────────────────────────────
    def current_filter(self):
        """The FileFilter the buttons currently describe."""
        colors = set()
        for i, b in enumerate(self.color_btns):
            if not b.isChecked():
                continue
            colors.add(filters.NO_COLOR if i == len(self.color_btns) - 1
                       else i)
        chans = {b.property('cammelloChannelKey')
                 for b in self.channel_btns if b.isChecked()}
        return filters.FileFilter(self._min_rating, colors, chans)

    # ── Reacting ─────────────────────────────────────────────────────────
    def _on_star(self, stars):
        """Clicking the star that is already the threshold switches it off -
        the same gesture as the culling bar."""
        self._min_rating = 0 if stars == self._min_rating else stars
        self._update_stars()
        self._emit()

    def _update_stars(self):
        for i, b in enumerate(self.star_btns, start=1):
            active = i <= self._min_rating
            b.setChecked(active)
            b.setText('★' if active else '☆')

    def clear(self):
        self._min_rating = 0
        self._update_stars()
        for b in self.color_btns + self.channel_btns:
            b.setChecked(False)
        self._emit()

    def _emit(self):
        self.changed.emit(self.current_filter())
