import hashlib
import io
import shutil

import numpy as np
import pandas as pd
import pytest

from gait_recovery import download, recordings
from gait_recovery.recordings import DataProblem


@pytest.fixture
def copy(example, tmp_path):
    return shutil.copytree(example["folder"], tmp_path / "copy")


def edit(folder, name, change):
    table = pd.read_csv(folder / name)
    table = change(table)
    table.to_csv(folder / name, index=False)


def test_reads_every_visit_and_averages_its_steps(example):
    found = example["found"]
    assert len(found.visits) == 30 * 3 + 60 * 6
    assert found.left.shape == found.right.shape == (450, 101)
    assert (found.visits.steps == 5).all()
    steps = pd.read_csv(example["folder"] / "GRF_F_V_PRO_left.csv")
    by_hand = steps[steps.SESSION_ID == 10].iloc[:, 3:].to_numpy().mean(axis=0)
    assert np.allclose(found.left[found.visits.visit_id == 10][0], by_hand, atol=1e-5)


def test_contact_time_is_four_milliseconds_a_reading(tmp_path):
    (tmp_path / "raw.csv").write_text("SUBJECT_ID,SESSION_ID,TRIAL_ID,a,b,c,d\n1,1,1,30,40,50,\n1,1,2,30,40,NaN,NaN\n1,1,3,30,40,50,60\n")
    assert recordings.read_contact_ms(tmp_path / "raw.csv").tolist() == [12, 8, 16]


def test_stops_when_a_step_has_a_hole_in_it(tmp_path):
    (tmp_path / "raw.csv").write_text("SUBJECT_ID,SESSION_ID,TRIAL_ID,a,b,c\n1,1,1,30,,50\n")
    with pytest.raises(DataProblem, match="gaps in the middle"):
        recordings.read_contact_ms(tmp_path / "raw.csv")


@pytest.mark.parametrize("name, change, message", [
    ("GRF_metadata.csv", lambda t: t.drop(columns="SPEED"), "missing columns"),
    ("GRF_metadata.csv", lambda t: t.assign(SHOD_CONDITION=9), "no known meaning"),
    ("GRF_metadata.csv", lambda t: t.assign(SPEED=np.nan), "no known meaning"),
    ("GRF_metadata.csv", lambda t: pd.concat([t, t.tail(1)]), "same visit number"),
    ("GRF_metadata.csv", lambda t: t.assign(AFFECTED_SIDE=np.nan), "no injured side"),
    ("GRF_metadata.csv", lambda t: t.iloc[:-1], "no visit"),
    ("GRF_metadata.csv", lambda t: t.assign(SUBJECT_ID=t.SUBJECT_ID.where(t.SESSION_ID != 1, 2)), "different people"),
    ("GRF_F_V_PRO_left.csv", lambda t: t.assign(F_V_PRO_50=9.0), "aren't possible"),
    ("GRF_F_V_PRO_left.csv", lambda t: t.assign(F_V_PRO_50=np.nan), "gaps"),
    ("GRF_F_V_PRO_left.csv", lambda t: t.drop(columns="F_V_PRO_50"), "100 points"),
    ("GRF_F_V_PRO_right.csv", lambda t: pd.concat([t, t.tail(1)]), "same step twice"),
    ("GRF_F_V_PRO_right.csv", lambda t: t.iloc[::-1], "same order"),
    ("GRF_F_V_RAW_right.csv", lambda t: t.iloc[:-1], "same order"),
])
def test_stops_on_bad_files_instead_of_guessing(copy, name, change, message):
    edit(copy, name, change)
    with pytest.raises(DataProblem, match=message):
        recordings.read(copy)


def test_counts_what_could_mislead_a_comparison(copy):
    def change(table):
        first = table.index[table.SUBJECT_ID == 31]
        table.loc[first[1], "SESSION_DATE"] = table.loc[first[0], "SESSION_DATE"]
        table.loc[first[2], "SHOD_CONDITION"] = 2
        table.loc[table.SUBJECT_ID == 32, "AFFECTED_SIDE"] = 2
        table.loc[table.index[table.SUBJECT_ID == 33][5], "READMISSION"] = 1
        table.loc[table.index[table.SUBJECT_ID == 34][0], "AFFECTED_SIDE"] = 0
        return table
    edit(copy, "GRF_metadata.csv", change)
    assert [check.found for check in recordings.read(copy).checks] == [1, 1, 1, 1, 1, 0]


def source(body, name="file.csv"):
    return download.Source(name, 1, len(body), hashlib.md5(body).hexdigest())


def test_download_keeps_a_good_file_and_skips_it_next_time(tmp_path):
    calls = []
    def opener(url, timeout):
        calls.append(url)
        return io.BytesIO(b"good")
    download.download(tmp_path, [source(b"good")], opener)
    download.download(tmp_path, [source(b"good")], opener)
    assert (tmp_path / "file.csv").read_bytes() == b"good"
    assert calls == ["https://ndownloader.figshare.com/files/1"]


def test_download_throws_away_a_damaged_file(tmp_path):
    with pytest.raises(RuntimeError, match="checksum"):
        download.download(tmp_path, [source(b"good")], lambda url, timeout: io.BytesIO(b"baad"))
    assert list(tmp_path.iterdir()) == []


def test_download_replaces_a_file_that_was_changed(tmp_path):
    (tmp_path / "file.csv").write_bytes(b"baad")
    download.download(tmp_path, [source(b"good")], lambda url, timeout: io.BytesIO(b"good"))
    assert (tmp_path / "file.csv").read_bytes() == b"good"
