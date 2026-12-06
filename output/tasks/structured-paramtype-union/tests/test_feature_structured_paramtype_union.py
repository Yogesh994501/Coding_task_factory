import pytest
import click
from click.testing import CliRunner
from click.types import UnionParamType, ParamType
from click.exceptions import BadParameter


class MockParamType(ParamType):
    """A mock ParamType that can be configured to succeed or fail."""
    def __init__(self, name: str, should_succeed: bool = True, error_msg: str = "mock error"):
        self.name = name
        self.should_succeed = should_succeed
        self.error_msg = error_msg
    
    def convert(self, value, param, ctx):
        if self.should_succeed:
            return f"{self.name}:{value}"
        raise BadParameter(self.error_msg)


def test_union_param_type_construction_valid():
    """Test UnionParamType construction with valid param_types."""
    ptype1 = MockParamType("INT")
    ptype2 = MockParamType("STR")
    union = UnionParamType([ptype1, ptype2])
    assert union.param_types == [ptype1, ptype2]
    assert union.name == "INT or STR"
    assert union.is_composite is True


def test_union_param_type_construction_with_custom_name():
    """Test UnionParamType construction with custom name."""
    ptype1 = MockParamType("INT")
    ptype2 = MockParamType("STR")
    union = UnionParamType([ptype1, ptype2], name="INT_OR_STR")
    assert union.name == "INT_OR_STR"


def test_union_param_type_construction_empty_raises():
    """Test UnionParamType raises ValueError for empty param_types."""
    with pytest.raises(ValueError, match="param_types must contain at least one ParamType"):
        UnionParamType([])


def test_union_param_type_construction_non_paramtype_raises():
    """Test UnionParamType raises ValueError for non-ParamType elements."""
    with pytest.raises(ValueError, match="ParamType"):
        UnionParamType(["not a param type"])
    with pytest.raises(ValueError, match="ParamType"):
        UnionParamType([MockParamType("OK"), 123])


def test_union_convert_first_succeeds():
    """Test convert returns first successful conversion."""
    ptype1 = MockParamType("INT", should_succeed=False)
    ptype2 = MockParamType("STR", should_succeed=True)
    ptype3 = MockParamType("FLOAT", should_succeed=True)
    union = UnionParamType([ptype1, ptype2, ptype3])
    
    result = union.convert("test", None, None)
    assert result == "STR:test"


def test_union_convert_all_fail_raises_badparameter():
    """Test convert raises BadParameter with aggregated errors when all fail."""
    ptype1 = MockParamType("INT", should_succeed=False, error_msg="not an int")
    ptype2 = MockParamType("STR", should_succeed=False, error_msg="not a str")
    union = UnionParamType([ptype1, ptype2])
    
    with pytest.raises(BadParameter) as exc_info:
        union.convert("bad", None, None)
    
    error_msg = str(exc_info.value)
    assert "Invalid value: 'bad'" in error_msg
    assert "INT (not an int)" in error_msg
    assert "STR (not a str)" in error_msg
    assert "; " in error_msg


def test_union_convert_catches_generic_exception():
    """Test convert catches generic exceptions from converters."""
    class ExplodingParamType(ParamType):
        name = "EXPLODE"
        def convert(self, value, param, ctx):
            raise RuntimeError("boom")
    
    ptype1 = ExplodingParamType()
    ptype2 = MockParamType("STR", should_succeed=True)
    union = UnionParamType([ptype1, ptype2])
    
    result = union.convert("test", None, None)
    assert result == "STR:test"


def test_union_get_metavar_combines_metavars():
    """Test get_metavar combines constituent metavars with pipe separator."""
    class MetavarParamType(ParamType):
        def __init__(self, metavar):
            self.name = metavar
            self._metavar = metavar
        def get_metavar(self, param, ctx):
            return self._metavar
        def convert(self, value, param, ctx):
            return value
    
    ptype1 = MetavarParamType("FILE")
    ptype2 = MetavarParamType("URL")
    ptype3 = MetavarParamType("STR")
    union = UnionParamType([ptype1, ptype2, ptype3])
    
    metavar = union.get_metavar(None, None)
    assert metavar == "<FILE|URL|STR>"


def test_union_get_metavar_filters_none():
    """Test get_metavar filters out None metavars."""
    class NoMetavarParamType(ParamType):
        name = "NONE"
        def get_metavar(self, param, ctx):
            return None
        def convert(self, value, param, ctx):
            return value
    
    class WithMetavarParamType(ParamType):
        name = "FILE"
        def get_metavar(self, param, ctx):
            return "FILE"
        def convert(self, value, param, ctx):
            return value
    
    union = UnionParamType([NoMetavarParamType(), WithMetavarParamType()])
    metavar = union.get_metavar(None, None)
    assert metavar == "<FILE>"


def test_union_get_metavar_fallback_to_name():
    """Test get_metavar falls back to name when no metavars."""
    class NoMetavarParamType(ParamType):
        name = "CUSTOM"
        def get_metavar(self, param, ctx):
            return None
        def convert(self, value, param, ctx):
            return value
    
    union = UnionParamType([NoMetavarParamType()], name="MY_UNION")
    metavar = union.get_metavar(None, None)
    assert metavar == "MY_UNION"


def test_union_to_info_dict():
    """Test to_info_dict returns correct structure."""
    ptype1 = MockParamType("INT")
    ptype2 = MockParamType("STR")
    union = UnionParamType([ptype1, ptype2], name="INT_OR_STR")
    
    info = union.to_info_dict()
    assert info == {"param_type": "union", "name": "INT_OR_STR"}


def test_union_in_click_command():
    """Test UnionParamType works in a real Click command."""
    int_type = click.INT
    str_type = click.STRING
    union_type = UnionParamType([int_type, str_type], name="INT_OR_STR")
    
    @click.command()
    @click.argument("value", type=union_type)
    def cli(value):
        click.echo(f"Got: {value}")
    
    runner = CliRunner()
    
    # Test integer conversion
    result = runner.invoke(cli, ["42"])
    assert result.exit_code == 0
    assert "Got: 42" in result.output
    
    # Test string conversion
    result = runner.invoke(cli, ["hello"])
    assert result.exit_code == 0
    assert "Got: hello" in result.output


def test_union_in_click_command_all_fail():
    """Test UnionParamType in Click command shows aggregated error."""
    class StrictIntParamType(ParamType):
        name = "STRICT_INT"
        def convert(self, value, param, ctx):
            if value.isdigit():
                return int(value)
            raise BadParameter("not a valid integer")
    
    class StrictFloatParamType(ParamType):
        name = "STRICT_FLOAT"
        def convert(self, value, param, ctx):
            try:
                return float(value)
            except ValueError:
                raise BadParameter("not a valid float")
    
    union_type = UnionParamType([StrictIntParamType(), StrictFloatParamType()])
    
    @click.command()
    @click.argument("value", type=union_type)
    def cli(value):
        click.echo(f"Got: {value}")
    
    runner = CliRunner()
    result = runner.invoke(cli, ["not-a-number"])
    assert result.exit_code != 0
    assert "Invalid value" in result.output
    assert "STRICT_INT" in result.output
    assert "STRICT_FLOAT" in result.output
