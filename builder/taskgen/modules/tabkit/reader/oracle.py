"""CSV-like text reader (unit: reader)."""
from dataclasses import dataclass, field


class ReadError(ValueError):
    def __init__(self, line: int):
        super().__init__(f"malformed record starting at line {line}")
        self.line = line


@dataclass
class Table:
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)

    def records(self) -> list:
        return [dict(zip(self.columns, row)) for row in self.rows]

    def column(self, name: str) -> list:
        if name not in self.columns:
            raise KeyError(name)
        index = self.columns.index(name)
        return [row[index] for row in self.rows]

    def __len__(self) -> int:
        return len(self.rows)


def _end_of_line(text: str, i: int) -> int:
    if text[i] == "\r" and i + 1 < len(text) and text[i + 1] == "\n":
        return i + 2
    return i + 1


def _parse_records(text: str, delimiter: str) -> list:
    records = []
    n = len(text)
    i = 0
    line = 1
    while i < n:
        start_line = line
        if text[i] in "\r\n":
            i = _end_of_line(text, i)
            line += 1
            continue
        if text[i] == "#":
            while i < n and text[i] not in "\r\n":
                i += 1
            if i < n:
                i = _end_of_line(text, i)
                line += 1
            continue
        fields = []
        while True:
            if i < n and text[i] == '"':
                i += 1
                buf = []
                while True:
                    if i >= n:
                        raise ReadError(start_line)
                    ch = text[i]
                    if ch == '"':
                        if i + 1 < n and text[i + 1] == '"':
                            buf.append('"')
                            i += 2
                            continue
                        i += 1
                        break
                    if ch in "\r\n":
                        j = _end_of_line(text, i)
                        buf.append(text[i:j])
                        i = j
                        line += 1
                        continue
                    buf.append(ch)
                    i += 1
                fields.append("".join(buf))
                if i < n and text[i] != delimiter and text[i] not in "\r\n":
                    raise ReadError(start_line)
            else:
                start = i
                while i < n and text[i] != delimiter and text[i] not in "\r\n":
                    i += 1
                value = text[start:i]
                fields.append(value if value else None)
            if i < n and text[i] == delimiter:
                i += 1
                continue
            break
        if i < n:
            i = _end_of_line(text, i)
            line += 1
        records.append((start_line, fields))
    return records


def _header_names(header: list) -> list:
    seen = {}
    names = []
    for position, raw in enumerate(header, start=1):
        name = (raw or "").strip() or f"col{position}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        names.append(name)
    return names


def read_table(text: str, delimiter: str = ",") -> Table:
    if text.startswith("\ufeff"):
        text = text[1:]
    records = _parse_records(text, delimiter)
    if not records:
        return Table([], [])
    columns = _header_names(records[0][1])
    rows = []
    for line, fields in records[1:]:
        if len(fields) > len(columns):
            raise ReadError(line)
        padding = [None] * (len(columns) - len(fields))
        rows.append(fields + padding)
    return Table(columns, rows)
