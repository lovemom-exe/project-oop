"""Kiểm tra tĩnh notebook, không chạy mạng hoặc GPU."""

import ast
import json
import re
from pathlib import Path

import pytest

NOTEBOOKS = Path(__file__).resolve().parents[1] / "notebooks"
SECRET = re.compile(r"(?:ghp_|github_pat_|hf_)[A-Za-z0-9]{20,}|KGAT_")
NONCOMMERCIAL = re.compile(r"facebook/map-anything(?!-apache)")


def validate_notebook(path):
    notebook = json.loads(path.read_text())
    assert notebook["nbformat"] == 4
    for cell in notebook["cells"]:
        assert cell["cell_type"] in {"code", "markdown", "raw"}
        source = cell["source"]
        source = "".join(source) if isinstance(source, list) else source
        assert not SECRET.search(source), "chuỗi giống bí mật"
        assert not NONCOMMERCIAL.search(source), "checkpoint phi thương mại"
        if cell["cell_type"] == "code":
            assert cell.get("outputs") == [], "output đã lưu"
            lines = [
                line[: len(line) - len(line.lstrip())] + "pass"
                if line.lstrip().startswith(("!", "%"))
                else line
                for line in source.splitlines()
            ]
            ast.parse("\n".join(lines), filename=str(path))


@pytest.mark.parametrize("path", sorted(NOTEBOOKS.glob("*.ipynb")))
def test_repository_notebooks(path):
    validate_notebook(path)


@pytest.mark.parametrize("prefix", ["ghp_", "github_pat_", "hf_", "KGAT_"])
def test_notebook_validation_catches_secret_patterns(tmp_path, prefix):
    path = fake_notebook(tmp_path, f"value = '{prefix + 'x' * 30}'")
    with pytest.raises(AssertionError, match="bí mật"):
        validate_notebook(path)


def fake_notebook(tmp_path, source, outputs=None):
    path = tmp_path / "fake.ipynb"
    path.write_text(
        json.dumps(
            {
                "nbformat": 4,
                "cells": [{"cell_type": "code", "source": source, "outputs": outputs or []}],
            }
        )
    )
    return path


def test_notebook_validation_catches_wrong_checkpoint_and_saved_output(tmp_path):
    path = fake_notebook(tmp_path, "model = 'facebook/" + "map-anything'")
    with pytest.raises(AssertionError, match="checkpoint"):
        validate_notebook(path)
    path = fake_notebook(tmp_path, "print('ok')", [{"output_type": "stream", "text": "ok"}])
    with pytest.raises(AssertionError, match="output"):
        validate_notebook(path)


def test_notebook_validation_catches_invalid_code(tmp_path):
    path = fake_notebook(tmp_path, "print(")
    with pytest.raises(SyntaxError):
        validate_notebook(path)
