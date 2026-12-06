import click
from click.testing import CliRunner


def test_before_invoke_called_before_subcommand():
    """before_invoke fires before the resolved subcommand's invoke()."""
    events = []

    class HookedGroup(click.Group):
        def before_invoke(self, ctx):
            events.append(('before_invoke', ctx.invoked_subcommand))

    @click.group(cls=HookedGroup)
    def cli():
        pass

    @cli.command()
    def sub():
        events.append(('subcommand',))
        return 'sub-result'

    runner = CliRunner()
    result = runner.invoke(cli, ['sub'], standalone_mode=False)

    assert result.exit_code == 0
    assert events == [('before_invoke', 'sub'), ('subcommand',)]


def test_after_invoke_called_after_subcommand_and_returns_value():
    """after_invoke fires after subcommand invoke and its return value becomes Group.invoke()'s return value."""
    events = []

    class HookedGroup(click.Group):
        def after_invoke(self, ctx, return_value):
            events.append(('after_invoke', return_value))
            return f'wrapped-{return_value}'

    @click.group(cls=HookedGroup)
    def cli():
        pass

    @cli.command()
    def sub():
        events.append(('subcommand',))
        return 'sub-result'

    runner = CliRunner()
    result = runner.invoke(cli, ['sub'], standalone_mode=False)

    assert result.exit_code == 0
    assert events == [('subcommand',), ('after_invoke', 'sub-result')]
    assert result.return_value == 'wrapped-sub-result'


def test_on_error_handles_exception_and_returns_value():
    """on_error catches exception from subcommand, returns a value that becomes Group.invoke()'s return value."""
    events = []

    class HookedGroup(click.Group):
        def on_error(self, ctx, exception):
            events.append(('on_error', type(exception).__name__))
            return 'handled'

    @click.group(cls=HookedGroup)
    def cli():
        pass

    @cli.command()
    def sub():
        events.append(('subcommand',))
        raise ValueError('boom')

    runner = CliRunner()
    result = runner.invoke(cli, ['sub'], standalone_mode=False)

    assert result.exit_code == 0
    assert events == [('subcommand',), ('on_error', 'ValueError')]
    assert result.return_value == 'handled'


def test_hook_execution_order_nested_groups():
    """Hooks fire in correct order for nested groups: before_invoke outer->inner, after_invoke inner->outer."""
    events = []

    class OuterGroup(click.Group):
        def before_invoke(self, ctx):
            events.append(('outer_before',))
        def after_invoke(self, ctx, return_value):
            events.append(('outer_after', return_value))
            return return_value

    class InnerGroup(click.Group):
        def before_invoke(self, ctx):
            events.append(('inner_before',))
        def after_invoke(self, ctx, return_value):
            events.append(('inner_after', return_value))
            return return_value

    @click.group(cls=OuterGroup)
    def outer():
        pass

    @outer.group(cls=InnerGroup)
    def inner():
        pass

    @inner.command()
    def sub():
        events.append(('subcommand',))
        return 'result'

    runner = CliRunner()
    result = runner.invoke(outer, ['inner', 'sub'], standalone_mode=False)

    assert result.exit_code == 0
    assert events == [
        ('outer_before',),
        ('inner_before',),
        ('subcommand',),
        ('inner_after', 'result'),
        ('outer_after', 'result'),
    ]
    assert result.return_value == 'result'


def test_before_invoke_exception_skips_subcommand_and_propagates():
    """Exception from before_invoke skips subcommand invocation and propagates to caller/parent on_error."""
    events = []

    class HookedGroup(click.Group):
        def before_invoke(self, ctx):
            events.append(('before_invoke',))
            raise RuntimeError('stop')

    @click.group(cls=HookedGroup)
    def cli():
        pass

    @cli.command()
    def sub():
        events.append(('subcommand',))
        return 'result'

    runner = CliRunner()
    result = runner.invoke(cli, ['sub'], standalone_mode=False)

    assert result.exit_code != 0
    assert events == [('before_invoke',)]
    assert isinstance(result.exception, RuntimeError)
    assert str(result.exception) == 'stop'


def test_on_error_receives_click_abort_and_exit():
    """on_error receives click.Abort from Context.abort() and click.Exit from Context.exit()."""
    events = []

    class HookedGroup(click.Group):
        def on_error(self, ctx, exception):
            events.append(('on_error', type(exception).__name__))
            return 'handled-abort'

    @click.group(cls=HookedGroup)
    def cli():
        pass

    @cli.command()
    @click.pass_context
    def sub_abort(ctx):
        ctx.abort()

    @cli.command()
    @click.pass_context
    def sub_exit(ctx):
        ctx.exit(42)

    runner = CliRunner()
    result1 = runner.invoke(cli, ['sub-abort'], standalone_mode=False)
    assert result1.exit_code == 0
    assert events == [('on_error', 'Abort')]
    assert result1.return_value == 'handled-abort'

    events.clear()
    result2 = runner.invoke(cli, ['sub-exit'], standalone_mode=False)
    assert result2.exit_code == 0
    assert events == [('on_error', 'Exit')]
    assert result2.return_value == 'handled-abort'
