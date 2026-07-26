import pytest

from homelab_monitor.parsers.zpool import ZpoolParseError, parse_zpool_list


def test_parse_zpool_list() -> None:
    pools = parse_zpool_list("Tank\t2039840393216\t198343434240\t1831496958976\t9%\tONLINE\n")

    assert pools[0].name == "Tank"
    assert pools[0].capacity == 9
    assert pools[0].health == "ONLINE"


@pytest.mark.parametrize("output", ["Tank\t1\t2\t3\t101%\tONLINE", "Tank\tbad\t2\t3\t1%\tONLINE"])
def test_parse_zpool_list_rejects_invalid_values(output: str) -> None:
    with pytest.raises(ZpoolParseError):
        parse_zpool_list(output)
