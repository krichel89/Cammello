"""MainWindow mixin: the IPTC tab.

Strictly additive: nothing in here is called by the MediaWiki code paths. The
tab shares the file list with the Files tab (same underlying table); IPTC
values live in self._iptc_store, keyed by normalized file path, so removing or
re-sorting table rows cannot mix files up.

Provisional defaults (marked in the UI, easy to change):
  * "Write into the original files" is OFF - IPTC goes into copies inside an
    export folder, which is also what the FTP upload sends.
  * Credentials: password is asked per session; storing it in the settings is
    opt-in and stored in PLAIN TEXT (QSettings has no encryption).
"""
import os

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit,
    QPushButton, QListWidget, QListWidgetItem, QSplitter, QComboBox,
    QCheckBox, QGroupBox, QMessageBox, QFileDialog, QTextEdit, QScrollArea,
    QAbstractItemView, QDialog, QDialogButtonBox, QProgressDialog,
    QApplication)
from PyQt5.QtCore import (Qt, QSize, QItemSelection,
                          QItemSelectionModel)

from .constants import *
from . import iptc
from . import channels
from . import credentials
from .ftp_workers import (FtpUploadWorker, PROTOCOLS, DEFAULT_PORTS,
                          sftp_available, sftp_unavailable_reason)
from PyQt5.QtGui import QBrush, QColor, QPalette
from .widgets import (UploadProgressDialog, CollapsibleGroupBox, FlowLayout,
                      apply_form_ratio, NoWheelComboBox, FilterBar)
from . import culling
from . import filters
from .i18n import tr, current_language
from .wikidata import (WikidataSearchWorker, fetch_commons_categories,
                       fetch_in_background)


class _PersonResolveDialog(QDialog):
    """Resolve person names to Wikidata items. One row per name with a combo
    of matches (filled from a background wbsearchentities query). In 'category'
    mode each combo also offers "use the name as the category"; both modes
    offer "(skip)".

    result_choices() -> {name: value} where value is a QID string, the literal
    'literal' (category mode, use the name), or None (skip).
    """

    def __init__(self, names, mode='depicts', lang='en', parent=None):
        super().__init__(parent)
        self._mode = mode
        self._lang = lang or 'en'
        self.setWindowTitle(
            tr('Person shown -> depicts') if mode == 'depicts'
            else tr('Person shown -> categories'))
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            tr('Pick the matching Wikidata item for each person:')))
        form = QFormLayout()
        self._rows = []          # (name, combo)
        self._workers = []
        for name in names:
            combo = QComboBox()
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.addItem(tr('Searching…'), None)
            form.addRow(name + ':', combo)
            self._rows.append((name, combo))
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        # Kick off one search per name (sequence numbers ignored - each combo
        # has its own worker).
        for i, (name, combo) in enumerate(self._rows):
            w = WikidataSearchWorker(name, self._lang, i, parent=self,
                                     fuzzy=True)
            w.results.connect(
                lambda _seq, items, c=combo, n=name: self._fill(c, n, items))
            self._workers.append(w)
            w.start()

    def _fill(self, combo, name, items):
        combo.clear()
        if self._mode == 'category':
            combo.addItem(tr('Use the name as the category'), 'literal')
        for qid, label, desc in items:
            text = f'{label} — {desc} ({qid})' if desc else f'{label} ({qid})'
            combo.addItem(text, qid)
        combo.addItem(tr('(skip)'), None)
        if items:                      # default to the top match
            combo.setCurrentIndex(0 if self._mode == 'category' else 0)
            if self._mode == 'category' and len(items):
                combo.setCurrentIndex(1)    # first real match, not 'literal'

    def result_choices(self):
        return {name: combo.currentData() for name, combo in self._rows}


class MWIptcMixin:

    # ── Tab construction ──────────────────────────────────────────────────────

    def _build_iptc_tab(self):
        self._iptc_store = {}          # normpath -> {field_key: str}
        self._iptc_current = None      # normpath loaded in the editor
        self._iptc_loading = False

        w = QWidget()
        outer = QVBoxLayout(w)

        # 0.12.8 (Harald): the constant creator / rights / contact block used
        # to sit ABOVE the splitter, spanning the full width - a full-width
        # band of fields on top of a two-column page, and it pushed the file
        # list and the editor down. It now lives in the RIGHT column next to
        # the file list, above the per-file fields, where it reads as what it
        # is: settings that apply to every image, next to the images.
        split = QSplitter(Qt.Horizontal)
        outer.addWidget(split, 1)

        # Left: the same files as in the Files tab.
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(QLabel(tr('Files (shared with the MediaWiki tab):')))
        self.iptc_list = QListWidget()
        # Looks like the MediaWiki tab: thumbnail + name per row. The icons
        # are COPIED from the main table (zero decoding), which also removes
        # the delay when opening the tab.
        self.iptc_list.setIconSize(QSize(96, 64))
        self.iptc_list.setUniformItemSizes(True)
        # Long file names must not widen the list (which would push the field
        # editor off-screen): elide in the middle and never scroll sideways.
        self.iptc_list.setTextElideMode(Qt.ElideMiddle)
        self.iptc_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.iptc_list.setWordWrap(True)
        self.iptc_list.currentItemChanged.connect(self._iptc_on_select)
        lv.addWidget(self.iptc_list)
        self.iptc_count_lbl = QLabel('')
        lv.addWidget(self.iptc_count_lbl)
        refresh_btn = QPushButton(tr('Refresh list'))
        refresh_btn.clicked.connect(self._iptc_refresh_list)
        lv.addWidget(refresh_btn)
        split.addWidget(left)

        # Right: field editor + actions, inside a scroll area. Without it the
        # sections competed for height and squeezed the field rows into
        # unreadable slivers on smaller windows.
        right = QWidget()
        rv = QVBoxLayout(right)

        # Constant creator / rights / contact block (primary widgets;
        # mirrored in Settings). Same for every image, hence above the
        # per-file fields. Collapsed by default - see the group itself.
        rv.addWidget(self._build_iptc_constants_group())

        form_box = QGroupBox(tr('IPTC fields of the selected file'))
        form = QFormLayout(form_box)
        self._iptc_edits = {}
        for key, _exiv, label, multi in iptc.EDITOR_FIELDS:
            edit = QLineEdit()
            edit.setMinimumHeight(26)      # never squeezed below readability
            if multi:
                edit.setPlaceholderText(tr('separated by ;'))
            edit.textChanged.connect(self._iptc_commit_current)
            self._iptc_edits[key] = edit
            form.addRow(tr(label) + ':', edit)
        rv.addWidget(form_box)

        btn_row = FlowLayout(spacing=6)   # wraps instead of forcing width
        self.iptc_read_btn = QPushButton(tr('Read IPTC from file'))
        self.iptc_read_btn.clicked.connect(self._iptc_read_selected)
        btn_row.addWidget(self.iptc_read_btn)
        self.iptc_from_mw_btn = QPushButton(tr('Fill from MediaWiki data'))
        self.iptc_from_mw_btn.setToolTip(
            tr('caption -> Caption/Headline, categories -> Keywords, author -> '
            'Creator, date -> Date created, target filename -> Title. QIDs '
            'are not resolved to names (that would need a Wikidata lookup).'))
        self.iptc_from_mw_btn.clicked.connect(self._iptc_fill_from_mw)
        btn_row.addWidget(self.iptc_from_mw_btn)
        self.iptc_to_mw_btn = QPushButton(tr('Caption -> Wikitext as'))
        self.iptc_to_mw_btn.setToolTip(
            tr("Copies the IPTC caption into the file's description as "
            'caption_<language>.'))
        self.iptc_to_mw_btn.clicked.connect(self._iptc_caption_to_mw)
        btn_row.addWidget(self.iptc_to_mw_btn)
        self.iptc_persons_btn = QPushButton(tr('Person shown -> depicts + category'))
        self.iptc_persons_btn.setToolTip(
            tr('For each person shown: pick the Wikidata item, then add both a '
               'depicts (P180) statement and a category (Commons category '
               'P373, or the name).'))
        self.iptc_persons_btn.clicked.connect(self._iptc_persons_transfer)
        btn_row.addWidget(self.iptc_persons_btn)
        self.iptc_event_btn = QPushButton(tr('Event -> created during + category'))
        self.iptc_event_btn.setToolTip(
            tr('Pick the Wikidata item for the event, then set "created '
               'during" (P10408) and add a category (Commons category P373, '
               'or the name).'))
        self.iptc_event_btn.clicked.connect(self._iptc_event_transfer)
        btn_row.addWidget(self.iptc_event_btn)
        self.iptc_lang_combo = NoWheelComboBox()
        self.iptc_lang_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.iptc_lang_combo.addItems(['de', 'en', 'es', 'fr', 'it', 'pt'])
        # A fixed 60 px clipped the two letters behind the drop-down
        # indicator (the stylesheet reserves 24 px on the right and disables
        # the native width logic): minimum width instead of a fixed one.
        self.iptc_lang_combo.setMinimumWidth(78)
        self.iptc_lang_combo.setMaximumWidth(96)
        btn_row.addWidget(self.iptc_lang_combo)
        rv.addLayout(btn_row)

        write_box = QGroupBox(tr('IPTC writing'))
        wv = QVBoxLayout(write_box)
        self.iptc_inplace_cb = QCheckBox(
            tr('Write into the ORIGINAL files (default: copies in the export '
            'folder below)'))
        wv.addWidget(self.iptc_inplace_cb)
        dir_row = QHBoxLayout()
        self.iptc_export_dir_edit = QLineEdit()
        self.iptc_export_dir_edit.setPlaceholderText(tr('Export folder for copies'))
        dir_row.addWidget(self.iptc_export_dir_edit)
        browse = QPushButton('…')
        browse.setFixedWidth(30)
        browse.clicked.connect(self._iptc_pick_export_dir)
        dir_row.addWidget(browse)
        wv.addLayout(dir_row)
        self.iptc_write_btn = QPushButton(tr('Write IPTC (all files with data)'))
        self.iptc_write_btn.clicked.connect(self._iptc_write_all)
        wv.addWidget(self.iptc_write_btn)
        rv.addWidget(write_box)
        self._iptc_write_box = write_box

        self.iptc_status = QTextEdit()
        self.iptc_status.setReadOnly(True)
        self.iptc_status.setMaximumHeight(90)
        rv.addWidget(self.iptc_status)
        rv.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(right)
        split.addWidget(scroll)
        split.setSizes([340, 760])
        # The file list keeps its size; extra width goes to the field editor,
        # and the editor never shrinks below a usable width.
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        left.setMaximumWidth(460)
        scroll.setMinimumWidth(360)

        return w

    def _build_ftp_tab(self):
        """The Uploads module (0.16.1; merged FTP / Flickr tab since
        0.10.0, renamed and extended when Commons moved in). One shared
        file list on the left - with the filter bar at its head - and one
        status area at the bottom right serve every service; the Commons
        group appears when the mediawiki feature is on, the FTP
        server/upload groups when the ftp feature is on, the Flickr groups
        when flickr is. Upload buttons follow the SELECTION in the list:
        selected files, or all files when nothing is selected - unless a
        filter is active, in which case empty means empty."""
        w = QWidget()
        outer = QVBoxLayout(w)
        split = QSplitter(Qt.Horizontal)
        outer.addWidget(split, 1)

        # Left: the same files as in the MediaWiki tab (multi-select).
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(QLabel(tr('Files (shared with the MediaWiki tab):')))
        # 0.16.1: the filter bar sits at the HEAD of the image column and
        # drives the SELECTION - it does not hide anything. Everything stays
        # visible, what does not match is greyed lightly (Harald).
        self.ftp_filter_bar = FilterBar()
        self.ftp_filter_bar.changed.connect(self._ftp_apply_filter)
        lv.addWidget(self.ftp_filter_bar)
        self.ftp_list = QListWidget()
        self.ftp_list.setIconSize(QSize(96, 64))
        self.ftp_list.setUniformItemSizes(True)
        self.ftp_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.ftp_list.itemSelectionChanged.connect(self._ftp_update_count)
        # Right-click menu: channel marks (Commons/CC vs. commercial, 0.12.1).
        self.ftp_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.ftp_list.customContextMenuRequested.connect(self._ftp_context_menu)
        lv.addWidget(self.ftp_list)
        self.ftp_count_lbl = QLabel('')
        lv.addWidget(self.ftp_count_lbl)
        refresh_btn = QPushButton(tr('Refresh list'))
        refresh_btn.clicked.connect(self._ftp_refresh_list)
        lv.addWidget(refresh_btn)
        split.addWidget(left)

        # Right: FTP and/or Flickr groups + one shared status area.
        right = QWidget()
        rv = QVBoxLayout(right)
        # The shared status box is created FIRST (the Flickr groups alias
        # it), but added to the layout LAST so it sits at the bottom.
        self.ftp_status = QTextEdit()
        self.ftp_status.setReadOnly(True)
        self.ftp_status.setMaximumHeight(120)

        if getattr(self, '_feat_mediawiki', True):
            # 0.16.1 (Harald): "bau den Mediawiki-Upload da zusaetzlich
            # ein". Commons comes FIRST because it is the main target - the
            # module used to be named after the two lesser channels.
            # "Zusaetzlich": the Upload button in the MediaWiki module stays
            # where it is, this is a second way in, not a move.
            box = CollapsibleGroupBox(tr('Wikimedia Commons'))
            cv = QVBoxLayout(box.content)
            note = QLabel(tr('Uploads the files selected on the left (or '
                             'all, when nothing is selected) to Commons, '
                             'with the descriptions from the MediaWiki '
                             'module. Files marked for commercial use are '
                             'skipped.'))
            note.setWordWrap(True)
            cv.addWidget(note)
            self.commons_upload_btn = QPushButton(tr('Upload to Commons'))
            self.commons_upload_btn.setProperty('cammelloPrimary', True)
            self.commons_upload_btn.clicked.connect(
                self._uploads_start_commons)
            cv.addWidget(self.commons_upload_btn)
            self._commons_box = box
            rv.addWidget(box)

        if getattr(self, '_feat_ftp', True):
            # 0.12.8 (Harald): the FTP/Flickr sections match the rest of the
            # app now - the same heading with the same arrow, and they fold
            # away. Open on first use, and the state is not persisted: this
            # tab is entered rarely, so a section someone folded weeks ago
            # would just look like a missing feature.
            box = CollapsibleGroupBox(tr('FTP server'))
            fv = QFormLayout(box.content)
            self.ftp_protocol_combo = NoWheelComboBox()
            self.ftp_protocol_combo.setSizeAdjustPolicy(
                QComboBox.AdjustToContents)
            self.ftp_protocol_combo.addItems(PROTOCOLS)
            fv.addRow(tr('Protocol:'), self.ftp_protocol_combo)
            self.ftp_host_edit = QLineEdit()
            fv.addRow(tr('Host:'), self.ftp_host_edit)
            self.ftp_port_edit = QLineEdit()
            self.ftp_port_edit.setPlaceholderText(tr('empty = default port'))
            fv.addRow(tr('Port:'), self.ftp_port_edit)
            self.ftp_user_edit = QLineEdit()
            fv.addRow(tr('User:'), self.ftp_user_edit)
            self.ftp_password_edit = QLineEdit()
            self.ftp_password_edit.setEchoMode(QLineEdit.Password)
            fv.addRow(tr('Password:'), self.ftp_password_edit)
            # 0.16.1: neutral label - whether the keyring or plaintext
            # applies is only known by ASKING the keyring, and the window
            # build must never touch it (macOS prompts on every access;
            # test_keyring_01212 defends that). The tooltip tells the rule.
            self.ftp_store_pw_cb = QCheckBox(tr('Store password'))
            self.ftp_store_pw_cb.setToolTip(
                tr('Kept in the system keyring when one is available; '
                   'otherwise in the settings as plain text.'))
            fv.addRow('', self.ftp_store_pw_cb)
            self.ftp_dir_edit = QLineEdit()
            self.ftp_dir_edit.setPlaceholderText(tr('e.g.') + ' /upload')
            fv.addRow(tr('Remote directory:'), self.ftp_dir_edit)
            apply_form_ratio(fv)
            self._ftp_server_box = box
            rv.addWidget(box)

            if getattr(self, '_feat_iptc', True):
                note = QLabel(tr('Uploads the SELECTED files (or all, when '
                              'nothing is selected). IPTC data is written first; '
                              'files without IPTC data are skipped. Write '
                              'settings (export folder) are in the IPTC tab.'))
                note.setWordWrap(True)
                rv.addWidget(note)
                self.ftp_upload_btn = QPushButton(tr('Write IPTC + upload'))
                self.ftp_upload_btn.clicked.connect(self._iptc_start_ftp_upload)
                rv.addWidget(self.ftp_upload_btn)
            else:
                # IPTC hidden: no IPTC writing, the selection is uploaded
                # as it is.
                note = QLabel(tr('The IPTC tab is disabled: the selected files '
                              '(or all, when nothing is selected) are uploaded '
                              'AS THEY ARE, without IPTC writing.'))
                note.setWordWrap(True)
                rv.addWidget(note)
                self.ftp_upload_btn = QPushButton(tr('Upload'))
                self.ftp_upload_btn.clicked.connect(self._ftp_upload_asis)
                rv.addWidget(self.ftp_upload_btn)

        if getattr(self, '_feat_flickr', False):
            self._build_flickr_groups(rv)

        rv.addWidget(self.ftp_status)
        rv.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(right)
        split.addWidget(scroll)
        split.setSizes([340, 760])

        if getattr(self, '_feat_ftp', True) and not sftp_available():
            # ftp/ftps keep working; only sftp is unavailable.
            idx = self.ftp_protocol_combo.findText('sftp')
            if idx >= 0:
                self.ftp_protocol_combo.model().item(idx).setEnabled(False)
            self._ftp_log(f'SFTP disabled: {sftp_unavailable_reason()}')
        return w

    def _ftp_refresh_list(self):
        self._populate_shared_list(self.ftp_list)
        # The list was rebuilt from scratch, so the greying and the
        # selection have to be re-applied - otherwise a filter that is
        # switched on would silently stop meaning anything after a refresh.
        self._ftp_apply_filter()

    def _ftp_current_filter(self):
        bar = getattr(self, 'ftp_filter_bar', None)
        return bar.current_filter() if bar is not None else filters.FileFilter()

    def _ftp_file_traits(self, path):
        """(rating, colour index, channel mark) for one path.

        Ratings and labels live on disk in XMP, so they are read once per
        path and cached: the filter runs over the whole list on every click,
        and re-reading a few hundred sidecars each time would make the bar
        feel broken. The cache is dropped whenever the list is rebuilt,
        which is also when a rating could have changed.
        """
        cache = getattr(self, '_ftp_trait_cache', None)
        if cache is None:
            cache = self._ftp_trait_cache = {}
        hit = cache.get(path)
        if hit is None:
            rating, label = culling.rating_label_for_path(path)
            hit = (rating, culling.label_index(label))
            cache[path] = hit
        mark = self._channel_mark(path) if hasattr(self, '_channel_mark') \
            else None
        return hit[0], hit[1], mark

    def _ftp_apply_filter(self, file_filter=None):
        """Grey what does not match and select what does.

        The filter STEERS THE SELECTION rather than the visibility, because
        the upload buttons already follow the selection - so filtering and
        uploading need no new concept between them. Files the channel rules
        disable (commons-marked files in the commercial list) are never
        selected, filter or not.
        """
        lst = getattr(self, 'ftp_list', None)
        if lst is None:
            return
        if file_filter is None:
            file_filter = self._ftp_current_filter()
        active = file_filter.active
        base = lst.palette().color(QPalette.Text)
        # "Leicht gegraut": halfway to the background, not the hard grey the
        # disabled channel items use - the two states must stay tellable
        # apart at a glance.
        dimmed = QColor(base)
        dimmed.setAlpha(90)
        blocked = lst.palette().color(QPalette.Disabled, QPalette.Text)

        matched = 0
        hit_rows = []
        lst.blockSignals(True)
        for i in range(lst.count()):
            it = lst.item(i)
            path = it.data(Qt.UserRole)
            enabled = bool(it.flags() & Qt.ItemIsEnabled)
            hit = False
            if enabled and path:
                rating, color_index, mark = self._ftp_file_traits(path)
                hit = file_filter.matches(rating, color_index, mark)
            if not enabled:
                it.setForeground(QBrush(blocked))
            elif not active:
                # Filter off: restore the channel colouring, which is the
                # only thing that may colour an item otherwise.
                it.setForeground(QBrush(base))
                self._style_shared_list_item(it, path)
            elif hit:
                it.setForeground(QBrush(base))
                self._style_shared_list_item(it, path)
                hit_rows.append(i)
            else:
                it.setForeground(QBrush(dimmed))
            matched += 1 if hit else 0
        # The selection is applied in ONE call. item.setSelected() walks
        # the selection model once PER ITEM - measured at 92 ms for 1000
        # files, and it dwarfed everything else in this loop (styling and
        # the trait cache together: 7 ms). Contiguous rows are folded into
        # ranges first, so a filter that matches a block costs one span.
        selection = QItemSelection()
        model = lst.model()
        start = prev = None
        for r in hit_rows + [None]:
            if start is None:
                start = prev = r
            elif r is not None and r == prev + 1:
                prev = r
            else:
                selection.select(model.index(start, 0), model.index(prev, 0))
                start = prev = r
        lst.selectionModel().select(selection,
                                    QItemSelectionModel.ClearAndSelect)
        lst.blockSignals(False)
        if active:
            self.logger.info('[Uploads] Filter %s: %d of %d file(s).',
                             file_filter.describe(), matched, lst.count())
        self._ftp_update_count()

    def _ftp_update_count(self):
        self.ftp_count_lbl.setText(self._selection_count_text(
            len(self.ftp_list.selectedItems()), self.ftp_list.count()))

    def _uploads_start_commons(self):
        """Commons upload driven by the list in the Uploads module.

        The list selection is carried over to the MediaWiki table and then
        the ORDINARY start_upload() runs. Deliberately not a second upload
        path: everything that button does - the login prompt, the QID
        check, the mandatory depicts, the commercial-channel exclusion, the
        progress dialog - has to apply here too, and the only way to
        guarantee that is to use it rather than to copy it.
        """
        paths = self._ftp_selected_paths()
        table_sel = self.table.selectionModel()
        if paths is None:
            # Nothing selected and no filter: the app-wide "all files".
            self.table.clearSelection()
        else:
            if not paths:
                QMessageBox.information(
                    self, tr('Uploads'),
                    tr('The filter matches no files, so there is nothing to '
                       'upload.'))
                return
            wanted = {os.path.normpath(p) for p in paths}
            self.table.clearSelection()
            mode = (QItemSelectionModel.Select | QItemSelectionModel.Rows)
            for path, _name, _target, row in self._iptc_paths():
                if os.path.normpath(path) in wanted:
                    table_sel.select(self.table.model().index(row, 0), mode)
        # Switch to the MediaWiki module: the upload reports its progress
        # and any per-file problem there, and a dialog appearing over a
        # module that shows none of it would be baffling.
        widget = getattr(self, '_mw_tab_widget', None)
        if widget is not None:
            index = self.tabs.indexOf(widget)
            if index >= 0:
                self.tabs.setCurrentIndex(index)
        self.logger.info('[Uploads] Commons upload started from the uploads '
                         'module (%s).',
                         'all files' if paths is None
                         else f'{len(paths)} selected')
        self.start_upload()

    def _ftp_selected_paths(self):
        """Paths of the selection in the list, or None for 'all files'.

        Nothing selected = everything is the app-wide convention, but it
        must NOT apply while a filter is on (0.16.1): a filter that matches
        nothing would otherwise clear the selection and thereby hand the
        WHOLE list to the upload - the exact opposite of what the user
        asked for. With a filter active, an empty selection means empty.
        """
        items = self.ftp_list.selectedItems()
        if not items:
            return set() if self._ftp_current_filter().active else None
        return {it.data(Qt.UserRole) for it in items}

    def _commercial_allowed_paths(self):
        """The FTP/Flickr channel's effective file set: the selection (or all
        files) MINUS commons-marked files (0.12.1). Commons-marked items are
        disabled in the list so a selection cannot contain them, but the
        all-files fallback is filtered here. Logs the exclusion count."""
        selected = self._ftp_selected_paths()
        if selected is None:
            selected = {p for p, _n, _t, _r in self._iptc_paths()}
        allowed = {p for p in selected
                   if self._channel_mark(p) != channels.MARK_COMMONS}
        excluded = len(selected) - len(allowed)
        if excluded:
            self._ftp_log(tr('{n} file(s) excluded (marked for Commons).')
                          .format(n=excluded))
        return allowed

    def _ftp_upload_asis(self):
        """Upload without IPTC writing (used when the IPTC tab is off)."""
        allowed = self._commercial_allowed_paths()
        files = []
        for path, _name, target, _r in self._iptc_paths():
            if path not in allowed:
                continue
            remote = target if os.path.splitext(target)[1] else (
                target + os.path.splitext(path)[1])
            files.append((path, remote))
        if not files:
            QMessageBox.information(self, 'FTP', tr('No files'))
            return
        self._ftp_start_upload(files)

    def _ftp_log(self, msg):
        self.logger.info('[FTP] %s', msg)
        self.ftp_status.append(msg)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _iptc_log(self, msg):
        self.logger.info('[IPTC] %s', msg)
        self.iptc_status.append(msg)

    def _iptc_paths(self):
        """(normpath, source_name, target_name, row) for every table row."""
        # (row index is carried along so the list can copy the row's icon)
        out = []
        for r in range(self.table.rowCount()):
            item = self.table.item(r, self.COL_FILENAME)
            if not item:
                continue
            path = item.data(Qt.UserRole)
            if not path:
                continue
            target_item = self.table.item(r, self.COL_TITLE)
            target = target_item.text() if target_item else os.path.basename(path)
            out.append((os.path.normpath(path), item.text(), target, r))
        return out

    def _iptc_refresh_list(self):
        self._iptc_commit_current()
        restored = self._populate_shared_list(self.iptc_list,
                                              keep_path=self._iptc_current)
        if restored is not None:
            self.iptc_list.setCurrentItem(restored)
        elif self.iptc_list.count():
            self.iptc_list.setCurrentRow(0)
        self.iptc_count_lbl.setText(self._selection_count_text(
            0, self.iptc_list.count()))

    def _iptc_on_select(self, current, _previous):
        self._iptc_commit_current()
        if current is None:
            self._iptc_current = None
            return
        path = current.data(Qt.UserRole)
        self._iptc_current = path
        data = self._iptc_store.get(path)
        if data is None:
            # First selection: read what is in the file, once.
            try:
                data = iptc.read_iptc(path)
                self._iptc_log(f'Read IPTC from "{os.path.basename(path)}" '
                               f'({len(data)} field(s)).')
            except Exception as e:
                data = {}
                self._iptc_log(f'Could not read IPTC from '
                               f'"{os.path.basename(path)}": {e}')
            self._iptc_store[path] = data
        self._iptc_loading = True
        try:
            for key, edit in self._iptc_edits.items():
                edit.setText(data.get(key, ''))
        finally:
            self._iptc_loading = False

    def _iptc_commit_current(self):
        if self._iptc_loading or not self._iptc_current:
            return
        data = self._iptc_store.setdefault(self._iptc_current, {})
        for key, edit in self._iptc_edits.items():
            data[key] = edit.text()

    def _iptc_read_selected(self):
        if not self._iptc_current:
            return
        try:
            data = iptc.read_iptc(self._iptc_current)
        except Exception as e:
            QMessageBox.warning(self, 'IPTC', f'Could not read IPTC: {e}')
            return
        self._iptc_store[self._iptc_current] = data
        self._iptc_loading = True
        try:
            for key, edit in self._iptc_edits.items():
                edit.setText(data.get(key, ''))
        finally:
            self._iptc_loading = False
        self._iptc_log(f'Re-read IPTC from '
                       f'"{os.path.basename(self._iptc_current)}".')

    def _iptc_fill_from_mw(self):
        """Derive IPTC fields from the MediaWiki data of the selected file.
        Only fills fields the mapping produced; hand-edited others survive."""
        if not self._iptc_current:
            return
        for path, _name, target, r in self._iptc_paths():
            if path != self._iptc_current:
                continue
            desc_item = self.table.item(r, self.COL_DESC)
            per_file = desc_item.text() if desc_item else ''
            merged = self._effective_text(per_file)
            date_item = self.table.item(r, self.COL_DATE)
            mapped = iptc.mw_to_iptc(
                merged,
                date=date_item.text() if date_item else '',
                target_filename=target)
            data = self._iptc_store.setdefault(path, {})
            data.update(mapped)
            self._iptc_loading = True
            try:
                for key, edit in self._iptc_edits.items():
                    edit.setText(data.get(key, ''))
            finally:
                self._iptc_loading = False
            self._iptc_log(tr('Filled {n} field(s) from MediaWiki data '
                              'for "{name}".').format(
                n=len(mapped), name=os.path.basename(path)))
            return

    def _iptc_caption_to_mw(self):
        """IPTC caption -> caption_XX line in the file's description."""
        if not self._iptc_current:
            return
        self._iptc_commit_current()
        lang = self.iptc_lang_combo.currentText()
        line = iptc.iptc_to_caption_line(
            self._iptc_store.get(self._iptc_current, {}), lang)
        if not line:
            QMessageBox.information(self, 'IPTC', tr('The caption field is empty.'))
            return
        for path, _name, _target, r in self._iptc_paths():
            if path != self._iptc_current:
                continue
            item = self.table.item(r, self.COL_DESC)
            if item is None:
                return
            text = item.text()
            # Idempotent: replace an existing caption line for that language.
            lines = [l for l in text.split('\n')
                     if not l.strip().startswith(f'caption_{lang}=')]
            lines.insert(0, line)
            item.setText('\n'.join(l for l in lines if l.strip()))
            self._refresh_effective(r)
            self._iptc_log(tr('Caption copied to caption_{lang} for '
                              '"{name}".').format(
                lang=lang, name=os.path.basename(path)))
            return

    # ── Person shown -> categories / depicts ─────────────────────────────────

    def _iptc_current_persons(self):
        """List of person names in the Person-shown field of the loaded file."""
        self._iptc_commit_current()
        if not self._iptc_current:
            return []
        raw = self._iptc_store.get(self._iptc_current, {}).get(
            iptc.PERSON_KEY, '')
        return iptc.split_multi(raw)

    def _iptc_apply_to_desc(self, transform):
        """Apply `transform(text) -> text` to the description (COL_DESC) of the
        currently loaded IPTC file, then refresh. Returns True on success."""
        for path, _name, _target, r in self._iptc_paths():
            if path != self._iptc_current:
                continue
            item = self.table.item(r, self.COL_DESC)
            if item is None:
                return False
            item.setText(transform(item.text()))
            self._refresh_effective(r)
            return True
        return False

    def _iptc_persons_transfer(self):
        """Combined: resolve each person shown once, then add BOTH a depicts
        (P180) statement (for picked QIDs) and a category (Commons category
        P373, the label, or the literal name)."""
        persons = self._iptc_current_persons()
        if not persons:
            QMessageBox.information(self, 'IPTC',
                                    tr('No person shown in this file.'))
            return
        qids, cats = self._iptc_resolve(persons)
        if qids is None:                   # cancelled
            return
        did = []
        if qids and self._iptc_apply_to_desc(
                lambda t: iptc.merge_depicts(t, qids)):
            did.append(tr('{n} depicts').format(n=len(qids)))
        if cats and self._iptc_apply_to_desc(
                lambda t: iptc.add_category_lines(t, cats)):
            did.append(tr('{n} categories').format(n=len(cats)))
        if did:
            self._iptc_log(tr('Person shown: added {what}.').format(
                what=', '.join(did)))

    def _iptc_resolve(self, names):
        """Resolve `names` via Wikidata (category mode: 'literal' allowed).
        Returns (qids, category_names) or (None, None) if cancelled.
        qids: the picked QIDs (for depicts / created during).
        category_names: Commons category (P373), label, or the literal name."""
        dlg = _PersonResolveDialog(names, mode='category',
                                   lang=current_language(), parent=self)
        if dlg.exec() != QDialog.Accepted:
            return None, None
        picks = dlg.result_choices()          # {name: 'literal' | qid | None}
        qids = [v for v in picks.values()
                if v and v != 'literal' and v.upper().startswith('Q')]
        cat_of_qid = {}
        if qids:
            # Off the GUI thread since 0.15.0 (security review): the
            # synchronous call froze the window for up to the timeout.
            # Errors keep their old meaning - an empty fetch, names fall
            # back to the label.
            fetched, _exc, _cancelled = fetch_in_background(
                self, tr('Asking Wikidata…'),
                fetch_commons_categories, qids)
            fetched = fetched or {}
            for q in qids:
                cat, label = fetched.get(q, (None, ''))
                cat_of_qid[q] = cat or label or ''
        cats = []
        for name, choice in picks.items():
            if not choice:
                continue
            cats.append(name if choice == 'literal'
                        else (cat_of_qid.get(choice) or name))
        return qids, [c for c in cats if c]

    # ── Constant creator / rights / contact block ────────────────────────────

    # (widget attr, storage key, label, is_contact) - primary widgets; the
    # storage key matches iptc.CONSTANT_FIELDS so _iptc_constants() maps 1:1.
    _CONSTANT_UI = [
        ('ci_byline_edit',    'byline',    'Creator (by-line)', False),
        ('ci_copyright_edit', 'copyright', 'Copyright notice',  False),
        ('ci_credit_edit',    'credit',    'Credit',            False),
        ('ci_email_edit',     'ci_email',  'E-mail',            True),
        ('ci_tel_edit',       'ci_tel',    'Phone',             True),
        ('ci_url_edit',       'ci_url',    'Website',           True),
        ('ci_street_edit',    'ci_street', 'Street',            True),
        ('ci_city_edit',      'ci_city',   'City',              True),
        ('ci_pcode_edit',     'ci_pcode',  'Postal code',       True),
        ('ci_ctry_edit',      'ci_ctry',   'Country',           True),
    ]

    def _build_iptc_constants_group(self):
        """Collapsible group with the creator / rights / contact fields that
        are written to EVERY processed image (persisted, not from MediaWiki)."""
        box = CollapsibleGroupBox(
            tr('Creator / rights / contact (same for all images)'))
        form = QFormLayout(box.content)
        for attr, _key, label, _contact in self._CONSTANT_UI:
            edit = QLineEdit()
            setattr(self, attr, edit)
            form.addRow(tr(label) + ':', edit)
        box.setChecked(False)          # collapsed by default
        return box

    def _iptc_constants(self):
        """The constant block as {storage_key: text} for iptc.write_iptc."""
        return {key: getattr(self, attr).text().strip()
                for attr, key, _l, _c in self._CONSTANT_UI}

    def _iptc_has_constants(self):
        return any(v for v in self._iptc_constants().values())

    # ── Event -> created during (P10408) / categories ────────────────────────

    def _iptc_current_event(self):
        self._iptc_commit_current()
        if not self._iptc_current:
            return ''
        return (self._iptc_store.get(self._iptc_current, {})
                .get(iptc.EVENT_KEY, '') or '').strip()

    def _iptc_event_transfer(self):
        """Combined: resolve the event once, then set "created during"
        (P10408) and add a category (Commons category P373, or the name)."""
        event = self._iptc_current_event()
        if not event:
            QMessageBox.information(self, 'IPTC',
                                    tr('No event in this file.'))
            return
        qids, cats = self._iptc_resolve([event])
        if qids is None:                   # cancelled
            return
        did = []
        if qids and self._iptc_apply_to_desc(
                lambda t: iptc.set_created_during(t, qids[0])):
            did.append(tr('created during {qid}').format(qid=qids[0]))
        if cats and self._iptc_apply_to_desc(
                lambda t: iptc.add_category_lines(t, cats)):
            did.append(tr('{n} categories').format(n=len(cats)))
        if did:
            self._iptc_log(tr('Event: added {what}.').format(
                what=', '.join(did)))

    # ── Writing and uploading ─────────────────────────────────────────────────


    def _iptc_pick_export_dir(self):
        d = QFileDialog.getExistingDirectory(self, tr('Export folder'))
        if d:
            self.iptc_export_dir_edit.setText(d)

    def _iptc_write_targets(self, only_paths=None):
        """[(source_path, write_path, remote_name)] for all files with data,
        optionally restricted to `only_paths` (the FTP tab's selection).
        Returns None on a configuration error (already reported)."""
        self._iptc_commit_current()
        inplace = self.iptc_inplace_cb.isChecked()
        export_dir = self.iptc_export_dir_edit.text().strip()
        if not inplace and not export_dir:
            QMessageBox.warning(
                self, 'IPTC', tr('Choose an export folder, or enable writing '
                'into the original files.'))
            return None
        out = []
        has_const = self._iptc_has_constants()
        for path, _name, target, _r in self._iptc_paths():
            if only_paths is not None and path not in only_paths:
                continue
            data = self._iptc_store.get(path)
            has_data = bool(data and any(v.strip() for v in data.values()))
            # Write a file if it has its own IPTC data OR the constant block is
            # filled (the creator/rights block goes onto every processed image).
            if not has_data and not has_const:
                continue
            remote = target if os.path.splitext(target)[1] else (
                target + os.path.splitext(path)[1])
            # 0.18.34: the Commons title as a file name - ':' or '?' are
            # fine on Commons but not on Windows, '/' made sub-folders.
            remote = iptc.safe_export_name(remote)
            write_path = path if inplace else os.path.join(export_dir, remote)
            out.append((path, write_path, remote))
        if not out:
            QMessageBox.information(
                self, 'IPTC', tr('No file has any IPTC data yet.'))
            return None
        return out

    def _iptc_write_batch(self, targets, on_error):
        """Write IPTC for every (path, write_path, remote) with a progress
        dialog (0.18.34: the loop used to run with the window frozen - some
        30 ms a file, so half a minute and more for a large batch).

        -> [(path, write_path, remote, actual)] for the files written.
        on_error(path, exception) is called for each failure.
        """
        done = []
        progress = QProgressDialog(tr('Writing IPTC…'), tr('Cancel'), 0,
                                   len(targets), self)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(400)
        constants = self._iptc_constants()
        try:
            for i, (path, write_path, remote) in enumerate(targets):
                progress.setValue(i)
                QApplication.processEvents()
                if progress.wasCanceled():
                    break
                try:
                    actual = iptc.write_iptc(
                        path, self._iptc_store.get(path, {}),
                        constants=constants, target_path=write_path)
                except Exception as e:
                    on_error(path, e)
                    continue
                done.append((path, write_path, remote, actual))
        finally:
            progress.setValue(len(targets))
            progress.close()
        return done

    def _iptc_write_all(self):
        targets = self._iptc_write_targets()
        if not targets:
            return
        failed = []

        def _err(path, e):
            failed.append(path)
            self._iptc_log(f'✗ "{os.path.basename(path)}": {e}')

        written = len(self._iptc_write_batch(targets, _err))
        failed = len(failed)
        _msg = tr('IPTC written: {written} file(s), {failed} failed.').format(
            written=written, failed=failed)
        self._iptc_log(_msg)
        QMessageBox.information(self, 'IPTC', _msg)

    def _ftp_credentials_ok(self):
        if not self.ftp_host_edit.text().strip():
            QMessageBox.warning(self, 'FTP', tr('Host is missing.'))
            return False
        if not self._ftp_effective_password():
            QMessageBox.warning(self, 'FTP', tr('Password is missing (it is asked '
                                'per session unless you chose to store it).'))
            return False
        return True

    def _iptc_start_ftp_upload(self):
        """FTP tab button with IPTC enabled: selection (or all) -> write
        IPTC -> upload the written files. Commons-marked files are excluded
        (channel marks, 0.12.1)."""
        if not self._ftp_credentials_ok():
            return
        targets = self._iptc_write_targets(
            only_paths=self._commercial_allowed_paths())
        if not targets:
            return

        # Write IPTC first; only successfully written files are uploaded.
        def _err(path, e):
            self._ftp_log('✗ ' + tr('IPTC write failed, file skipped: '
                          '"{name}": {e}').format(
                name=os.path.basename(path), e=e))

        files = []
        for path, write_path, remote, actual in self._iptc_write_batch(
                targets, _err):
            if os.path.splitext(path)[1].lower() in iptc.RAW_EXTS:
                # 0.18.34: for a RAW, write_iptc returns the SIDECAR (that is
                # where the metadata went) - and that sidecar used to be sent
                # under the RAW's name. The RAW goes, and its .xmp with it.
                files.append((write_path, remote))
                files.append((actual, os.path.splitext(remote)[0] + '.xmp'))
            else:
                files.append((actual, remote))
        if not files:
            QMessageBox.warning(self, 'FTP', tr('No file could be prepared.'))
            return
        self._ftp_start_upload(files)

    def _ftp_start_upload(self, files):
        """Shared FTP worker start for both button variants."""
        if not self._ftp_credentials_ok():
            return
        # Sending a file to an agency IS the channel decision (0.12.4): mark
        # these as commercial so they are greyed out and skipped on the
        # Commons side from now on. This is the choke point for both FTP
        # buttons, so one call covers them.
        self._mark_uploaded_channel([p for p, _remote in files],
                                    channels.MARK_COMMERCIAL)
        protocol = self.ftp_protocol_combo.currentText()
        self.ftp_upload_btn.setEnabled(False)
        self._ftp_dlg = UploadProgressDialog(len(files), self)
        self.ftp_worker = FtpUploadWorker(
            protocol, self.ftp_host_edit.text().strip(),
            self.ftp_port_edit.text().strip(),
            self.ftp_user_edit.text().strip(),
            self._ftp_effective_password(),
            self.ftp_dir_edit.text().strip(), files, self.logger)
        self.ftp_worker.file_started.connect(self._ftp_dlg.set_current)
        self.ftp_worker.progress.connect(self._iptc_on_ftp_progress)
        self.ftp_worker.error.connect(
            lambda i, m: self._ftp_log(f'✗ {m}'))
        self.ftp_worker.finished.connect(self._iptc_on_ftp_finished)
        self._ftp_dlg.cancel_requested.connect(self.ftp_worker.cancel)
        self._ftp_dlg.show()
        self._ftp_done = 0
        self.ftp_worker.start()

    def _iptc_on_ftp_progress(self, _index, status):
        if status.startswith(('✓', '✗')):
            self._ftp_done += 1
            self._ftp_dlg.set_done(self._ftp_done)

    def _iptc_on_ftp_finished(self, summary):
        self.ftp_upload_btn.setEnabled(True)
        self._ftp_dlg.force_close()
        self._ftp_log(summary)
        QMessageBox.information(self, tr('FTP upload'), summary)

    # ── Settings ──────────────────────────────────────────────────────────────
    # Split into an IPTC part and an FTP part (0.10.0): the two tabs can now
    # be switched off individually, so each part must only touch widgets that
    # exist when ITS tab was built.

    def _iptc_save_settings(self):
        s = self.settings
        s.setValue('iptc_export_dir', self.iptc_export_dir_edit.text())
        s.setValue('iptc_inplace', self.iptc_inplace_cb.isChecked())
        for attr, key, _l, _c in self._CONSTANT_UI:
            s.setValue('iptc_const_' + key, getattr(self, attr).text())

    def _ftp_effective_password(self):
        """The FTP password, loading it from the keyring on first use.

        The edit is authoritative while it holds text. Empty edit + the
        store checkbox on = the password may live in the keyring (or still
        as plaintext from an older version): migrate_qsettings_value
        fetches it, moves plaintext over, and the edit is filled so the
        user sees what will be sent. This is the ONLY place the keyring is
        read for FTP - never during the window build.
        """
        text = self.ftp_password_edit.text()
        if text or not self.ftp_store_pw_cb.isChecked():
            return text
        slot = credentials.ftp_slot(self.ftp_user_edit.text().strip(),
                                    self.ftp_host_edit.text().strip())
        stored = credentials.migrate_qsettings_value(
            self.settings, 'ftp_password', slot)
        if stored:
            self.ftp_password_edit.setText(stored)
        return stored

    def _ftp_save_settings(self):
        s = self.settings
        s.setValue('ftp_protocol', self.ftp_protocol_combo.currentText())
        s.setValue('ftp_host', self.ftp_host_edit.text())
        s.setValue('ftp_port', self.ftp_port_edit.text())
        s.setValue('ftp_user', self.ftp_user_edit.text())
        s.setValue('ftp_dir', self.ftp_dir_edit.text())
        s.setValue('ftp_store_pw', self.ftp_store_pw_cb.isChecked())
        # 0.16.1: the password goes into the OS keyring when one is there -
        # the same store the MediaWiki login has used since 0.11. QSettings
        # plaintext remains the fallback so a machine without a keyring
        # backend keeps working exactly as before.
        slot = credentials.ftp_slot(self.ftp_user_edit.text().strip(),
                                    self.ftp_host_edit.text().strip())
        if self.ftp_store_pw_cb.isChecked():
            # An EMPTY edit with the box on means "keep what is stored" -
            # the field starts empty on purpose (lazy load), so writing the
            # empty string would wipe the stored password on every quit.
            if self.ftp_password_edit.text():
                if credentials.store(slot, self.ftp_password_edit.text()):
                    s.remove('ftp_password')
                else:
                    s.setValue('ftp_password', self.ftp_password_edit.text())
        else:
            credentials.delete(slot)
            s.remove('ftp_password')

    def _iptc_load_settings(self):
        s = self.settings
        self.iptc_export_dir_edit.setText(s.value('iptc_export_dir', ''))
        self.iptc_inplace_cb.setChecked(s.value('iptc_inplace', False, type=bool))
        for attr, key, _l, _c in self._CONSTANT_UI:
            getattr(self, attr).setText(s.value('iptc_const_' + key, ''))

    def _ftp_load_settings(self):
        s = self.settings
        # 0.14.1: encrypted transport as the default for FRESH setups (a
        # stored choice always wins). Plain FTP sends the password and the
        # images in cleartext and stays available for servers that need it.
        proto = s.value('ftp_protocol', 'ftps')
        idx = self.ftp_protocol_combo.findText(proto)
        if idx >= 0:
            self.ftp_protocol_combo.setCurrentIndex(idx)
        self.ftp_host_edit.setText(s.value('ftp_host', ''))
        self.ftp_port_edit.setText(s.value('ftp_port', ''))
        self.ftp_user_edit.setText(s.value('ftp_user', ''))
        self.ftp_dir_edit.setText(s.value('ftp_dir', ''))
        self.ftp_store_pw_cb.setChecked(s.value('ftp_store_pw', False, type=bool))
        if self.ftp_store_pw_cb.isChecked():
            # 0.16.1: at build time only the plaintext value is read - the
            # keyring is deliberately not touched here (macOS prompts on
            # every access). _ftp_effective_password() migrates and loads
            # lazily the moment the password is actually needed.
            self.ftp_password_edit.setText(s.value('ftp_password', ''))
