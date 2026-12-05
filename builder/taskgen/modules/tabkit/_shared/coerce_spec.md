`coerce_value(raw: str | None)` converts one cell. `None` gives `None`. Otherwise, let `s = raw.strip()` and apply the first matching rule:
1. **null**: `s.lower()` is one of `""`, `"na"`, `"n/a"`, `"null"`, `"none"`, `"-"` → `None`.
2. **bool**: `s.lower()` is `true`/`yes` → `True`; `false`/`no` → `False`. (Nothing else is a bool; not `1`, `0`, `y`, `n`.)
3. **int**: optional sign, then either plain digits or digits with comma thousands separators (`1,234,567`: a group of 1-3 digits followed by groups of exactly 3) → `int` with commas removed. Exception: if the digits (sign and commas removed) have length > 1 and start with `0` (e.g. `007`, `0123`), the value is an identifier: return `s` unchanged.
4. **float**: optional sign, then a decimal number (`1.5`, `1.`, `.5`, `12`, or comma-grouped `1,234.5`), with an optional exponent (`e`/`E`, optional sign, digits) → `float` with commas removed. A **percent**, i.e. such a number immediately followed by `%`, gives the number divided by 100 as a `float` (`12.5%` → `0.125`).
5. **date**: `YYYY-MM-DD` or `MM/DD/YYYY` (exactly 4/2/2 digits) → `datetime.date`. If the date does not exist in the calendar (e.g. `2023-02-30`), return `s` unchanged.
6. Otherwise return `s` (the stripped string).

`infer_type(values: list) -> str` takes already-coerced values and ignores `None`s: no values → `"empty"`; all bool → `"bool"`; otherwise, if any value is a bool → `"str"`; all int → `"int"`; all int or float → `"float"`; all `date` → `"date"`; anything else → `"str"`.

**Coercing a column** (used below): coerce each cell, infer the column type from the results, then: in a `"float"` column every int becomes a float; in a `"str"` column every non-`None` value is replaced by its original cell text stripped of surrounding whitespace (so `007`, `12` and `x` in one column stay the strings `"007"`, `"12"`, `"x"`); nulls stay `None`. Other column types keep the coerced values.
