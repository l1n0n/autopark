import pytest

from app import imports
from app.validation import RowError, fuel_norm


def test_unknown_season_is_rejected():
    with pytest.raises(RowError) as error:
        fuel_norm({"fuel_type": "diesel", "season": "autumn", "coefficient": "1.05"})
    assert (error.value.field, error.value.code) == ("season", "INVALID_VALUE")


@pytest.mark.parametrize("raw, code", [(b"", "EMPTY_FILE"), (b"\xff\xfe", "INVALID_ENCODING"),
                                       (b"a,b\n1,2\n", "MISSING_COLUMNS")])
def test_bad_file_is_rejected(raw, code):
    with pytest.raises(imports.FileError) as error:
        imports.read_csv(raw, ["fuel_type"])
    assert error.value.code == code