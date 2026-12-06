# Mutually Exclusive Option Groups

## Overview

Add support for declaring mutually exclusive option groups in Click. This allows CLI authors to specify that certain options cannot be used together, with automatic validation at parse time and clear help output.

## Public API Changes

### 1. `Option.mutually_exclusive` parameter

Add a new parameter to the `Option` class constructor:

```python
class Option(Parameter):
    def __init__(
        self,
        *args,
        mutually_exclusive: list[str] | None = None,
        **kwargs
    ):
        ...
```

- **Type**: `list[str] | None`
- **Default**: `None`
- **Description**: A list of option names (as declared in the option's `opts` parameter, e.g., `['--verbose', '-v']`) that this option is mutually exclusive with. If any of those options are provided on the command line alongside this option, a `UsageError` is raised.
- **Validation**: At command construction time, verify that all referenced option names exist on the same command. Raise `ValueError` if any referenced option is not found.

### 2. `Command.mutually_exclusive_groups` parameter

Add a new parameter to the `Command` class constructor (and by inheritance to `Group`, `MultiCommand`, etc.):

```python
class Command:
    def __init__(
        self,
        *args,
        mutually_exclusive_groups: list[list[str]] | None = None,
        **kwargs
    ):
        ...
```

- **Type**: `list[list[str]] | None`
- **Default**: `None`
- **Description**: A list of mutually exclusive groups. Each group is a list of option names (as declared in their respective `Option.opts`). At most one option from each group may be provided on the command line.
- **Validation**: At command construction time:
  - Verify all referenced option names exist on the command. Raise `ValueError` if any are not found.
  - Verify no option name appears more than once within a single group. Raise `ValueError` if duplicates exist.

## Behavioral Specification

### Parse-Time Validation

- After all options are parsed but before any callbacks are invoked, check each mutually exclusive group.
- For each group, count how many options from that group were **explicitly provided on the command line** (i.e., `ParameterSource.COMMANDLINE`).
- If count > 1 for any group, raise `click.UsageError` with a descriptive message.
- **Only explicit command-line presence counts**. Values from:
  - Default parameter values (`Parameter.default`)
  - `Context.default_map`
  - Environment variables (`Parameter.envvar`)
  - Prompts
  ... do **not** trigger mutual exclusivity conflicts.

### Option Name Matching

- Option names in `mutually_exclusive` and `mutually_exclusive_groups` must match the strings in `Option.opts` (e.g., `['--verbose', '-v']`).
- Both short (`-v`) and long (`--verbose`) forms are valid references to the same option.
- If `Context.token_normalize_func` is set, option names are normalized using that function before comparison (consistent with how the parser matches options).

### Implicit Groups from `Option.mutually_exclusive`

- When `Option.mutually_exclusive` is set, it creates an implicit mutually exclusive group containing:
  - The option itself
  - All options named in the `mutually_exclusive` list
- Multiple options declaring the same peers should be consistent (e.g., if `--verbose` declares `--quiet` as exclusive, `--quiet` should declare `--verbose`). Inconsistent declarations are not validated at construction time but may produce confusing behavior; documentation should recommend symmetry.

### Explicit Groups from `Command.mutually_exclusive_groups`

- Each inner list defines a distinct mutually exclusive group.
- An option may appear in multiple groups (overlapping membership). Providing that option counts toward the limit for all groups it belongs to.

### Help Output

- When `--help` is invoked, the help formatter must display mutual exclusivity information in the options listing.
- For each mutually exclusive group (both implicit and explicit), show a line or annotation indicating which options cannot be combined.
- Example format:
  ```
  Options:
    --verbose / -v      Enable verbose output
    --quiet / -q        Suppress output
    --json              Output as JSON
    --yaml              Output as YAML

  Mutually exclusive groups:
    --verbose, --quiet
    --json, --yaml
  ```
- Hidden options (`Option.hidden = True`) still participate in validation but may be omitted from help output per existing behavior.

## Error Handling

| Scenario | Error Type | When Raised |
|---|---|---|
| `Option.mutually_exclusive` references unknown option | `ValueError` | Command construction |
| `Command.mutually_exclusive_groups` references unknown option | `ValueError` | Command construction |
| Duplicate option name in a single `mutually_exclusive_groups` entry | `ValueError` | Command construction |
| Multiple options from same group provided on CLI | `click.UsageError` | Parse time (before callbacks) |

- `UsageError` messages must clearly identify the conflicting options.
- Example: `"Option '--verbose' cannot be used with option '--quiet'."`
- Example for 3+ options: `"Options '--json', '--yaml', '--toml' are mutually exclusive."`

## Edge Cases

1. **Different names for same option**: `--foo` and `-f` refer to the same option. Providing either counts as providing that option.
2. **Required options in groups**: If a required option is in a mutually exclusive group, the user must provide exactly one option from that group (unless another option in the group is provided).
3. **Defaults don't count**: Default values from any source other than `COMMANDLINE` do not trigger conflicts.
4. **Overlapping groups**: An option in multiple groups excludes peers in all those groups.
5. **Token normalization**: Respects `ctx.token_normalize_func` for option name matching.
6. **Hidden options**: Still validated, may be hidden from help.
7. **Repeated same option**: `--verbose --verbose` does not conflict with itself; only distinct options in the group conflict.
8. **Options added dynamically**: Validation uses the final `Command.params` at parse time.

## Backward Compatibility

- Fully backward compatible. New parameters default to `None`.
- No changes to existing behavior for commands not using these parameters.
- No deprecations.

## Implementation Scope

- Modify `Option.__init__` in `src/click/core.py` to accept and store `mutually_exclusive`.
- Modify `Command.__init__` in `src/click/core.py` to accept, validate, and store `mutually_exclusive_groups`.
- Modify the parsing logic in `src/click/parser.py` (likely in `_OptionParser.parse` or a new validation step) to check mutual exclusivity after parsing options.
- Modify help formatting in `src/click/core.py` (likely `Command.format_options` or `HelpFormatter`) to display mutual exclusivity groups.
- Ensure `ParameterSource.COMMANDLINE` is used to detect explicit CLI presence.

## Example Usage

```python
import click

@click.command(
    mutually_exclusive_groups=[
        ['--verbose', '--quiet'],
        ['--json', '--yaml', '--toml'],
    ]
)
@click.option('--verbose', '-v', is_flag=True, help='Enable verbose output')
@click.option('--quiet', '-q', is_flag=True, help='Suppress output')
@click.option('--json', is_flag=True, help='Output as JSON')
@click.option('--yaml', is_flag=True, help='Output as YAML')
@click.option('--toml', is_flag=True, help='Output as TOML')
def cli(verbose, quiet, json, yaml, toml):
    pass

# Or using Option.mutually_exclusive:
@click.command()
@click.option('--verbose', '-v', is_flag=True, mutually_exclusive=['--quiet'])
@click.option('--quiet', '-q', is_flag=True, mutually_exclusive=['--verbose'])
def cli2(verbose, quiet):
    pass
```
