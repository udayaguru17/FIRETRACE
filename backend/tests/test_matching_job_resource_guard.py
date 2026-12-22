import pyarrow as pa
import pytest

from scripts import run_terra_aqua_matching as matching


class CountingDataset:
    schema = pa.schema(
        [
            ("latitude", pa.float64()),
            ("longitude", pa.float64()),
            ("acquisition_date", pa.date32()),
            ("acquisition_datetime_utc", pa.timestamp("us", tz="UTC")),
            ("platform", pa.string()),
            ("type_original", pa.string()),
            ("confidence_original", pa.string()),
            ("confidence_scale", pa.string()),
            ("frp_original", pa.float64()),
            ("frp_valid", pa.bool_()),
            ("daynight", pa.string()),
            ("scan", pa.float64()),
            ("track", pa.float64()),
            ("source_file", pa.string()),
        ]
    )

    def __init__(self):
        self.count_rows_called = False
        self.to_table_called = False

    def count_rows(
        self,
        filter,
        batch_size,
        batch_readahead,
        fragment_readahead,
        use_threads,
    ):
        self.count_rows_called = True
        assert filter is not None
        assert batch_size == 8_192
        assert batch_readahead == 1
        assert fragment_readahead == 1
        assert use_threads is False
        return matching.MAX_MATCH_INPUT_ROWS + 1

    def to_table(self, **kwargs):
        self.to_table_called = True
        raise AssertionError("The row limit must reject before to_table.")


def test_input_limit_rejects_before_table_or_pandas_materialization(
    tmp_path,
    monkeypatch,
):
    input_file = tmp_path / "placeholder.parquet"
    input_file.write_bytes(b"not read by the fake dataset")
    output_dir = tmp_path / "job-output"
    dataset = CountingDataset()

    monkeypatch.setattr(matching, "INPUT_FILE", input_file)
    monkeypatch.setattr(matching.ds, "dataset", lambda *args, **kwargs: dataset)

    with pytest.raises(ValueError, match="500,001.*500,000-row safety limit"):
        matching.process_terra_aqua_matching(
            date_from="2019-01-01",
            date_to="2019-01-01",
            output_dir=output_dir,
        )

    assert dataset.count_rows_called is True
    assert dataset.to_table_called is False
    assert (output_dir / ".INCOMPLETE").exists()
