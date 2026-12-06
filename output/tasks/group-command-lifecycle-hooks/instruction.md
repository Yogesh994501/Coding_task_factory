# Group Command Lifecycle Hooks

## Overview
Add three optional lifecycle hook methods to `click.Group` that fire around subcommand invocation:

- `before_invoke(ctx)` — called before the resolved subcommand's `invoke()`
- `after_invoke(ctx, return_value)` — called after subcommand `invoke()` returns; its return value becomes `Group.invoke()`'s return value
- `on_error(ctx, exception)` — called when an exception bubbles out of subcommand invocation; if it returns a value (does not re-raise), that value becomes `Group.invoke()`'s return value

## Public API

### `Group.before_invoke(ctx: Context) -> None`

Called immediately before the resolved subcommand's `invoke()` with the same `Context`.

- **Default implementation**: no-op (returns `None`)
- **Parameters**: `ctx` — the current invocation context for the group
- **Behavior**: If overridden and raises an exception, subcommand invocation is skipped and the exception propagates to the caller of `Group.invoke()` (or to parent group's `on_error`).

### `Group.after_invoke(ctx: Context, return_value: t.Any) -> t.Any`

Called after the subcommand's `invoke()` returns (normally or via exception handled by `on_error`).

- **Default implementation**: returns `return_value` unchanged
- **Parameters**:
  - `ctx` — the current invocation context for the group
  - `return_value` — the return value from the subcommand's `invoke()` (or `None` if no return value, or the value returned by `on_error` if an exception was handled)
- **Return value**: becomes the `Group.invoke()` return value
- **Behavior**: If overridden and raises an exception, it propagates to the caller of `Group.invoke()` (or to parent group's `on_error`), replacing the subcommand's return value.

### `Group.on_error(ctx: Context, exception: BaseException) -> t.Any`

Called when any exception bubbles out of subcommand invocation (including from `before_invoke`, the subcommand itself, or `after_invoke`).

- **Default implementation**: re-raises the exception
- **Parameters**:
  - `ctx` — the current invocation context for the group
  - `exception` — the exception that bubbled out
- **Return value**: if a value is returned (not re-raised), that value becomes the `Group.invoke()` return value and the exception is considered handled
- **Behavior**: Receives all exceptions including `click.Abort` and `click.Exit` raised by `Context.abort()`/`Context.exit()`, unless caught higher up.

## Behavioral Rules

1. **Hook execution order for nested groups**:
   - `before_invoke`: outermost group → innermost group
   - Subcommand `invoke()` executes
   - `after_invoke` / `on_error`: innermost group → outermost group

2. **Inheritance**: Hooks defined on a parent `Group` are inherited by child `Group` subclasses unless overridden (standard Python method inheritance).

3. **Chained commands** (`Group.chain=True`): Hooks fire once per subcommand in the chain, in order.

4. **Return value propagation**:
   - If `after_invoke` is not overridden, `Group.invoke()` returns the subcommand's return value (or `on_error`'s return value if an exception was handled).
   - If `after_invoke` is overridden, `Group.invoke()` returns `after_invoke`'s return value.

5. **Exception propagation**:
   - Exceptions from `before_invoke` skip subcommand invocation and propagate to caller/parent `on_error`.
   - Exceptions from subcommand `invoke()` go to `on_error`.
   - Exceptions from `after_invoke` propagate to caller/parent `on_error`.
   - If `on_error` returns a value, exception is handled and `after_invoke` receives that value.
   - If `on_error` re-raises, exception propagates to caller/parent `on_error`.

## Edge Cases

- `Context.abort()` raises `click.Abort`; `Context.exit()` raises `click.Exit`. Both are received by `on_error` unless caught higher up.
- If a subcommand is not found (`NoSuchCommand`), the exception is raised before `before_invoke` is called (existing behavior preserved).
- Hooks are called with the same `Context` instance used for subcommand invocation.
- Default no-op implementations ensure zero behavior change for existing code.

## Backward Compatibility

Fully backward compatible. Three new optional methods added to `Group` with default no-op implementations. Existing code that does not override these methods behaves identically. No changes to existing public APIs, signatures, or behavior.

## Implementation Scope

Modify `src/click/core.py`:
- Add three methods to `Group` class with signatures and default implementations as specified.
- Modify `Group.invoke()` to call hooks at the appropriate points with correct exception handling and return value propagation.

Modify `src/click/decorators.py`:
- No changes required (decorators create `Group` instances; hooks are methods on the class).

No new public exports, no CLI flag changes, no configuration changes.
