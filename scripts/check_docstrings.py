"""Enforce documentation coverage for the non-private Python API."""

from __future__ import annotations

import argparse
import ast
import difflib
import re
from pathlib import Path

SOURCE_ROOT = Path("src/sdrforge")


def _is_documented_name(name: str) -> bool:
    """Return whether a name is public or a public Python special method."""
    return not name.startswith("_") or name.startswith("__") and name.endswith("__")


def _base_name(node: ast.expr) -> str | None:
    """Return the terminal name of a class base expression."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _is_interface(node: ast.ClassDef) -> bool:
    """Return whether a class declares a protocol or abstract interface."""
    if any(_base_name(base) in {"Protocol", "ABC"} for base in node.bases):
        return True
    return any(
        isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
        and any(
            _base_name(decorator) == "abstractmethod"
            for decorator in member.decorator_list
        )
        for member in node.body
    )


def _public_symbols(path: Path) -> list[tuple[int, str, ast.AST]]:
    """Return public symbols plus private interface declarations in *path*."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    symbols: list[tuple[int, str, ast.AST]] = [(1, "module", tree)]

    def visit(
        body: list[ast.stmt], owner: str | None = None, *, interface: bool = False
    ) -> None:
        """Collect public definitions without descending into local functions."""
        for node in body:
            if isinstance(node, ast.ClassDef):
                node_is_interface = _is_interface(node)
                if node.name.startswith("_") and not node_is_interface:
                    continue
                qualified_name = f"{owner}.{node.name}" if owner else node.name
                symbols.append((node.lineno, qualified_name, node))
                visit(node.body, qualified_name, interface=node_is_interface)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not interface and not _is_documented_name(node.name):
                    continue
                qualified_name = f"{owner}.{node.name}" if owner else node.name
                symbols.append((node.lineno, qualified_name, node))

    visit(tree.body)
    return symbols


def _parameters(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    """Return every declared parameter name for a function or method."""
    args = node.args
    names = [
        argument.arg for argument in (*args.posonlyargs, *args.args, *args.kwonlyargs)
    ]
    if args.vararg is not None:
        names.append(args.vararg.arg)
    if args.kwarg is not None:
        names.append(args.kwarg.arg)
    return names


def _returns_value(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Return whether a function annotation declares a result."""
    annotation = node.returns
    return not (
        annotation is None
        or isinstance(annotation, ast.Constant)
        and annotation.value is None
        or isinstance(annotation, ast.Name)
        and annotation.id == "None"
    )


def documentation_errors(root: Path = SOURCE_ROOT) -> list[str]:
    """Return source locations for incomplete Doxygen documentation."""
    errors: list[str] = []
    for path in sorted(root.rglob("*.py")):
        for line, name, node in _public_symbols(path):
            docstring = ast.get_docstring(node, clean=False)
            location = f"{path}:{line}: {name}"
            if docstring is None:
                errors.append(f"{location}: missing docstring")
                continue
            if not docstring.lstrip().startswith("!"):
                errors.append(f'{location}: Doxygen docstring must start with """!')
            if "@brief" not in docstring:
                errors.append(f"{location}: missing @brief")
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for parameter in _parameters(node):
                    pattern = rf"@param(?:\[[^]]+\])?\s+{re.escape(parameter)}\b"
                    if re.search(pattern, docstring) is None:
                        errors.append(f"{location}: missing @param {parameter}")
                if _returns_value(node) and "@return" not in docstring:
                    errors.append(f"{location}: missing @return")
                if not _returns_value(node) and "@return" in docstring:
                    errors.append(f"{location}: unexpected @return for a None return")
    return errors


def _without_docstrings(source: str) -> str:
    """Return an AST fingerprint excluding leading documentation strings."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if ast.get_docstring(node) is not None:
                del node.body[0]
    return ast.dump(tree, include_attributes=False)


def documentation_fixes(path: Path) -> str:
    """Return conservative structural corrections without writing the file."""
    source = path.read_bytes().decode("utf-8")
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))

    def offset(line: int, column: int) -> int:
        prefix = lines[line - 1].encode("utf-8")[:column].decode("utf-8")
        return offsets[line - 1] + len(prefix)

    edits: list[tuple[int, int, str]] = []
    for _, _, node in _public_symbols(path):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        doc = ast.get_docstring(node)
        if not doc or not doc.strip("! \n\t"):
            continue
        statement = node.body[0]
        if not isinstance(statement, ast.Expr):
            continue
        start = offset(statement.lineno, statement.col_offset)
        end = offset(statement.end_lineno or statement.lineno, statement.end_col_offset or 0)
        literal = source[start:end]
        # Avoid rewriting escaped, concatenated or nonstandard literals.
        if not literal.startswith('"""') or not literal.endswith('"""'):
            continue
        if "\\" in literal or '"""' in literal[3:-3]:
            continue
        content = doc.lstrip()
        if not content.startswith("!"):
            content = "! " + content
        if "@brief" not in content:
            description = content[1:].lstrip()
            if description and not description.startswith(("@", "\\")):
                content = "! @brief " + description
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for parameter in _parameters(node):
                pattern = rf"@param(?:\[[^]]+\])?\s+{re.escape(parameter)}\b"
                if parameter in {"self", "cls"} and re.search(pattern, content) is None:
                    description = "Instance of this class." if parameter == "self" else "Class receiving the call."
                    content += f"\n@param {parameter} {description}"
        if content == doc:
            continue
        indent = " " * statement.col_offset
        newline = "\r\n" if "\r\n" in source else "\n"
        replacement = '"""' + content.replace("\n", newline + indent)
        if "\n" in content:
            replacement += newline + indent
        replacement += '"""'
        edits.append((start, end, replacement))
    for start, end, replacement in sorted(edits, reverse=True):
        source = source[:start] + replacement + source[end:]
    if _without_docstrings(source) != _without_docstrings(path.read_bytes().decode("utf-8")):
        raise ValueError(f"Executable code changed in {path}")
    return source


def apply_fixes(root: Path, *, preview: bool = False) -> int:
    """Preview or write verified docstring-only changes."""
    changed = 0
    for path in sorted(root.rglob("*.py")):
        original = path.read_bytes().decode("utf-8")
        corrected = documentation_fixes(path)
        if corrected == original:
            continue
        changed += 1
        if preview:
            print("".join(difflib.unified_diff(
                original.splitlines(keepends=True),
                corrected.splitlines(keepends=True),
                fromfile=str(path),
                tofile=str(path),
            )), end="")
        else:
            path.write_bytes(corrected.encode("utf-8"))
    return changed


def main() -> int:
    """Print missing documentation and return a CI-friendly status code."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--fix', action='store_true', help='Apply safe structural fixes')
    mode.add_argument('--diff', action='store_true', help='Preview safe structural fixes')
    args = parser.parse_args()
    if args.fix or args.diff:
        changed = apply_fixes(SOURCE_ROOT, preview=args.diff)
        print(f'{changed} file(s) with safe documentation corrections.')
    errors = documentation_errors()
    if not errors:
        print("All non-private Python symbols have complete Doxygen documentation.")
        return 0

    print("Doxygen documentation errors:")
    for error in errors:
        print(f"  {error}")
    print(f"\n{len(errors)} documentation error(s) found.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
