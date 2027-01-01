"""Reading records from a file's text, and rewriting that text with small edits."""

from __future__ import annotations

import csv
import io
import json
import re
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, NamedTuple

import yaml

# All of these are plain text that Git can show line by line. Formats such as Excel
# workbooks or SQLite databases are left out on purpose, since their changes can't be read.
SUFFIXES = (
    ".yaml",
    ".yml",
    ".toml",
    ".json",
    ".jsonc",
    ".jsonl",
    ".csv",
    ".tsv",
    ".txt",
    ".md",
    ".markdown",
)

Additions = Sequence[Mapping[str, Any]]


class Found(NamedTuple):
    """A raw record in a file, and where it starts."""

    position: str  # "line 3" or "record 2"
    line: int | None  # only for formats whose parser tells it
    raw: Any


class RewriteError(ValueError):
    """The file can't be rewritten safely, so it is left alone."""


def read_text(path: Path) -> str:
    # Keeps line endings as they are. The mark that Excel adds to CSVs stays too, so that
    # rewriting preserves it, and parse() drops it.
    return decode(path.read_bytes())


def decode(data: bytes) -> str:
    """The text of a file, or a ValueError that says where it isn't text."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        line = data.count(b"\n", 0, error.start) + 1
        raise ValueError(f"line {line} is not UTF-8 text, save the file as UTF-8") from None


def parse(
    path: Path, text: str, at: str | None, body: str | None, *, strict: bool = True
) -> Iterator[Found]:
    """Yield every raw record in a file's text, with its place.

    `body` is the field for the text below the front matter of a Markdown file, or for the
    lines of a text file.

    Unless `strict`, accept a field that is written twice, and use its last value. Also accept
    a CSV file that uses semicolons, which then has a single column.
    """
    text = _normal(text)
    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv"):
        header, _, rows = _csv_rows(text, _delimiter(suffix))
        if strict:
            if suffix == ".csv" and len(header) == 1 and ";" in header[0]:
                raise ValueError("the columns are separated by semicolons, save it with commas")
            _refuse_repeated([name for name in header if name])
        for number, cells, _ in rows:
            if len(cells) > len(header):
                raise ValueError(f"line {number} has more cells than the header")
            # CSV can't tell empty from missing, so model defaults apply to both.
            fields = {k: v for k, v in zip(header, cells, strict=False) if v}
            yield Found(f"line {number}", number, fields)
        return
    if suffix == ".jsonl":
        for number, line in enumerate(text.split("\n"), start=1):
            if line.strip():
                try:
                    yield Found(f"line {number}", number, _load_json(line, strict))
                except ValueError as error:
                    raise ValueError(f"line {number}: {error}") from error
        return
    if suffix == ".txt":
        assert body is not None
        for number, line in enumerate(text.split("\n"), start=1):
            if line.strip():
                yield Found(f"line {number}", number, {body: line.strip()})
        return
    if suffix in (".md", ".markdown"):
        if at is not None:
            raise ValueError("at= doesn't apply to Markdown files")
        start, end, content = _front_matter(text)
        # The empty lines make the line numbers in errors right.
        fields, _ = _load_yaml("\n" * text.count("\n", 0, start) + text[start:end], strict)
        if fields is None:
            fields = {}
        if not isinstance(fields, dict):
            raise ValueError(f"expected fields in the front matter, found {type(fields).__name__}")
        if body is not None:
            if body in fields:
                raise ValueError(f"{body!r} is in the front matter, but holds the text below it")
            fields[body] = content
        yield Found("front matter", None, fields)
        return

    root = None
    if suffix in (".yaml", ".yml"):
        data, root = _load_yaml(text, strict)
    else:
        data = _load(suffix, text, strict)
    if suffix in (".yaml", ".yml") and _is_blank(data, at):
        return
    if at is not None:
        if not isinstance(data, dict) or at not in data:
            raise ValueError(f"no top-level entry {at!r}")
        data = data[at]
    lines = [node.start_mark.line + 1 for node in _record_nodes(root, at)[1]] if root else None
    if isinstance(data, list):
        for number, item in enumerate(data, start=1):
            yield Found(f"record {number}", lines[number - 1] if lines else None, item)
    elif isinstance(data, dict):
        yield Found("record 1", lines[0] if lines else None, data)
    else:
        # Every problem with a file is a ValueError
        # ruff: ignore[type-check-without-type-error]
        raise ValueError(f"expected a list or a mapping, found {type(data).__name__}")


def _is_blank(data: Any, at: str | None) -> bool:
    """Whether a YAML file has nothing, or only comments, where its records belong."""
    if at is not None and isinstance(data, dict) and at in data:
        data = data[at]
    return data is None


def _load(suffix: str, text: str, strict: bool = True) -> Any:
    if suffix == ".json":
        return _load_json(text, strict)
    if suffix == ".jsonc":
        return _load_json(_without_comments(text), strict)
    if suffix in (".yaml", ".yml"):
        return _load_yaml(text, strict)[0]
    if suffix == ".toml":
        return tomllib.loads(text)
    raise ValueError(f"unsupported file type {suffix!r}, use one of {', '.join(SUFFIXES)}")


def _refuse_repeated(names: Sequence[str]) -> None:
    for name in names:
        if names.count(name) > 1:
            raise ValueError(f"{name!r} is written twice")


def _load_json(text: str, strict: bool) -> Any:
    def fields(pairs: Sequence[tuple[str, Any]]) -> dict[str, Any]:
        result = dict(pairs)
        if len(result) < len(pairs):
            _refuse_repeated([name for name, _ in pairs])
        return result

    return json.loads(text, object_pairs_hook=fields if strict else None)


class _StrictLoader(yaml.SafeLoader):
    """Refuses a field that is written twice, where PyYAML uses the last one."""

    def compose_mapping_node(self, anchor: Any) -> yaml.MappingNode:
        node = super().compose_mapping_node(anchor)
        seen = set()
        for key, _ in node.value:
            # A record may merge several others with "<<", and then replace their fields.
            if isinstance(key, yaml.ScalarNode) and key.tag != "tag:yaml.org,2002:merge":
                if (key.tag, key.value) in seen:
                    line = key.start_mark.line + 1
                    raise ValueError(f"line {line}: {key.value!r} is written twice")
                seen.add((key.tag, key.value))
        return node


# PyYAML comes without its C code on some systems. It matters for the history of a record, which
# reads every version of a file.
_FastLoader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _load_yaml(text: str, strict: bool) -> tuple[Any, yaml.Node | None]:
    """The data, and the node it was made from, which knows the lines."""
    # These are the steps of yaml.load(), which would need a second pass to find the lines.
    loader = (_StrictLoader if strict else _FastLoader)(text)
    try:
        root = loader.get_single_node()
        return (None if root is None else loader.construct_document(root)), root
    finally:
        loader.dispose()


def rewrite(
    path: Path, text: str, at: str | None, additions: Additions, order: Sequence[int]
) -> str:
    """Add missing fields to records, then put the records in the given order.

    `additions` has an entry per record in the file. Everything else in the text, such as
    comments, stays as it is. The caller must check the result by parsing it.
    """
    mark = "\ufeff" if text.startswith("\ufeff") else ""
    windows = "\r\n" in text
    result = _normal(text)

    suffix = path.suffix.lower()
    moved = list(order) != sorted(order)
    if suffix in (".csv", ".tsv"):
        result = _rewrite_csv(result, additions, order, _delimiter(suffix))
    elif suffix == ".jsonl":
        lines = [line for line in result.split("\n") if line.strip()]
        lines = [
            json.dumps(_merged(json.loads(line), new), ensure_ascii=False) if new else line
            for line, new in zip(lines, additions, strict=True)
        ]
        result = "".join(lines[i] + "\n" for i in order)
    elif suffix == ".txt":
        # A line is a whole record, so there is never anything to add to one
        lines = [line for line in result.split("\n") if line.strip()]
        result = "".join(lines[i] + "\n" for i in order)
    elif suffix in (".json", ".jsonc"):
        if suffix == ".jsonc" and _without_comments(result) != result:
            raise RewriteError("JSON with comments or trailing commas can only be read for now")
        result = _rewrite_json(result, at, additions, order)
    elif suffix == ".toml":
        result = _add_to_toml(result, at, additions)
        if moved:
            result = _move_toml(result, at, order)
    elif suffix in (".md", ".markdown"):
        start, end, _ = _front_matter(result)
        front = _add_to_yaml(result[start:end], None, additions)
        if start == 0 and front:  # it had none
            front = f"---\n{front}---\n"
        result = result[:start] + front + result[end:]
    else:
        result = _add_to_yaml(result, at, additions)
        if moved:
            result = _move_yaml(result, at, order)
    return mark + (result.replace("\n", "\r\n") if windows else result)


def edit(
    path: Path, text: str, at: str | None, body: str | None, records: Sequence[Any | None]
) -> str:
    """Change values that are in a file, or remove records, and leave the rest as it is.

    `records` has the new raw record for each one in the file, or None to remove it. Fields
    can't be added to a record, only to data inside one of its fields. The caller must check
    the result by parsing it.
    """
    old = [found.raw for found in parse(path, text, at, body)]
    kept = [i for i, record in enumerate(records) if record is not None]
    mark = "\ufeff" if text.startswith("\ufeff") else ""
    windows = "\r\n" in text
    result = _normal(text)
    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv"):
        result = _edit_csv(result, records, old, _delimiter(suffix))
    elif suffix == ".jsonl":
        lines = [line for line in result.split("\n") if line.strip()]
        result = "".join(
            (
                lines[i]
                if records[i] == old[i]
                else json.dumps(_plain(records[i]), ensure_ascii=False)
            )
            + "\n"
            for i in kept
        )
    elif suffix == ".txt":
        result = _edit_lines(result, records, old)
    elif suffix in (".json", ".jsonc"):
        if suffix == ".jsonc" and _without_comments(result) != result:
            raise RewriteError("JSON with comments or trailing commas can only be read for now")
        data = json.loads(result)
        holder = data if at is None else data[at]
        new = _plain([records[i] for i in kept] if isinstance(holder, list) else records[0])
        result = str(_json_style(result)(new if at is None else {**data, at: new}))
    elif suffix == ".toml":
        result = _edit_toml(result, at, records, old)
        if len(kept) < len(records):
            result = _move_toml(result, at, kept)
    elif suffix in (".md", ".markdown"):
        start, end, content = _front_matter(result)
        below = result[end : len(result) - len(content)]  # the line that closes the fields
        fields = [{k: v for k, v in r[0].items() if k != body} for r in (old, records) if r[0]]
        new = None if body is None or records[0] is None else records[0][body]
        if new not in (None, content):
            content, below = new, _ended(below)
        front = _edit_yaml(result[start:end], None, *fields)
        result = result[:start] + front + below + content
    else:
        result = _edit_yaml(
            result,
            at,
            old,
            [o if new is None else new for o, new in zip(old, records, strict=True)],
        )
        if len(kept) < len(records):
            result = _move_yaml(result, at, kept)
    return mark + (result.replace("\n", "\r\n") if windows else result)


def dump(
    path: Path, records: Sequence[Mapping[str, Any]], at: str | None, body: str | None, many: bool
) -> str:
    """The text of a new file. Unless `many`, it holds a single record and not a list."""
    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv", ".jsonl", ".txt"):
        return append(path, "", at, records)
    if suffix in (".md", ".markdown"):
        if many:
            raise RewriteError("a Markdown file holds a single record")
        (record,) = records
        front = "".join(_yaml_field(k, v, 0) for k, v in record.items() if k != body)
        return f"---\n{front}---\n{record.get(body, '') if body else ''}"
    if suffix in (".json", ".jsonc"):
        plain = [_plain(record) for record in records]
        data = plain if many else plain[0]
        return json.dumps(data if at is None else {at: data}, indent=2, ensure_ascii=False) + "\n"
    if suffix == ".toml":
        if many:
            return append(path, "", at, records)
        return ("" if at is None else f"[{_toml_key(at)}]\n") + _toml_fields(records[0])
    if suffix not in (".yaml", ".yml"):
        raise RewriteError(f"unsupported file type {suffix!r}, use one of {', '.join(SUFFIXES)}")
    column = 0 if at is None else 2
    start = _yaml_start(at)
    if many:
        return start + ("".join(_yaml_item(r, column) for r in records) or " " * column + "[]\n")
    fields = "".join(_yaml_field(k, v, column) for k, v in records[0].items())
    return start + " " * column + fields.rstrip(" ")


def append(path: Path, text: str, at: str | None, records: Sequence[Mapping[str, Any]]) -> str:
    """Add records at the end of a file's list, and leave the rest of the text as it is."""
    mark = "\ufeff" if text.startswith("\ufeff") else ""
    windows = "\r\n" in text
    result = _normal(text)
    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv"):
        result = _append_csv(result, records, _delimiter(suffix))
    elif suffix == ".jsonl":
        lines = "".join(json.dumps(_plain(r), ensure_ascii=False) + "\n" for r in records)
        result = _ended(result) + lines
    elif suffix == ".txt":
        result = _ended(result) + "".join(_line(r) for r in records)
    elif suffix in (".json", ".jsonc"):
        if suffix == ".jsonc" and _without_comments(result) != result:
            raise RewriteError("JSON with comments or trailing commas can only be read for now")
        data = json.loads(result)
        items = data if at is None else data[at]
        if not isinstance(items, list):
            raise RewriteError("this file holds a single record, not a list")
        items += [_plain(r) for r in records]
        # An empty list doesn't show how to write one with records.
        result = str((_json_style(result) if len(items) > len(records) else _new_json)(data))
    elif suffix == ".toml":
        if at is None:
            raise RewriteError("a TOML list needs a name, so set at= on the collection")
        for record in records:
            gap = "\n" if result.strip() else ""
            result = f"{_ended(result)}{gap}[[{_toml_key(at)}]]\n{_toml_fields(record)}"
    elif suffix in (".yaml", ".yml"):
        result = _append_yaml(result, at, records)
    else:
        raise RewriteError("this file holds a single record, not a list")
    return mark + (result.replace("\n", "\r\n") if windows else result)


def holds_list(path: Path, text: str, at: str | None) -> bool:
    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv", ".jsonl", ".txt"):
        return True
    if suffix in (".md", ".markdown"):
        return False
    data = _load(suffix, _normal(text))
    if _is_blank(data, at):
        return True
    return isinstance(data if at is None else data[at], list)


def other_entries(path: Path, text: str, at: str | None) -> list[str]:
    """What a file holds next to the entry with its records."""
    suffix = path.suffix.lower()
    if at is None or suffix in (".csv", ".tsv", ".jsonl", ".txt"):
        return []
    return [str(name) for name in _load(suffix, _normal(text)) or () if name != at]


def has_comments(path: Path, text: str) -> bool:
    text = _normal(text)
    suffix = path.suffix.lower()
    if suffix == ".jsonc":
        string = r'"(?:[^"\\]|\\.)*"'
        return re.search(r"//|/\*", re.sub(string, "", text)) is not None
    if suffix == ".toml":
        strings = r"\"{3}.*?\"{3}|'{3}.*?'{3}|\"(?:[^\"\\\n]|\\.)*\"|'[^'\n]*'"
        return "#" in re.sub(strings, "", text, flags=re.DOTALL)
    if suffix in (".md", ".markdown"):
        start, stop, _ = _front_matter(text)
        text = text[start:stop]
    elif suffix not in (".yaml", ".yml"):
        return False
    return _yaml_has_comments(text)


def _yaml_has_comments(text: str) -> bool:
    end = 0
    for token in yaml.scan(text, Loader=yaml.SafeLoader):
        if "#" in text[end : token.start_mark.index]:
            return True
        end = token.end_mark.index
    return "#" in text[end:]


def matches(pattern: str, path: str) -> bool:
    """Whether a glob pattern matches a path, as Path.glob would."""
    regex = ""
    for part in re.split(r"(\*\*/|\*|\?|\[[^\]]+\])", pattern):
        if part == "**/":
            regex += "(?:.*/)?"
        elif part == "*":
            regex += "[^/]*"
        elif part == "?":
            regex += "[^/]"
        elif part.startswith("[") and part.endswith("]"):
            regex += part.replace("[!", "[^")
        else:
            regex += re.escape(part)
    return re.fullmatch(regex, path) is not None


def _ended(text: str) -> str:
    return text if not text or text.endswith("\n") else text + "\n"


def _normal(text: str) -> str:
    return text.removeprefix("\ufeff").replace("\r\n", "\n")


# CSV


def _delimiter(suffix: str) -> str:
    return "\t" if suffix == ".tsv" else ","


def _csv_rows(text: str, delimiter: str) -> tuple[list[str], str, list[tuple[int, list[str], str]]]:
    """The header and its own text, then each row's last line number, cells and own text."""
    lines = io.StringIO(text, newline="").readlines()
    reader = csv.reader(lines, delimiter=delimiter, strict=True)
    rows = []
    done = 0
    for cells in reader:
        own = "".join(lines[done : reader.line_num])
        done = reader.line_num
        if cells:
            rows.append((reader.line_num, cells, own.lstrip("\n").rstrip("\n") + "\n"))
    if not rows:
        return [], "", []
    return rows[0][1], rows[0][2], rows[1:]


def _csv_line(cells: Sequence[str], delimiter: str) -> str:
    out = io.StringIO(newline="")
    csv.writer(out, delimiter=delimiter, lineterminator="\n").writerow(cells)
    return out.getvalue()


def _rewrite_csv(text: str, additions: Additions, order: Sequence[int], delimiter: str) -> str:
    header, own_header, rows = _csv_rows(text, delimiter)
    columns = list(dict.fromkeys(name for new in additions for name in new if name not in header))
    front = [c for c in columns if any(_goes_first(c, new) for new in additions)]
    names = front + header + [c for c in columns if c not in front]
    head = _csv_line(names, delimiter) if columns else own_header
    result = []
    for (_, cells, own), new in zip(rows, additions, strict=True):
        if new or columns:
            values = {**dict(zip(header, cells, strict=False)), **_cells(new)}
            result.append(_csv_line([values.get(name, "") for name in names], delimiter))
        else:
            result.append(own)
    return head + "".join(result[i] for i in order)


def _edit_csv(text: str, records: Sequence[Any | None], old: Sequence[Any], delimiter: str) -> str:
    header, top, rows = _csv_rows(text, delimiter)
    result = _ended(top)
    for (_, _, line), before, record in zip(rows, old, records, strict=True):
        if record == before:
            result += _ended(line)
        elif record is not None:
            cells = _cells(record)
            result += _csv_line([cells.get(name, "") for name in header], delimiter)
    return result


def _append_csv(text: str, records: Sequence[Mapping[str, Any]], delimiter: str) -> str:
    header, _, rows = _csv_rows(text, delimiter)
    columns = list(dict.fromkeys(n for r in records for n in r if n not in header))
    names = header + columns
    if columns:
        blank: list[dict[str, Any]] = [dict.fromkeys(columns, "") for _ in rows]
        kept = _rewrite_csv(text, blank, range(len(rows)), delimiter) if rows else ""
        text = kept or _csv_line(names, delimiter)
    lines = [_cells(r) for r in records]
    return _ended(text) + "".join(
        _csv_line([line.get(name, "") for name in names], delimiter) for line in lines
    )


def _cells(new: Mapping[str, Any]) -> dict[str, str]:
    return {name: _cell(name, value) for name, value in new.items()}


def _cell(name: str, value: Any) -> str:
    if isinstance(value, (list, dict)):
        raise RewriteError(f"{name}: a CSV cell can't hold a list or nested data")
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(_plain(value))


# Text


def _edit_lines(text: str, records: Sequence[Any | None], old: Sequence[Any]) -> str:
    pairs = iter(zip(old, records, strict=True))
    result = ""
    for line in _ended(text).split("\n")[:-1]:
        before, record = next(pairs) if line.strip() else (None, None)
        if record == before:
            result += line + "\n"
        elif record is not None:
            result += _line(record)
    return result


def _line(record: Mapping[str, Any]) -> str:
    for name, value in record.items():
        text = "" if isinstance(value, (list, dict)) else _cell(name, value)
        if not text or text != text.strip() or len(text.splitlines()) > 1:
            raise RewriteError(f"{name}: {value!r} doesn't fit on a line of a text file")
        return text + "\n"
    raise RewriteError("a record without a value doesn't fit in a text file")


# JSON


def _rewrite_json(text: str, at: str | None, additions: Additions, order: Sequence[int]) -> str:
    data = json.loads(text)
    dump = _json_style(text)
    records = data if at is None else data[at]
    many = isinstance(records, list)
    items = [
        _merged(item, new) if new else item
        for item, new in zip(records if many else [records], additions, strict=True)
    ]
    changed = [items[i] for i in order] if many else items[0]
    if at is None:
        data = changed
    else:
        data[at] = changed
    return str(dump(data))


def _merged(record: Mapping[str, Any], new: Mapping[str, Any]) -> dict[str, Any]:
    first = {k: _plain(v) for k, v in new.items() if _goes_first(k, new)}
    return {**first, **{k: v for k, v in record.items() if k not in first}, **_plain(new)}


def _new_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _json_style(text: str) -> Any:
    """A function that writes JSON the way this text is written, as far as can be told."""
    end = "\n" if text.endswith("\n") else ""
    indent = re.search(r"^[\[{]\n([ \t]+)", text)
    ascii_only = "\\u" in text and text.isascii()

    def dump(value: Any) -> str:
        width = indent.group(1) if indent else None
        return json.dumps(value, indent=width, ensure_ascii=ascii_only) + end

    return dump


def _without_comments(text: str) -> str:
    """Blank out comments and trailing commas, so that error positions stay right."""
    string = r'"(?:[^"\\]|\\.)*"'

    def blank(match: re.Match[str]) -> str:
        found = match.group()
        return found if found.startswith('"') else re.sub(r"[^\n]", " ", found)

    text = re.sub(rf"{string}|//[^\n]*|/\*.*?\*/", blank, text, flags=re.DOTALL)
    return re.sub(rf"{string}|,(?=\s*[\]}}])", blank, text)


# YAML


def _front_matter(text: str) -> tuple[int, int, str]:
    """Where a Markdown file's fields start and end, and the content below them."""
    match = re.match(r"---[ \t]*\n((?:.*\n)*?)---[ \t]*(?:\n|$)", text)
    if match is None:
        return 0, 0, text
    return match.start(1), match.end(1), text[match.end() :]


def _yaml_records(text: str, at: str | None) -> tuple[Any, list[Any]]:
    """The node that holds the records, and a node for each."""
    return _record_nodes(yaml.compose(text, Loader=yaml.SafeLoader), at)


def _record_nodes(root: Any, at: str | None) -> tuple[Any, list[Any]]:
    if at is not None and isinstance(root, yaml.MappingNode):
        # From the end, because fields that are merged in with "<<" are put before the own ones
        root = next(value for key, value in reversed(root.value) if key.value == at)
    return root, root.value if isinstance(root, yaml.SequenceNode) else [root]


def _add_to_yaml(text: str, at: str | None, additions: Additions) -> str:
    if not any(additions):
        return text
    _, nodes = _yaml_records(text, at)
    if nodes == [None]:  # nothing but comments
        block = "".join(_yaml_field(k, v, 0) for k, v in additions[0].items())
        return text + ("" if not text or text.endswith("\n") else "\n") + block
    # From the end, so that earlier positions stay right.
    for node, new in reversed(list(zip(nodes, additions, strict=True))):
        if not new:
            continue
        if not isinstance(node, yaml.MappingNode):
            raise RewriteError("a record is not a mapping")
        start = node.start_mark.index
        if node.flow_style:
            if text[start] != "{":
                raise RewriteError("a record uses an anchor or tag")
            fields = {
                k: f"{k}: {json.dumps(_plain(v), ensure_ascii=False)}" for k, v in new.items()
            }
            head = [f for k, f in fields.items() if _goes_first(k, new)]
            tail = [f for k, f in fields.items() if not _goes_first(k, new)]
            inside = text[start + 1 : node.end_mark.index - 1]
            parts = [*head, *([inside] if node.value else []), *tail]
            text = f"{text[: start + 1]}{', '.join(parts)}{text[node.end_mark.index - 1 :]}"
            continue
        first = node.value[0][0].start_mark
        keys = [k for k in new if _goes_first(k, new)]
        front = "".join(_yaml_field(k, new[k], first.column) for k in keys)
        rest = "".join(_yaml_field(k, v, first.column) for k, v in new.items() if k not in keys)
        if rest:
            end = _line_end(text, _last_line(text, node))
            block = " " * first.column + rest.rstrip(" ")
            text = text[:end] + ("" if text[:end].endswith("\n") else "\n") + block + text[end:]
        text = text[: first.index] + front + text[first.index :]
    return text


class First(dict[str, Any]):
    """Additions of which one, the record's ID, belongs at the top of the record."""

    key: str | None = None


def _goes_first(name: str, new: Mapping[str, Any]) -> bool:
    return isinstance(new, First) and new.key == name


class _Dumper(yaml.SafeDumper):
    """Writes texts of several lines as a block, and never uses anchors."""

    # PyYAML calls it with the value
    # ruff: ignore[unused-method-parameter]
    def ignore_aliases(self, data: Any) -> bool:
        return True


def _write_text(dumper: _Dumper, value: str) -> yaml.ScalarNode:
    # PyYAML writes a block of only empty lines in a way that it can't read
    style = None if "\n" not in value else "|" if value.strip() else '"'
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _write_text)


def _yaml_field(name: str, value: Any, column: int, *, block: bool = False) -> str:
    """`name: value`, ending where the next field at this column can start.

    With `block`, a list has a line for each item, instead of only when it holds nested data.
    """
    if not isinstance(value, (date, datetime)):
        value = _plain(value)
    text = yaml.dump(
        {name: value},
        Dumper=_Dumper,
        default_flow_style=False if block or isinstance(value, str) else None,
        allow_unicode=True,
        width=10**9,
        sort_keys=False,
    )
    if text.startswith("{"):  # a lone field is written as {name: value}
        text = text.strip()[1:-1] + "\n"
    indent = " " * column
    return re.sub(r"\n(?=[^\n])", "\n" + indent, text) + indent


def _yaml_start(at: str | None) -> str:
    return "" if at is None else _yaml_field(at, None, 0).split(":")[0] + ":\n"


def _yaml_item(record: Mapping[str, Any], column: int) -> str:
    """A record as an item of a list."""
    fields = "".join(_yaml_field(k, v, column + 2) for k, v in record.items())
    return " " * column + "- " + (fields.rstrip(" ") or "{}\n")


def _append_yaml(text: str, at: str | None, records: Sequence[Mapping[str, Any]]) -> str:
    root, nodes = _yaml_records(text, at)
    empty = root is None or root.tag == "tag:yaml.org,2002:null"
    if empty or (isinstance(root, yaml.SequenceNode) and not root.value):
        column = 0 if at is None else 2
        items = "".join(_yaml_item(r, column) for r in records)
        if root is None:
            return _ended(text) + _yaml_start(at) + items
        before = text[: root.start_mark.index].rstrip(" ")
        after = text[root.end_mark.index :]
        return _ended(before) + items + after.lstrip(" ").removeprefix("\n")
    if not isinstance(root, yaml.SequenceNode):
        raise RewriteError("this file holds a single record, not a list")
    if root.flow_style:
        raise RewriteError("can't add to a YAML list written inside [ ]")
    # Leave a blank line before each new record if that is how the file is written.
    lines = text.split("\n")
    spaced = len(nodes) > 1 and not lines[_last_line(text, nodes[-2]) + 1].strip()
    gap = "\n" if spaced else ""
    items = "".join(gap + _yaml_item(r, root.start_mark.column) for r in records)
    end = _line_end(text, _last_line(text, nodes[-1]))
    return _ended(text[:end]) + items + text[end:]


def _edit_yaml(text: str, at: str | None, old: Any, new: Any) -> str:
    if old == new:
        return text
    root, _ = _yaml_records(text, at)
    if isinstance(old, list) and not isinstance(root, yaml.SequenceNode):
        ((old,), (new,)) = (old, new)
    # From the end, so that earlier positions stay right.
    for start, end, replacement in sorted(_yaml_edits(text, root, old, new), reverse=True):
        text = text[:start] + replacement + text[end:]
    return text


def _yaml_edits(text: str, node: Any, old: Any, new: Any) -> Iterator[tuple[int, int, str]]:
    """The (start, end, text) replacements that turn one value into another."""
    if old == new:
        return
    if isinstance(node, yaml.MappingNode) and isinstance(new, dict):
        pairs = {key.value: (key, value) for key, value in node.value}
        if len(pairs) != len(node.value) or not set(old) <= set(pairs) or not set(new) <= set(old):
            raise RewriteError("a record uses << or a repeated field")
        parts = [pairs[name] for name in old]
        kept = [name in new for name in old]
        if not all(kept):
            yield from _yaml_removals(text, node, parts, kept)
            if [old[n] for n in new] != list(new.values()):
                raise RewriteError("can't change and remove fields of a record at once")
            return
        for name, (key, value) in pairs.items():
            if value.start_mark.index < key.end_mark.index:
                if old[name] != new[name]:
                    raise RewriteError(f"{name} is an alias")
            elif new[name] == [] and old[name] and not value.flow_style:
                # The brackets may have to be on the line of the name.
                end = _line_end(text, _last_line(text, value))
                # A comment behind an item goes with it, as when the item is removed on its own.
                if re.search(r"^\s*#", text[key.end_mark.index : end], re.MULTILINE):
                    raise RewriteError(f"{name} has a comment that would be lost")
                yield key.end_mark.index, end, ": []\n"
            elif old[name] != new[name]:
                yield from _yaml_value_edits(text, node, key, value, old[name], new[name])
    elif isinstance(node, yaml.SequenceNode) and isinstance(new, list):
        if len(new) == len(old):
            for item, before, after in zip(node.value, old, new, strict=True):
                yield from _yaml_edits(text, item, before, after)
            return
        if new[: len(old)] == old:
            yield _yaml_items_after(text, node, new[len(old) :])
            return
        left = list(new)
        kept = [bool(left) and left[0] == item and left.pop(0) is not left for item in old]
        if left:
            raise RewriteError("can't change and remove items of a list at once")
        yield from _yaml_removals(text, node, [(item, item) for item in node.value], kept)
    elif isinstance(node, yaml.ScalarNode) and node.style not in ("|", ">"):
        start, end = node.start_mark.index, node.end_mark.index
        if text[start : start + 1] in ("&", "!"):
            raise RewriteError("a value uses an anchor or tag")
        # Nothing is written for an empty value, and then the name is right before it
        gap = " " if start == end else ""
        yield start, end, gap + _yaml_scalar(new, node.style)
    else:
        raise RewriteError("can't change this value")


def _yaml_value_edits(
    text: str, node: yaml.MappingNode, key: Any, value: Any, old: Any, new: Any
) -> list[tuple[int, int, str]]:
    """Change the value of a field with small edits, or else write the whole field again."""
    lines = isinstance(new, str) and "\n" in new and not node.flow_style
    try:
        edits = list(_yaml_edits(text, value, old, new))
    except RewriteError:
        whole = _yaml_whole_field(text, node, key, value, new)
        if whole is None:
            raise
        return [whole]
    # A text of several lines would get \n in it, which is hard to read
    whole = _yaml_whole_field(text, node, key, value, new) if lines else None
    return edits if whole is None else [whole]


def _yaml_whole_field(
    text: str, node: yaml.MappingNode, key: Any, value: Any, new: Any
) -> tuple[int, int, str] | None:
    """The edit that writes a field again, or None if that would lose something."""
    start, column = key.start_mark.index, key.start_mark.column
    collection = isinstance(value, yaml.CollectionNode)
    inline = node.flow_style or (collection and value.flow_style)
    end = value.end_mark.index if inline else _line_end(text, _last_line(text, value))
    own = " " * column + text[start:end]
    linked = (yaml.AnchorToken, yaml.AliasToken, yaml.TagToken)
    if any(isinstance(t, linked) for t in yaml.scan(own, Loader=yaml.SafeLoader)):
        return None
    # The scanner takes a comment behind the sign of a block of text as a part of it
    sign = isinstance(value, yaml.ScalarNode) and value.style in ("|", ">")
    if _yaml_has_comments(own) or (sign and "#" in own.partition("\n")[0]):
        return None
    if inline:
        return value.start_mark.index, end, _yaml_scalar(new, None)
    field = _yaml_field(key.value, new, column, block=collection).rstrip(" ")
    if isinstance(new, list) and isinstance(value, yaml.SequenceNode):
        # Items may be further to the right than the name, or right below it
        shift = " " * (value.start_mark.column - column)
        field = re.sub(r"\n(?=[^\n])", "\n" + shift, field)
    return start, end, field


def _yaml_items_after(text: str, node: yaml.SequenceNode, items: Sequence[Any]) -> Any:
    """The edit that adds items at the end of a list."""
    if node.flow_style:
        if text[node.start_mark.index] != "[":
            raise RewriteError("a list uses an anchor or tag")
        place = node.value[-1].end_mark.index if node.value else node.start_mark.index + 1
        added = ", ".join(_yaml_scalar(item, None) for item in items)
        return place, place, f", {added}" if node.value else added
    place = _line_end(text, _last_line(text, node))
    indent = " " * node.start_mark.column
    lines = "".join(f"{indent}- {_yaml_scalar(item, None)}\n" for item in items)
    return place, place, lines if text[:place].endswith("\n") else "\n" + lines


def _yaml_scalar(value: Any, style: str | None) -> str:
    if isinstance(value, str) and style == '"':
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and style == "'" and "\n" not in value:
        return "'" + value.replace("'", "''") + "'"
    if not isinstance(value, (date, datetime)):
        value = _plain(value)
    # Written as in [a, b], which is right outside of brackets too.
    text = yaml.dump(
        [value],
        Dumper=_Dumper,
        default_flow_style=True,
        allow_unicode=True,
        width=10**9,
        sort_keys=False,
    )
    return text.strip()[1:-1]


def _yaml_removals(
    text: str, node: Any, parts: Sequence[tuple[Any, Any]], kept: Sequence[bool]
) -> Iterator[tuple[int, int, str]]:
    """Remove some fields of a mapping, or items of a list, given as (first, last) nodes."""
    if any(last.end_mark.index < first.start_mark.index for first, last in parts):
        raise RewriteError("a record uses an alias")
    start, end = node.start_mark.index, node.end_mark.index
    if node.flow_style:
        if text[start] not in "[{" or "#" in text[start:end]:
            raise RewriteError("a record uses an anchor, tag or # sign")
        left = [
            text[first.start_mark.index : last.end_mark.index]
            for (first, last), keep in zip(parts, kept, strict=True)
            if keep
        ]
        yield start, end, text[start] + ", ".join(left) + text[end - 1]
        return
    if not any(kept):
        raise RewriteError("nothing would be left of a value")
    for i, ((first, last), keep) in enumerate(zip(parts, kept, strict=True)):
        if keep:
            continue
        begin = first.start_mark.index
        line = begin - first.start_mark.column
        stop = _line_end(text, _last_line(text, last))
        before = text[line:begin].strip()
        if before == "" or (isinstance(node, yaml.SequenceNode) and before == "-"):
            yield line, stop, ""
        else:  # the first field, after the dash of its record
            following = next((p[0] for p, k in zip(parts[i:], kept[i:], strict=True) if k), None)
            if following is None or following is not parts[min(i + 1, len(parts) - 1)][0]:
                raise RewriteError("can't remove these fields")
            following_start = following.start_mark.index
            if text[stop:following_start].strip():
                raise RewriteError("a comment would lose its place")
            yield begin, following_start, ""


def _last_line(text: str, node: Any) -> int:
    """The line on which a node's text ends, not counting comments or blank lines after it."""
    while isinstance(node, yaml.CollectionNode) and not node.flow_style and node.value:
        last = node.value[-1]
        if isinstance(last, tuple):
            if last[1].start_mark.index < last[0].start_mark.index:
                raise RewriteError("the last field of a record is an alias")
            last = last[1]
        node = last
    line: int = node.end_mark.line
    if isinstance(node, yaml.ScalarNode) and node.style in ("|", ">"):
        lines = text.split("\n")
        line -= 1 if node.end_mark.column == 0 or line >= len(lines) else 0
        while line > node.start_mark.line and not lines[line].strip():
            line -= 1
    return line


def _line_end(text: str, line: int) -> int:
    """The index just after a line, including its line break if it has one."""
    index = 0
    for _ in range(line + 1):
        found = text.find("\n", index)
        if found < 0:
            return len(text)
        index = found + 1
    return index


def _move_yaml(text: str, at: str | None, order: Sequence[int]) -> str:
    if not text.endswith("\n"):
        text += "\n"  # the last record may end up elsewhere
    root, nodes = _yaml_records(text, at)
    if root.flow_style:
        raise RewriteError("can't reorder or remove records of a YAML list written inside [ ]")
    lines = text.split("\n")
    dash = root.start_mark.column
    starts = []
    for node in nodes:
        line = node.start_mark.line
        while not (lines[line][:dash].strip() == "" and lines[line][dash : dash + 1] == "-"):
            line -= 1
        starts.append(line)
    empty = "" if order else ("[]" if at is None else " " * (dash + 2) + "[]")
    return _move(lines, starts, _last_line(text, nodes[-1]) + 1, order, empty)


def _move(
    lines: Sequence[str], starts: Sequence[int], end: int, order: Sequence[int], empty: str = ""
) -> str:
    """Reorder blocks of lines. A block owns the comment lines directly above it.

    Blocks that are not in `order` are removed. If none is left, `empty` takes their place.

    The blank lines between blocks stay where they are.
    """
    tops = []
    for start in starts:
        top = start
        while top > 0 and lines[top - 1].lstrip().startswith("#"):
            top -= 1
        tops.append(top)
    blocks = []
    for top, stop in zip(tops, [*tops[1:], end], strict=True):
        filled = stop
        while filled > top and not lines[filled - 1].strip():
            filled -= 1
        blocks.append((lines[top:filled], lines[filled:stop]))
    moved = [*lines[: tops[0]]]
    for position, index in enumerate(order):
        moved += [*blocks[index][0], *blocks[position][1]]
    if empty:
        moved.append(empty)
    return "\n".join([*moved, *lines[end:]])


# TOML


def _toml_starts(lines: Sequence[str], at: str, count: int) -> list[int]:
    header = re.compile(rf"""\s*\[\[\s*["']?{re.escape(at)}["']?\s*\]\]\s*(#.*)?$""")
    starts = [i for i, line in enumerate(lines) if header.match(line)]
    if len(starts) != count:
        raise RewriteError(f"can only rewrite TOML lists written as [[{at}]]")
    return starts


def _add_to_toml(text: str, at: str | None, additions: Additions) -> str:
    if not any(additions):
        return text
    lines = text.split("\n")
    if at is None:
        first = (i for i, v in enumerate(lines) if v.strip() and not v.lstrip().startswith("#"))
        starts = [next(first, len(lines) - 1) - 1]
    elif isinstance(tomllib.loads(text)[at], dict):
        starts = [i for i, line in enumerate(lines) if line.strip() == f"[{at}]"]
        if len(starts) != 1:
            raise RewriteError(f"can't find [{at}]")
    else:
        starts = _toml_starts(lines, at, len(additions))
    for start, new in reversed(list(zip(starts, additions, strict=True))):
        lines[start + 1 : start + 1] = [
            f"{_toml_key(k)} = {_toml(v)}" for k, v in new.items() if v is not None
        ]
    return "\n".join(lines)


def _edit_toml(text: str, at: str | None, records: Sequence[Any | None], old: Sequence[Any]) -> str:
    lines = text.split("\n")
    if at is None:
        starts = [-1]
    elif isinstance(tomllib.loads(text)[at], dict):
        starts = [i for i, line in enumerate(lines) if line.strip() == f"[{at}]"]
    else:
        starts = _toml_starts(lines, at, len(old))
    for i, before, record in reversed(list(zip(range(len(old)), old, records, strict=True))):
        if record is None:
            continue
        for name in [n for n in before if n not in record or record[n] != before[n]]:
            field = re.compile(rf"""\s*(["']?){re.escape(name)}\1\s*=""")
            stop = starts[i + 1] if i + 1 < len(starts) else len(lines)
            found = [(n, m) for n in range(starts[i] + 1, stop) if (m := field.match(lines[n]))]
            if not found:
                raise RewriteError(f"can't find {name}, which may be in a table of its own")
            start, match = found[0]
            end, comment = _toml_value_end(lines, start, name)
            new = []
            if name in record:
                left = lines[start][: match.end()]
                new = [f"{left} {_toml(record[name])}{comment}"]
            lines[start:end] = new
            starts = [s + len(new) - (end - start) if s > start else s for s in starts]
    return "\n".join(lines)


def _toml_value_end(lines: Sequence[str], start: int, name: str) -> tuple[int, str]:
    """The line after a field, and the comment behind its value."""
    for end in range(start + 1, len(lines) + 1):
        field = "\n".join(lines[start:end])
        for sign in [*re.finditer(r"[ \t]*#|$", field)]:
            comment = field[sign.start() :]
            if "\n" in comment:
                continue
            try:
                tomllib.loads(field[: sign.start()])
            except tomllib.TOMLDecodeError:
                continue
            if has_comments(Path("a.toml"), field[: sign.start()]):
                raise RewriteError(f"{name} has a comment that would be lost")
            return end, comment
    raise RewriteError(f"can't find the end of {name}")


def _move_toml(text: str, at: str | None, order: Sequence[int]) -> str:
    assert at is not None  # a file without it is a single record
    lines = text.split("\n")
    starts = _toml_starts(lines, at, len(tomllib.loads(text)[at]))
    end = len(lines)
    other = re.compile(rf"""\s*\[(?!\[?\s*["']?{re.escape(at)}["']?\s*[\].])[^\]]*\]""")
    for i in range(starts[-1] + 1, len(lines)):
        if other.match(lines[i]) and not lines[i].rstrip().endswith(","):
            end = i
            break
    while end > starts[-1] and not lines[end - 1].strip():
        end -= 1
    return _move(lines, starts, end, order, "" if order else f"{_toml_key(at)} = []")


def _toml_key(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z0-9_-]+", name) else json.dumps(name)


def _toml_fields(record: Mapping[str, Any]) -> str:
    # TOML has no empty value, so those fields are left out.
    return "".join(f"{_toml_key(k)} = {_toml(v)}\n" for k, v in record.items() if v is not None)


def _toml(value: Any) -> str:
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    value = _plain(value)
    if isinstance(value, list):
        return "[" + ", ".join(map(_toml, value)) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_toml_key(k)} = {_toml(v)}" for k, v in value.items()) + "}"
    if value is None:
        raise RewriteError("TOML can't hold an empty value inside a list or table")
    return json.dumps(value, ensure_ascii=False)


def _plain(value: Any) -> Any:
    """Dates as text, and mappings as plain dictionaries."""
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value
