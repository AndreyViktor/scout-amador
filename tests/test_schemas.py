import polars as pl
import pytest

from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import SCHEMAS, conform, table
from scout_amador.pipeline.stage import read_table, write_table

SAMPLE = {pl.Int64: 3, pl.Float64: 1.5, pl.Float32: 2.5, pl.String: "a", pl.Boolean: True, pl.Binary: b"\x01"}


@pytest.mark.parametrize("name", SCHEMAS)
def test_round_trip_through_parquet(name, tmp_path):
    df = table(name, [{c: SAMPLE[t] for c, t in SCHEMAS[name].items()}, dict.fromkeys(SCHEMAS[name])])
    write_table(tmp_path / f"{name}.parquet", name, df)
    back = read_table(tmp_path, name)
    assert back.equals(df)
    assert dict(back.schema) == SCHEMAS[name]


def test_parts_are_read_in_order(tmp_path):
    for part, frame in ((1, 5), (0, 4)):
        df = table("frames", [{"frame": frame, "time_s": frame / 10}])
        write_table(tmp_path / "frames" / f"part-{part:05d}.parquet", "frames", df)
    assert read_table(tmp_path, "frames")["frame"].to_list() == [4, 5]


def test_missing_and_extra_columns_are_refused():
    with pytest.raises(ScoutError, match=r"missing columns \['time_s'\].*\['oops'\]"):
        conform("frames", pl.DataFrame({"frame": [1], "oops": [2]}))
