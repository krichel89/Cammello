"""Dialog "Campaigns from Commons" (0.19.3): tick the campaigns that should
appear in the workflow dropdown. The network work is in campaign_sync (no Qt
there); this only shows it and runs it off the GUI thread."""
from PyQt5.QtCore import QThread, pyqtSignal
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QLabel, QCheckBox,
                             QDialogButtonBox, QScrollArea, QWidget,
                             QMessageBox)

from . import campaign_sync
from .i18n import tr


class _Job(QThread):
    """Run one function off the GUI thread; hand back its result or error."""
    done = pyqtSignal(object, str)

    def __init__(self, func, parent=None):
        super().__init__(parent)
        self._func = func

    def run(self):
        try:
            self.done.emit(self._func(), '')
        except campaign_sync.SyncError as e:
            self.done.emit(None, str(e))
        except Exception as e:      # never let a thread die silently
            self.done.emit(None, f'{type(e).__name__}: {e}')


class CampaignDialog(QDialog):
    def __init__(self, parent=None, logger=None):
        super().__init__(parent)
        self.logger = logger
        self.changed = False
        self._job = None
        self._boxes = {}
        self._installed = {}
        self.setWindowTitle(tr('Campaigns from Commons'))
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        self.info = QLabel(tr('Loading the campaign list from Commons…'))
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        self.inner = QWidget()
        self.inner_lay = QVBoxLayout(self.inner)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.inner)
        self.scroll.setMinimumHeight(180)
        lay.addWidget(self.scroll)
        self.refresh = QCheckBox(
            tr('Also replace the ticked campaigns I already have with the '
               'current version from Commons'))
        self.refresh.setToolTip(tr(
            'Only files Cammello wrote itself are replaced - a file you '
            'made or renamed stays as it is.'))
        lay.addWidget(self.refresh)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self._apply)
        self.buttons.rejected.connect(self.reject)
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(False)
        lay.addWidget(self.buttons)
        self._start(campaign_sync.fetch_list, self._listed)

    def _log(self, level, msg, *args):
        if self.logger:
            getattr(self.logger, level)(msg, *args)

    def _start(self, func, slot):
        self._job = _Job(func, self)
        self._job.done.connect(slot)
        self._job.start()

    def reject(self):
        # Do not close under a running thread.
        if self._job is not None and self._job.isRunning():
            self._job.wait(30000)
        super().reject()

    def _listed(self, names, error):
        if error:
            self._log('warning', 'Campaign list: %s', error)
            self.info.setText(error)
            return
        self._installed = campaign_sync.installed()
        self.info.setText(tr(
            'Tick the campaigns that should appear in the workflow list. '
            'Unticking one removes it again.'))
        # What is already installed but no longer on the list stays
        # listed, so it can be unticked.
        for name in list(names) + [n for n in self._installed
                                   if n not in names]:
            box = QCheckBox(name)
            box.setChecked(name in self._installed)
            self._boxes[name] = box
            self.inner_lay.addWidget(box)
        self.inner_lay.addStretch(1)
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(True)

    def _apply(self):
        ticked = [n for n, b in self._boxes.items() if b.isChecked()]
        refresh = self.refresh.isChecked()
        todo = [n for n in ticked if n not in self._installed or refresh]
        drop = [n for n in self._installed if n not in ticked]
        # What the user leaves unticked is not brought back at the next
        # start; ticking lifts that again.
        for name in self._boxes:
            if name in ticked:
                campaign_sync.lift_decline(name)
            else:
                campaign_sync.remember_declined(name)
        self.buttons.setEnabled(False)
        self.info.setText(tr('Fetching the campaigns…'))

        def work():
            session = campaign_sync._session()
            return [campaign_sync.fetch_one(n, session) for n in todo]

        self._start(work, lambda res, err: self._fetched(res, err, drop))

    def _fetched(self, results, error, drop):
        if error:
            self._log('warning', 'Campaign fetch: %s', error)
            QMessageBox.warning(self, tr('Campaigns from Commons'), error)
            self.buttons.setEnabled(True)
            self.info.setText(error)
            return
        lines = []
        for r in results:
            fn, err = campaign_sync.install(r)
            if fn:
                self.changed = True
                self._log('info', 'Campaign %s written to %s.', r['name'], fn)
                lines.append(f'✓ {r["name"]}')
            else:
                self._log('warning', 'Campaign %s: %s', r['name'], err)
                lines.append(f'✗ {r["name"]}: {err}')
            for note in r.get('notes') or []:
                self._log('info', 'Campaign %s: %s', r['name'], note)
                lines.append(f'    – {note}')
        for name in drop:
            if campaign_sync.remove(name):
                self.changed = True
                self._log('info', 'Campaign %s removed.', name)
                lines.append(tr('✓ {name} removed').format(name=name))
        if lines:
            QMessageBox.information(
                self, tr('Campaigns from Commons'), '\n'.join(lines))
        self.accept()
