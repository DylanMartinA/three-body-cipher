from pathlib import Path

import nbformat
import pytest
from nbclient import NotebookClient

NOTEBOOKS = sorted((Path(__file__).parent.parent / 'notebooks').glob('*.ipynb'))
# for cells that start a server or wait on someone, which the smoke test must never run
SKIP_TAG = 'skip-execution'


def execute(notebook: nbformat.NotebookNode, folder: Path) -> None:
    # from the notebook's own folder, as jupyter runs it, so relative paths to results/ work
    NotebookClient(
        notebook,
        timeout=60,
        skip_cells_with_tag=SKIP_TAG,
        resources={'metadata': {'path': folder}},
    ).execute()


@pytest.mark.parametrize('path', NOTEBOOKS, ids=lambda path: path.name)
def test_notebook_runs(path: Path) -> None:
    execute(nbformat.read(path, as_version=nbformat.NO_CONVERT), path.parent)


def test_cells_tagged_to_skip_never_run(tmp_path: Path) -> None:
    skipped = nbformat.v4.new_code_cell("open('ran', 'w').close()", metadata={'tags': [SKIP_TAG]})
    execute(nbformat.v4.new_notebook(cells=[skipped]), tmp_path)
    assert not (tmp_path / 'ran').exists()


@pytest.mark.parametrize('path', NOTEBOOKS, ids=lambda path: path.name)
def test_cells_that_start_the_viewer_are_tagged_to_skip(path: Path) -> None:
    notebook = nbformat.read(path, as_version=nbformat.NO_CONVERT)
    untagged = [
        index
        for index, cell in enumerate(notebook.cells)
        if cell.cell_type == 'code'
        and any(call in cell.source for call in ('start_viewer(', 'stop_server('))
        and SKIP_TAG not in cell.metadata.get('tags', [])
    ]
    assert untagged == []


@pytest.mark.parametrize('path', NOTEBOOKS, ids=lambda path: path.name)
def test_notebook_is_committed_without_outputs(path: Path) -> None:
    notebook = nbformat.read(path, as_version=nbformat.NO_CONVERT)
    dirty_cells = [
        index
        for index, cell in enumerate(notebook.cells)
        if cell.cell_type == 'code' and (cell.outputs or cell.execution_count is not None)
    ]
    assert dirty_cells == []
