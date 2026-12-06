import pytest
import click
from click.testing import CliRunner
from click.exceptions import UsageError


runner = CliRunner()


def test_explicit_groups_basic_conflict():
    @click.command(
        mutually_exclusive_groups=[['--verbose', '--quiet']]
    )
    @click.option('--verbose', '-v', is_flag=True)
    @click.option('--quiet', '-q', is_flag=True)
    def cli(verbose, quiet):
        pass

    result = runner.invoke(cli, ['--verbose', '--quiet'])
    assert result.exit_code != 0
    assert '--verbose' in result.output.lower()
    assert '--quiet' in result.output.lower()


def test_explicit_groups_no_conflict_when_one_provided():
    @click.command(
        mutually_exclusive_groups=[['--verbose', '--quiet']]
    )
    @click.option('--verbose', '-v', is_flag=True)
    @click.option('--quiet', '-q', is_flag=True)
    def cli(verbose, quiet):
        click.echo(f'v={verbose} q={quiet}')

    result = runner.invoke(cli, ['--verbose'])
    assert result.exit_code == 0
    assert 'v=True' in result.output
    assert 'q=False' in result.output


def test_option_mutually_exclusive_parameter():
    @click.command()
    @click.option('--verbose', '-v', is_flag=True, mutually_exclusive=['--quiet'])
    @click.option('--quiet', '-q', is_flag=True, mutually_exclusive=['--verbose'])
    def cli(verbose, quiet):
        pass

    result = runner.invoke(cli, ['--verbose', '--quiet'])
    assert result.exit_code != 0
    assert '--verbose' in result.output.lower()
    assert '--quiet' in result.output.lower()


def test_defaults_do_not_trigger_conflict():
    @click.command(
        mutually_exclusive_groups=[['--verbose', '--quiet']]
    )
    @click.option('--verbose', '-v', is_flag=True, default=False)
    @click.option('--quiet', '-q', is_flag=True, default=False)
    def cli(verbose, quiet):
        click.echo(f'v={verbose} q={quiet}')

    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert 'v=False' in result.output
    assert 'q=False' in result.output


def test_envvar_does_not_trigger_conflict():
    @click.command(
        mutually_exclusive_groups=[['--verbose', '--quiet']]
    )
    @click.option('--verbose', '-v', is_flag=True, envvar='VERBOSE')
    @click.option('--quiet', '-q', is_flag=True, envvar='QUIET')
    def cli(verbose, quiet):
        click.echo(f'v={verbose} q={quiet}')

    result = runner.invoke(cli, [], env={'VERBOSE': '1', 'QUIET': '1'})
    assert result.exit_code == 0
    assert 'v=True' in result.output
    assert 'q=True' in result.output


def test_construction_error_unknown_option_in_groups():
    with pytest.raises(ValueError, match="Option '--nonexistent' in mutually_exclusive_groups not found in command parameters"):
        @click.command(
            mutually_exclusive_groups=[['--verbose', '--nonexistent']]
        )
        @click.option('--verbose', '-v', is_flag=True)
        def cli(verbose):
            pass


def test_construction_error_duplicate_in_group():
    with pytest.raises(ValueError, match='appears multiple times'):
        @click.command(
            mutually_exclusive_groups=[['--verbose', '--verbose']]
        )
        @click.option('--verbose', '-v', is_flag=True)
        def cli(verbose):
            pass


def test_help_shows_mutually_exclusive_groups():
    @click.command(
        mutually_exclusive_groups=[['--verbose', '--quiet'], ['--json', '--yaml']]
    )
    @click.option('--verbose', '-v', is_flag=True)
    @click.option('--quiet', '-q', is_flag=True)
    @click.option('--json', is_flag=True)
    @click.option('--yaml', is_flag=True)
    def cli(verbose, quiet, json, yaml):
        pass

    result = runner.invoke(cli, ['--help'])
    assert result.exit_code == 0
    assert 'mutually exclusive' in result.output.lower()


def test_three_option_group_conflict():
    @click.command(
        mutually_exclusive_groups=[['--json', '--yaml', '--toml']]
    )
    @click.option('--json', is_flag=True)
    @click.option('--yaml', is_flag=True)
    @click.option('--toml', is_flag=True)
    def cli(json, yaml, toml):
        pass

    result = runner.invoke(cli, ['--json', '--yaml'])
    assert result.exit_code != 0
    assert '--json' in result.output.lower()
    assert '--yaml' in result.output.lower()


def test_short_and_long_form_same_option():
    @click.command(
        mutually_exclusive_groups=[['--verbose', '--quiet']]
    )
    @click.option('--verbose', '-v', is_flag=True)
    @click.option('--quiet', '-q', is_flag=True)
    def cli(verbose, quiet):
        pass

    result = runner.invoke(cli, ['-v', '--quiet'])
    assert result.exit_code != 0
    assert 'verbose' in result.output.lower()
    assert 'quiet' in result.output.lower()


def test_overlapping_groups():
    @click.command(
        mutually_exclusive_groups=[
            ['--verbose', '--quiet'],
            ['--verbose', '--silent'],
        ]
    )
    @click.option('--verbose', '-v', is_flag=True)
    @click.option('--quiet', '-q', is_flag=True)
    @click.option('--silent', '-s', is_flag=True)
    def cli(verbose, quiet, silent):
        pass

    result = runner.invoke(cli, ['--quiet', '--silent'])
    assert result.exit_code == 0
    result = runner.invoke(cli, ['--verbose', '--quiet'])
    assert result.exit_code != 0
    result = runner.invoke(cli, ['--verbose', '--silent'])
    assert result.exit_code != 0


def test_repeated_same_option_no_conflict():
    @click.command(
        mutually_exclusive_groups=[['--verbose', '--quiet']]
    )
    @click.option('--verbose', '-v', is_flag=True)
    @click.option('--quiet', '-q', is_flag=True)
    def cli(verbose, quiet):
        pass

    result = runner.invoke(cli, ['--verbose', '--verbose'])
    assert result.exit_code == 0


def test_option_mutually_exclusive_unknown_option():
    with pytest.raises(ValueError, match="Option '--nonexistent' in mutually_exclusive not found in command parameters"):
        @click.command()
        @click.option('--verbose', '-v', is_flag=True, mutually_exclusive=['--nonexistent'])
        def cli(verbose):
            pass
