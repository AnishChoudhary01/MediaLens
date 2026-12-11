import ast
import json
from datetime import datetime
from unittest.mock import Mock

import pandas as pd
import pytest

from src.config import PROJECT_ROOT
from src.timestamps import IST


def notebook(name):
    return json.loads((PROJECT_ROOT / "notebooks" / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["01_EDA_and_Model_Kaggle.ipynb", "bda.ipynb"])
def test_notebook_cells_compile_without_stale_outputs(name):
    for cell in notebook(name)["cells"]:
        if cell["cell_type"] == "code":
            ast.parse("".join(cell["source"]))
            assert cell["outputs"] == []
            assert cell["execution_count"] is None


def test_eda_through_wordcloud_preprocessing_without_training(monkeypatch):
    frame = pd.DataFrame(
        [
            [label, i, "date", "flag", "user", text]
            for i, (label, text) in enumerate(
                [(0, "This is awful terrible news"), (4, "This is wonderful amazing news")] * 5
            )
        ]
    )
    monkeypatch.setattr(pd, "read_csv", lambda *args, **kwargs: frame.copy())
    monkeypatch.chdir(PROJECT_ROOT)
    scope = {}
    for cell in notebook("01_EDA_and_Model_Kaggle.ipynb")["cells"][:8]:
        if cell["cell_type"] == "code":
            exec(compile("".join(cell["source"]), "eda-cell", "exec"), scope)
    assert set(scope["df"].label) == {0, 2}
    import matplotlib.pyplot as plt

    plt.close("all")


def test_regional_notebook_complete_workflow_with_controlled_html(monkeypatch):
    date = datetime.now(IST).isoformat()
    html = f'<meta property="article:published_time" content="{date}"><a href="/city/mumbai/hospital/articleshow/1.cms"><h3>Mumbai opens a new hospital</h3></a>'
    monkeypatch.setattr("src.http.get_toi_html", lambda *args, **kwargs: html)
    monkeypatch.setattr("src.timestamps.get_toi_html", lambda *args, **kwargs: html)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    prompt = Mock(return_value="Mumbai")
    monkeypatch.setattr("builtins.input", prompt)
    monkeypatch.chdir(PROJECT_ROOT)
    scope = {}
    for cell in notebook("bda.ipynb")["cells"]:
        if cell["cell_type"] == "code":
            exec(compile("".join(cell["source"]), "regional-cell", "exec"), scope)
    assert len(scope["df_final"]) == 1
    assert prompt.call_count == 1
    fixture = pd.DataFrame(
        {
            "headline": ["Mumbai opens hospital", "Pune opens hospital"],
            "url": ["https://example.com/mumbai", "https://example.com/pune"],
        }
    )
    assert scope["enhanced_filter_by_state"](fixture, "Mumbai").headline.tolist() == ["Mumbai opens hospital"]
