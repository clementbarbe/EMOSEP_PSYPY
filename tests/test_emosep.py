"""Plan de séance et acquisition EMOSEP sans écran ni scanner."""

import csv
import json
import sys
from collections import Counter
from functools import partial
from random import Random
from statistics import mean
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.config import SessionSettings
from core.data import OutputPaths
from core.errors import TaskConfigurationError
from core.experiment import Experiment
from hardware.response_box import ResponseEvent
from tasks import load_task_config
from tasks.emosep.media import Face
from tasks.emosep.sequence import FORMATS, LABELS, inventory, session_plan
from tasks.emosep.task import Task


@pytest.fixture
def faces(tmp_path):
    """Simule les 87 paires sans redistribuer de fichiers de la base FACES."""
    identity = 0
    for emotion in LABELS:
        count = 12 if emotion == "neutre" else 15
        for modality, (suffix, extension) in FORMATS.items():
            folder = tmp_path / "images" / modality.upper() / f"{emotion.upper()}_{suffix}"
            folder.mkdir(parents=True)
            for i in range(count):
                (folder / f"{identity + i:03d}_face{extension}").touch()
        identity += count
    return tmp_path


def test_plan(faces):
    design = load_task_config("emosep")["designs"][1]
    runs = session_plan(design, Random(42), faces)
    assert session_plan(design, Random(42), faces) == runs
    assert session_plan(design, Random(43), faces) != runs
    assert len({t["stimulus"] for run in runs for t in run}) == 174
    assert len(runs) == 3
    for run in runs:
        assert len(run) == len({t["face_id"] for t in run}) == 58
        assert Counter(t["correct_side"] for t in run) == {"left": 29, "right": 29}
        for modality in FORMATS:
            for emotion in LABELS:
                subset = [t for t in run if t["trial_type"] == f"{modality}_{emotion}"]
                assert len(subset) == (4 if emotion == "neutre" else 5)
                for t in subset:
                    assert t[t["correct_side"] + "_label"] == emotion
                    assert t["left_label"] != t["right_label"]
        times = [t["fixation_target"] for t in run]
        assert min(times) == 1.5 and max(times) == 4.5
        assert mean(times) == pytest.approx(2.2, abs=0.02)


def test_missing_or_unpaired_media(faces):
    clip = next(faces.rglob("*.mp4"))
    renamed = clip.with_name("999_face.mp4")
    clip.rename(renamed)
    with pytest.raises(TaskConfigurationError, match="Appariement"):
        inventory(faces)
    renamed.unlink()
    with pytest.raises(TaskConfigurationError, match="visages distincts"):
        inventory(faces)


@pytest.mark.parametrize("count,fps", [(51, 25), (48, 24), (1, 0)])
def test_last_frame_is_held(count, fps):
    face = Face([None] * count, fps)
    assert face.frame_index(0) == 0
    assert face.frame_index(1) == fps
    assert face.frame_index(2.99) == count - 1


def test_series_never_overwrites_a_later_run(tmp_path):
    paths = OutputPaths(SessionSettings(participant="TEST", data_dir=tmp_path))
    paths.ensure()
    (paths.func_dir / f"{paths.stem('emosep', '02')}_run.json").touch()
    assert paths.resolve_runs("emosep", 3) == ["03", "04", "05"]
    paths.settings.requested_run = "01"
    with pytest.raises(FileExistsError):
        paths.resolve_runs("emosep", 3)


class VirtualClock:
    """L'horloge avance d'une trame à chaque flip simulé."""

    time = 0.0
    trigger_wall_time = None
    triggers = 0

    def reset(self):
        self.triggers += 1
        self.trigger_wall_time = str(self.triggers)
        self.time = 0.0

    def flip(self):
        self.time += 1 / 60
        return self.time

    def flip_time(self, timestamp):
        return timestamp

    def event_time(self, timestamp):
        return timestamp - 100


class Stimulus:
    """Double de test des stimuli PsychoPy."""

    def __init__(self, *args, **kwargs):
        pass

    def draw(self):
        pass

    def setImage(self, *args, **kwargs):
        pass


def test_complete_session(faces, monkeypatch):
    """Exécute les 174 essais, les deux pauses et les sauvegardes réelles."""
    visual = SimpleNamespace(ImageStim=Stimulus, TextStim=Stimulus)
    monkeypatch.setitem(sys.modules, "psychopy", SimpleNamespace(visual=visual))
    monkeypatch.setattr("tasks.emosep.task.session_plan", partial(session_plan, root=faces))

    def decode(path, height):
        frames = 51 if path.suffix == ".mp4" else 1
        return Face([SimpleNamespace(size=(80, 100))] * frames, 25 if frames > 1 else 0)

    monkeypatch.setattr("tasks.emosep.task.decode", decode)
    clock = VirtualClock()
    choices = []
    pause_durations = []
    hardware = Mock(marker_events=[], _audio=None)
    hardware.eyetracker_stop_and_download.return_value = None
    hardware.keyboard.get_keys.return_value = [ResponseEvent("return")]
    hardware.eyetracker.remote_filename = None

    def marker(code):
        hardware.marker_events.append(code)
        if code == 30:
            choices.append(clock.time)

    def get_keys(keys):
        if "a" not in keys or not choices:
            return []
        start = choices[-1]
        if clock.time == start:
            return [ResponseEvent("b", 100 + start - 0.01)]
        if len(choices) % 3 == 0:
            return []
        if clock.time >= start + 0.4:
            return [ResponseEvent("a", 100 + start + 0.4)]
        return []

    hardware.marker = marker
    hardware.get_keys = get_keys

    class SessionTask(Task):
        def show_text_timed(self, text, duration):
            before = self.clock.time
            super().show_text_timed(text, duration)
            if text.startswith("Pause"):
                pause_durations.append(self.clock.time - before)

    exp = Experiment.__new__(Experiment)
    exp.settings = SessionSettings(
        participant="TEST", requested_run="05", data_dir=faces,
        mock_mode=True, trigger_enabled=True, responses={"left": "a", "right": "b"},
    )
    exp.paths = OutputPaths(exp.settings)
    exp.logger, exp.clock, exp.hardware, exp.metadata = Mock(), clock, hardware, {}
    exp.win = SimpleNamespace(size=(1024, 768), measured_refresh_rate=60, flip=clock.flip)
    exp.run(task_name="emosep", design_id=1, task_config=load_task_config("emosep"),
            task_class=SessionTask)
    assert hardware.wait_for_trigger.call_count == clock.triggers == 3
    assert pause_durations == pytest.approx([90, 90], abs=0.017)
    assert len(choices) == 174
    rows = []
    for path in sorted(exp.paths.func_dir.glob("*_events.tsv")):
        if path.name.endswith("_planned_events.tsv"):
            continue
        with path.open() as stream:
            run = list(csv.DictReader(stream, delimiter="\t"))
        assert len(run) == 58
        assert float(run[0]["fixation_onset"]) == pytest.approx(5, abs=0.04)
        meta = json.loads(path.with_suffix(".json").read_text())
        assert meta["status"] == "completed" and meta["completed_trials"] == 58
        assert meta["marker_events"].count(255) == 1
        rows.extend(run)
    assert len(rows) == len({r["stimulus"] for r in rows}) == 174
    assert {r["run"] for r in rows} == {"05", "06", "07"}
    assert len({r["seed"] for r in rows}) == 1
    for i, row in enumerate(rows, start=1):
        assert float(row["duration"]) == 3
        assert float(row["post_duration"]) == 0.5
        assert row["frames_shown"] == row["source_frames"]
        if i % 3 == 0:
            assert row["timeout"] == "1"
            assert row["rt"] == row["is_correct"] == "n/a"
            assert float(row["choice_duration"]) == 2.5
        else:
            assert row["response_time"] == "0.4" and row["response_key"] == "a"
            assert row["is_correct"] == str(int(row["correct_side"] == "left"))
            assert float(row["choice_duration"]) < 0.45
