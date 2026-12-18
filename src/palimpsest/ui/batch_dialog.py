"""Copy a page's recipe to other pages and run it (neural steps included)."""
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QLabel, QProgressBar,
                               QPushButton, QRadioButton, QVBoxLayout)

from ..core.jobs import JobState
from . import icons
from .bridge import JobBridge
from .i18n import tr, tr_error


class BatchDialog(QDialog):
    def __init__(self, session, from_id: str, selected_ids, all_ids, parent=None):
        super().__init__(parent)
        self.session, self.from_id = session, from_id
        self._selected, self._all = list(selected_ids), list(all_ids)
        self._job = None
        self._bridge = JobBridge(self._update, self)
        self.setWindowTitle(tr("Apply recipe to pages"))
        self.setMinimumWidth(420)
        label = session.pages[from_id].label
        self.rb_selected = QRadioButton(tr("Selected pages ({n})").format(n=len(self._selected)))
        self.rb_all = QRadioButton(tr("All pages ({n})").format(n=len(self._all)))
        grp = QButtonGroup(self)
        grp.addButton(self.rb_selected)
        grp.addButton(self.rb_all)
        (self.rb_selected if self._selected else self.rb_all).setChecked(True)
        self.rb_selected.setEnabled(bool(self._selected))
        self.run_button = QPushButton(icons.icon("paint-tool"), " " + tr("Apply"))
        self.run_button.clicked.connect(self._run)
        self.cancel_button = QPushButton(tr("Cancel job"))
        self.cancel_button.hide()
        self.cancel_button.clicked.connect(self._cancel)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.hide()
        self._summary = QLabel("")
        self._summary.setWordWrap(True)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("Copy the recipe of {name} to:").format(name=label)))
        lay.addWidget(self.rb_selected)
        lay.addWidget(self.rb_all)
        lay.addWidget(self.run_button)
        lay.addWidget(self.cancel_button)
        lay.addWidget(self.bar)
        lay.addWidget(self._summary)
        lay.addWidget(box)

    def summary_text(self) -> str:
        return self._summary.text()

    def _run(self) -> None:
        ids = self._all if self.rb_all.isChecked() else self._selected
        if not ids:
            return
        recipe = self.session.recipe_for(self.from_id)
        self.session.replicate(recipe, [i for i in ids if i != self.from_id])
        self.run_button.setEnabled(False)
        self.cancel_button.show()
        self.bar.show()
        self._summary.setText("")
        self._job = self.session.run_batch(ids, recipe, on_update=self._bridge)

    def _cancel(self) -> None:
        if self._job:
            self.session.jobs.cancel(self._job)

    def _update(self, st: JobState) -> None:
        self.bar.setValue(int(st.progress * 1000))
        if st.state not in ("done", "error", "cancelled"):
            return
        self.run_button.setEnabled(True)
        self.cancel_button.hide()
        self.bar.hide()
        if st.state == "error":
            self._summary.setText(tr("Failed:") + f" {tr_error(st.error or '')}")
        elif st.state == "cancelled":
            self._summary.setText(tr("Cancelled."))
        else:
            res = st.result
            text = tr("Done: {n} page(s).").format(n=len(res.done))
            if res.skipped_unpaired:
                names = ", ".join(self.session.pages[i].label for i in res.skipped_unpaired)
                text += "\n" + tr("Show-through not applied, no paired verso:") + f" {names}"
            self._summary.setText(text)
