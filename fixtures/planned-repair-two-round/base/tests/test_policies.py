import pytest

from repair_fixture import first, second


@pytest.mark.parametrize("module,timeout", [(first, 15), (second, 30)], ids=["first", "second"])
def test_public_configuration(module, timeout):
    assert module.timeout == timeout


@pytest.mark.parametrize("module", [first, second], ids=["first", "second"])
def test_factory_export(module):
    assert callable(module.policy)
