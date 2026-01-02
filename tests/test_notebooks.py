from pathlib import Path

import nbformat
import pytest
from nbclient import NotebookClient

NOTEBOOKS = sorted((Path(__file__).parent.parent / 'notebooks').glob('*.ipynb'))


@pytest.mark.parametrize('path', NOTEBOOKS, ids=lambda path: path.name)
def test_notebook_runs(path: Path) -> None:
    notebook = nbformat.read(path, as_version=nbformat.NO_CONVERT)
    # from the notebook's own folder, as jupyter runs it, so relative paths to results/ work
    NotebookClient(notebook, timeout=60, resources={'metadata': {'path': path.parent}}).execute()


@pytest.mark.parametrize('path', NOTEBOOKS, ids=lambda path: path.name)
def test_notebook_is_committed_without_outputs(path: Path) -> None:
    notebook = nbformat.read(path, as_version=nbformat.NO_CONVERT)
    dirty_cells = [
        index
        for index, cell in enumerate(notebook.cells)
        if cell.cell_type == 'code' and (cell.outputs or cell.execution_count is not None)
    ]
    assert dirty_cells == []
