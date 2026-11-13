"""Kiểm tra cấu trúc và nội dung các notebook trong repo."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

NOTEBOOKS_DIR = Path(__file__).resolve().parents[1] / "notebooks"
SECRET_PATTERN = re.compile(r"(?:ghp_|github_pat_|hf_)[A-Za-z0-9]{20,}|KGAT_")
BAD_CHECKPOINT_PATTERN = re.compile(r"facebook/map-anything(?!-apache)")


def _source_text(source: str | list[str]) -> str:
    assert isinstance(source, (str, list)), "source phải là chuỗi hoặc danh sách chuỗi"
    if isinstance(source, list):
        assert all(isinstance(part, str) for part in source), "source chứa phần tử không phải chuỗi"
        return "".join(source)
    return source


def _without_ipython_lines(source: str) -> str:
    lines = []
    for line in source.splitlines(keepends=True):
        if line.lstrip().startswith(("!", "%")):
            indentation = line[: len(line) - len(line.lstrip())]
            newline = "\n" if line.endswith("\n") else ""
            lines.append(f"{indentation}pass{newline}")
        else:
            lines.append(line)
    return "".join(lines)


def _validate_notebook(path: Path) -> None:
    notebook_text = path.read_text(encoding="utf-8")
    document = json.loads(notebook_text)
    assert document.get("nbformat") == 4, f"{path}: nbformat phải bằng 4"
    cells = document.get("cells")
    assert isinstance(cells, list), f"{path}: thiếu danh sách cells"

    for index, cell in enumerate(cells):
        assert isinstance(cell, dict), f"{path}: ô {index} không phải object"
        assert "cell_type" in cell, f"{path}: ô {index} thiếu cell_type"
        assert "source" in cell, f"{path}: ô {index} thiếu source"
        source = _source_text(cell["source"])
        if cell["cell_type"] == "code":
            assert cell.get("outputs") == [], f"{path}: ô code {index} có output đã lưu"
            try:
                ast.parse(_without_ipython_lines(source))
            except SyntaxError as exc:
                raise AssertionError(f"{path}: ô code {index} không parse được: {exc}") from exc

    assert not SECRET_PATTERN.search(notebook_text), f"{path}: phát hiện chuỗi giống bí mật"
    assert not BAD_CHECKPOINT_PATTERN.search(notebook_text), f"{path}: checkpoint không được phép"


def _write_notebook(path: Path, cell: dict) -> None:
    path.write_text(
        json.dumps({"nbformat": 4, "cells": [cell]}),
        encoding="utf-8",
    )


def test_all_notebooks_are_valid() -> None:
    notebooks = sorted(NOTEBOOKS_DIR.glob("*.ipynb"))
    assert notebooks, "không tìm thấy notebooks/*.ipynb"
    for notebook in notebooks:
        _validate_notebook(notebook)


def test_notebook_validator_rejects_secret(tmp_path: Path) -> None:
    notebook = tmp_path / "secret.ipynb"
    _write_notebook(
        notebook,
        {
            "cell_type": "code",
            "source": ['credential = "ghp_' + "A" * 20 + '"'],
            "outputs": [],
        },
    )
    with pytest.raises(AssertionError, match="giống bí mật"):
        _validate_notebook(notebook)


def test_notebook_validator_rejects_non_commercial_checkpoint(tmp_path: Path) -> None:
    notebook = tmp_path / "checkpoint.ipynb"
    _write_notebook(
        notebook,
        {
            "cell_type": "code",
            "source": ['checkpoint = "facebook/map-anything"'],
            "outputs": [],
        },
    )
    with pytest.raises(AssertionError, match="checkpoint không được phép"):
        _validate_notebook(notebook)


def test_notebook_validator_rejects_saved_outputs(tmp_path: Path) -> None:
    notebook = tmp_path / "output.ipynb"
    _write_notebook(
        notebook,
        {
            "cell_type": "code",
            "source": ["print('result')"],
            "outputs": [{"output_type": "stream", "text": ["result"]}],
        },
    )
    with pytest.raises(AssertionError, match="output đã lưu"):
        _validate_notebook(notebook)


def test_notebook_validator_parses_ipython_line_inside_if(tmp_path: Path) -> None:
    notebook = tmp_path / "ipython-in-if.ipynb"
    _write_notebook(
        notebook,
        {
            "cell_type": "code",
            "source": ["if enabled:\n", "    !echo ready\n"],
            "outputs": [],
        },
    )
    _validate_notebook(notebook)
