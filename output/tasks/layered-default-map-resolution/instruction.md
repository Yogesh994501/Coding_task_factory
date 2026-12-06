# Layered Default Map with Callable Resolution

## Overview
Extend `Context.default_map` to accept a **list of mappings and/or zero-argument callables** that are resolved in precedence order (first layer wins). Add a new method `Context.lookup_default(name, layer_index=None)` for explicit layered lookup. Track which layer provided a value for `ParameterSource.DEFAULT_MAP`.

## Public API Changes

### `Context.default_map` (property)

**Type:** `list[Mapping[str, Any] | Callable[[], Mapping[str, Any]]] | Mapping[str, Any] | None`

**Setter behavior:**
- `None` → store empty list `[]`
- Single `Mapping` (not a list) → wrap in single-element list `[mapping]`
- `list` → store as-is; each element must be a `Mapping` or a zero-argument `Callable` returning a `Mapping`
- Any other type → raise `TypeError`
- Callable with non-zero arguments (per `inspect.signature`) → raise `TypeError`

**Getter behavior:** Returns the internal list (may be empty).

### `Context.lookup_default(name, layer_index=None)`

**Signature:** `def lookup_default(self, name: str, layer_index: int | None = None) -> Any`

**Behavior:**
- If `layer_index is None`: iterate layers in order (index 0 first). For each layer:
  - If callable, invoke it (no arguments) to get a mapping.
  - If the mapping contains `name`, return the value immediately.
  - If no layer contains `name`, return `None`.
- If `layer_index` is an integer (supports negative indexing):
  - If index out of range, return `None`.
  - Get the layer at that index; if callable, invoke it.
  - Return `mapping.get(name)` (or `None` if missing).
- Exceptions raised by callables propagate out.

## Parameter Source Tracking

- When a parameter value is resolved from `default_map`, `Context.get_parameter_source(param_name)` returns `ParameterSource.DEFAULT_MAP`.
- Internally, the layer index that provided the value is recorded (not exposed via public API).

## Resolution Precedence

The overall parameter value resolution order (highest to lowest precedence):
1. Command line argument
2. Environment variable (`auto_envvar_prefix`)
3. **Layered `default_map` (first layer wins)**
4. Parameter's own `default`
5. Prompt

Environment variables **overlay** all `default_map` layers.

## Error Handling

- `TypeError` at `default_map` setter for invalid element types or callable signatures.
- Callable exceptions propagate from `lookup_default` and from parameter resolution during invocation.
- `layer_index` out of range in `lookup_default` returns `None` (no exception).

## Edge Cases

- **Mutable mappings**: Changes to a mapping layer are reflected on subsequent lookups (layers are not copied).
- **Callable layers**: Invoked on every lookup (no caching).
- **Empty list**: Behaves like `None` (no defaults).
- **Negative `layer_index`**: Supported (e.g., `-1` for last layer).
- **Single dict input**: Normalized to single-element list, preserving backward compatibility.

## Backward Compatibility

- Existing code passing a single `dict` to `Context.default_map` works unchanged.
- Existing code reading `Context.default_map` now receives a `list` (previously `dict` or `None`). Mutating the returned list affects internal state.
- `Context.lookup_default` is new; no existing code calls it.
- `ParameterSource.DEFAULT_MAP` enum value unchanged; internal tracking adds layer index.

## Implementation Scope

Modify `src/click/core.py`:
- `Context.__init__`: initialize `_default_map` as empty list.
- `Context.default_map` property setter/getter with normalization and validation.
- `Context.lookup_default` method.
- Update parameter resolution logic to use `lookup_default` and track layer index for `ParameterSource.DEFAULT_MAP`.

No changes to `src/click/globals.py` required.

## Constraints

- Do not change `ParameterSource` enum.
- Do not add public API for layer index retrieval.
- Preserve all existing behavior for single-dict `default_map`.
- No implementation hints beyond what is specified above.
