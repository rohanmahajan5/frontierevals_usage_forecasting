@include report_spec.md

`build_report(result: CleanResult) -> str` (where `CleanResult` is `tabkit.clean.CleanResult`): coerces `result.table` with `tabkit.coerce.coerce_table`, and reports the resulting columns, types and rows; the counts come from `result`.
