import pytest
import click
from click import Context, ParameterSource
from click.testing import CliRunner


def test_default_map_accepts_list_of_mappings_and_callables():
    """Context.default_map setter accepts list of mappings and zero-arg callables."""
    ctx = Context(click.Command('test'))
    calls = []
    def layer1():
        calls.append('layer1')
        return {'a': 1}
    def layer2():
        calls.append('layer2')
        return {'b': 2}
    ctx.default_map = [{'x': 10}, layer1, {'y': 20}, layer2]
    assert ctx.default_map == [{'x': 10}, layer1, {'y': 20}, layer2]
    # callables invoked on lookup
    assert ctx.lookup_default('a') == 1
    assert ctx.lookup_default('b') == 2
    assert calls == ['layer1', 'layer1', 'layer2']


def test_default_map_single_dict_wrapped_in_list():
    """Single dict input is normalized to single-element list (backward compat)."""
    ctx = Context(click.Command('test'))
    ctx.default_map = {'foo': 'bar'}
    assert ctx.default_map == [{'foo': 'bar'}]
    assert ctx.lookup_default('foo') == 'bar'


def test_default_map_none_becomes_empty_list():
    """None input becomes empty list."""
    ctx = Context(click.Command('test'))
    ctx.default_map = None
    assert ctx.default_map == []
    assert ctx.lookup_default('anything') is None


def test_default_map_rejects_invalid_element_type():
    """TypeError raised for non-mapping, non-callable elements."""
    ctx = Context(click.Command('test'))
    with pytest.raises(TypeError):
        ctx.default_map = 123
    with pytest.raises(TypeError):
        ctx.default_map = ['not a mapping']
    with pytest.raises(TypeError):
        ctx.default_map = [123]
    with pytest.raises(TypeError):
        ctx.default_map = [lambda x: {}]  # callable with argument


def test_default_map_rejects_callable_with_arguments():
    """TypeError raised for callables requiring arguments."""
    ctx = Context(click.Command('test'))
    def needs_arg(x):
        return {}
    with pytest.raises(TypeError):
        ctx.default_map = [needs_arg]


def test_lookup_default_precedence_first_layer_wins():
    """First layer containing key wins; later layers not consulted."""
    ctx = Context(click.Command('test'))
    ctx.default_map = [{'key': 'first'}, {'key': 'second'}]
    assert ctx.lookup_default('key') == 'first'


def test_lookup_default_with_layer_index():
    """lookup_default(layer_index=N) consults only that layer."""
    ctx = Context(click.Command('test'))
    ctx.default_map = [{'a': 1}, {'b': 2}, {'c': 3}]
    assert ctx.lookup_default('a', layer_index=0) == 1
    assert ctx.lookup_default('b', layer_index=1) == 2
    assert ctx.lookup_default('c', layer_index=2) == 3
    assert ctx.lookup_default('a', layer_index=1) is None
    assert ctx.lookup_default('z', layer_index=0) is None


def test_lookup_default_negative_layer_index():
    """Negative layer_index supported (e.g., -1 for last)."""
    ctx = Context(click.Command('test'))
    ctx.default_map = [{'a': 1}, {'b': 2}, {'c': 3}]
    assert ctx.lookup_default('c', layer_index=-1) == 3
    assert ctx.lookup_default('b', layer_index=-2) == 2
    assert ctx.lookup_default('a', layer_index=-3) == 1
    assert ctx.lookup_default('x', layer_index=-1) is None


def test_lookup_default_layer_index_out_of_range_returns_none():
    """Out-of-range layer_index returns None (no exception)."""
    ctx = Context(click.Command('test'))
    ctx.default_map = [{'a': 1}]
    assert ctx.lookup_default('a', layer_index=5) is None
    assert ctx.lookup_default('a', layer_index=-5) is None


def test_lookup_default_callable_invoked_per_lookup_no_caching():
    """Callable layers invoked on every lookup; mutations reflected."""
    ctx = Context(click.Command('test'))
    counter = {'n': 0}
    def layer():
        counter['n'] += 1
        return {'val': counter['n']}
    ctx.default_map = [layer]
    assert ctx.lookup_default('val') == 1
    assert ctx.lookup_default('val') == 2
    assert ctx.lookup_default('val') == 3


def test_lookup_default_callable_exception_propagates():
    """Exceptions from callable layers propagate out of lookup_default."""
    ctx = Context(click.Command('test'))
    def bad_layer():
        raise ValueError('boom')
    ctx.default_map = [bad_layer]
    with pytest.raises(ValueError, match='boom'):
        ctx.lookup_default('anything')


def test_parameter_resolution_uses_layered_default_map():
    """Parameter resolution uses layered default_map (first layer wins)."""
    @click.command()
    @click.option('--opt', default='param_default')
    def cli(opt):
        click.echo(opt)
    runner = CliRunner()
    # Layered default_map: first layer provides 'opt'
    result = runner.invoke(cli, [], default_map=[{'opt': 'from_default_map'}, {'opt': 'ignored'}])
    assert result.exit_code == 0
    assert result.output.strip() == 'from_default_map'


def test_parameter_source_default_map_tracked():
    """ParameterSource.DEFAULT_MAP returned when value from default_map."""
    @click.command()
    @click.option('--opt')
    def cli(opt):
        ctx = click.get_current_context()
        source = ctx.get_parameter_source('opt')
        click.echo(f'{source!r}')
    runner = CliRunner()
    result = runner.invoke(cli, [], default_map=[{'opt': 'value'}])
    assert result.exit_code == 0
    assert 'DEFAULT_MAP' in result.output


def test_mutable_mapping_changes_reflected():
    """Mutations to mapping layers reflected on subsequent lookups."""
    ctx = Context(click.Command('test'))
    layer = {'key': 'original'}
    ctx.default_map = [layer]
    assert ctx.lookup_default('key') == 'original'
    layer['key'] = 'mutated'
    assert ctx.lookup_default('key') == 'mutated'


def test_callable_layer_exception_during_parameter_resolution():
    """Exceptions from callable layers propagate during parameter resolution."""
    @click.command()
    @click.option('--opt')
    def cli(opt):
        click.echo(opt)
    runner = CliRunner()
    def bad_layer():
        raise ValueError('boom')
    result = runner.invoke(cli, [], default_map=[bad_layer])
    assert result.exit_code != 0
    assert isinstance(result.exception, ValueError) and 'boom' in str(result.exception)


def test_default_map_getter_returns_internal_list():
    """Getter returns the internal list; mutating it affects internal state."""
    ctx = Context(click.Command('test'))
    ctx.default_map = [{'a': 1}]
    returned_list = ctx.default_map
    returned_list.append({'b': 2})
    assert ctx.lookup_default('b') == 2
    assert len(ctx.default_map) == 2


def test_lookup_default_callable_value_in_layer():
    ctx = Context(click.Command('test'))
    ctx.default_map = [{'v': lambda: 'ok'}]
    assert ctx.lookup_default('v') == 'ok'
