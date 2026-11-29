"""Regression coverage for deterministic Doxygen corrections."""

from pathlib import Path
from runpy import run_path

_TOOL = run_path(str(Path(__file__).resolve().parents[1] / "scripts/check_docstrings.py"))
fix = _TOOL["documentation_fixes"]
apply = _TOOL["apply_fixes"]
errors = _TOOL["documentation_errors"]


def test_scoped_vocabulary_and_idempotency(tmp_path):
    path = tmp_path / "example.py"
    path.write_text(
        '"""! @brief Example."""\n'
        'def first(value: int) -> int:\n'
        '    """Return the value."""\n'
        '    return value  # preserve this\n'
        'def second(value: int) -> int:\n'
        '    """Return the value."""\n'
        '    return value\n',
        encoding="utf-8",
    )
    vocabulary = {"example.py::first::value": "First input."}
    result = fix(path, vocabulary, root=tmp_path)
    assert result.count("@param value First input.") == 1
    assert result.count("@return The value.") == 2
    assert "return value  # preserve this" in result
    path.write_text(result, encoding="utf-8")
    assert fix(path, vocabulary, root=tmp_path) == result
    assert any("second: missing @param value" in error for error in errors(tmp_path))


def test_preview_constructor_unicode_crlf(tmp_path):
    path = tmp_path / "example.py"
    original = (
        '"""Example café."""\r\n'
        'class Example:\r\n'
        '    """Example class."""\r\n'
        '    def __init__(self, value: int) -> None:\r\n'
        '        self.value = value\r\n'
    ).encode()
    path.write_bytes(original)
    vocabulary = {"example.py::Example.__init__::value": "Initial value."}
    proposed = {}
    assert apply(tmp_path, preview=True, vocabulary=vocabulary, proposed=proposed) == 1
    assert path.read_bytes() == original
    result = proposed[path]
    assert "café" in result
    assert "@param self" in result
    assert "@param value Initial value." in result
    assert "@return" not in result
    assert "\n" not in result.replace("\r\n", "")
    assert not errors(tmp_path, proposed=proposed)
    assert apply(tmp_path, vocabulary=vocabulary) == 1
    assert apply(tmp_path, vocabulary=vocabulary) == 0


def test_async_variadic_and_compound_return(tmp_path):
    path = tmp_path / "example.py"
    path.write_text(
        '"""! @brief Example."""\n'
        '@decorator\n'
        'async def process(value, /, *args, flag=False, **kwargs) -> int:\n'
        '    """Process input and return a count."""\n'
        '    return 1\n',
        encoding="utf-8",
    )
    vocabulary = {
        f"example.py::process::{name}": f"Input {name}."
        for name in ("value", "args", "flag", "kwargs")
    }
    result = fix(path, vocabulary, root=tmp_path)
    assert "@return A count." in result
    assert "@decorator\nasync def" in result
    assert not errors(tmp_path, proposed={path: result})


def test_unsupported_literal_is_not_rewritten(tmp_path):
    path = tmp_path / "example.py"
    original = 'r"""Raw documentation."""\n'
    path.write_text(original, encoding="utf-8")
    assert fix(path, root=tmp_path) == original
    assert errors(tmp_path)
