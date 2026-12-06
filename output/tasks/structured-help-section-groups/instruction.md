# Structured Help Sections with Grouping and Sorting

## Overview
Add support for named, ordered option groups in help output with optional sorting and deprecation badges. This enables complex CLIs to organize options into logical sections (e.g., "Output Options", "Network Options") with headers, improving discoverability without changing parsing behavior.

## Public API Changes

### 1. HelpFormatter.section_group()
```python
def section_group(
    self,
    name: str,
    *,
    sort: bool = True,
    deprecated: bool = False
) -> AbstractContextManager[None]:
    ...
```
- **name**: Display name of the section group (e.g., "Output Options").
- **sort**: If True (default), sort options alphabetically within this section. If False, preserve declaration order.
- **deprecated**: If True, append a deprecation badge (e.g., "(DEPRECATED)") to the section header.
- Returns a context manager. On `__enter__`, writes the section header. On `__exit__`, closes the section.
- Within the context, calls to `write_dl()` render options for this group only.
- Raises `RuntimeError` if called nested or outside an active help formatting flow.

### 2. Option.help_group
- New parameter on `Option.__init__`: `help_group: str | None = None`.
- Assigns the option to a named help section group.
- Options with `help_group=None` (default) fall back to the default "Options" section.
- Raises `ValueError` at construction if not a string or None.

### 3. Command.help_section_order
- New attribute on `Command`: `help_section_order: list[str] | None = None`.
- Explicit ordering of section group names. Groups listed appear in this order.
- Groups not listed appear after listed groups in declaration order (order of first option encountered with that group).
- The default "Options" section (for ungrouped options) appears last unless explicitly positioned in this list.
- Raises `ValueError` at construction if not a list of strings or None.

## Behavioral Rules
1. **Section Rendering**: When `format_help()` runs, it collects all options, groups them by `help_group`, and renders each group as a section using `section_group()`.
2. **Section Ordering**: Sections are ordered by `Command.help_section_order` if provided; otherwise by declaration order (first appearance of each group name). The default "Options" section is last unless positioned.
3. **Sorting Within Sections**: If `section_group(sort=True)` (default), options within that section are sorted alphabetically by option name (long form preferred). If `sort=False`, declaration order is preserved.
4. **Deprecation Badge**: If `section_group(deprecated=True)`, the section header shows a badge: `"Section Name (DEPRECATED):"`.
5. **Default Section**: Options without `help_group` are collected into a default section named "Options". This section is created automatically and uses `sort=True` by default.
6. **Duplicate Groups**: Multiple options with the same `help_group` merge into a single section.
7. **Empty Sections**: Sections with no options do not render.
8. **Context Manager Protocol**: `section_group()` must be used as a context manager. The header is written on entry; the section is finalized on exit. Nested usage raises `RuntimeError`.

## Error Handling
- `ValueError` at `Option` construction if `help_group` is not `str | None`.
- `ValueError` at `Command` construction if `help_section_order` is not `list[str] | None`.
- `RuntimeError` if `section_group()` is called nested or without an active `HelpFormatter` buffer (i.e., outside `format_help()` flow).
- `click.UsageError` is not raised by this feature; parsing is unaffected.

## Edge Cases
- **Custom `format_help()` overrides**: Existing overrides continue to work. They can opt-in to using `section_group()` by calling it within their implementation.
- **help_section_order references unknown groups**: Silently ignored.
- **All options grouped**: Default "Options" section is empty and does not render.
- **No options at all**: No sections render; help output shows only usage and command help text.
- **ANSI styling in headers**: Section headers respect existing `HelpFormatter` styling conventions.

## Backward Compatibility
All existing behavior is preserved:
- Options without `help_group` render in the default "Options" section.
- Commands without `help_section_order` use declaration order.
- Existing `format_help()` overrides are unaffected; `section_group()` is additive and optional.
- No changes to parsing, parameter handling, or command invocation.

## Target Files
- `src/click/formatting.py`: Add `section_group()` method to `HelpFormatter`.
- `src/click/core.py`: Add `help_group` parameter to `Option.__init__`; add `help_section_order` attribute to `Command`; modify `Command.format_help()` to use section grouping logic.

## Implementation Scope
~50-150 lines across the two files. Focus on the public APIs specified above. Do not modify internal helper names or add unrequested functionality.
