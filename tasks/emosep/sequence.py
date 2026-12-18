"""Plan événementiel EMOSEP, reproductible à partir d'une seule graine."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from random import Random

from core.errors import TaskConfigurationError


ROOT = Path(__file__).resolve().parents[2]
LABELS = {
    "joie": "Joie", "colere": "Colère", "peur": "Peur",
    "degout": "Dégoût", "tristesse": "Tristesse", "neutre": "Neutre",
}
FORMATS = {"statique": ("S", ".jpg"), "dynamique": ("D", ".mp4")}
RUNS = 3


def inventory(root: Path) -> dict:
    """Vérifie les effectifs et associe chaque photo au clip du même visage."""
    files = {}
    seen = set()
    for emotion in LABELS:
        count = 12 if emotion == "neutre" else 15
        for modality, (suffix, extension) in FORMATS.items():
            folder = root / "images" / modality.upper() / f"{emotion.upper()}_{suffix}"
            paths = sorted(folder.glob(f"*{extension}"))
            identities = {p.stem.split("_")[0]: p.relative_to(root).as_posix() for p in paths}
            if len(paths) != count or len(identities) != count:
                raise TaskConfigurationError(
                    f"{folder} : {count} visages distincts attendus, "
                    f"{len(paths)} fichiers pour {len(identities)} identités."
                )
            files[emotion, modality] = identities
        ids = files[emotion, "statique"].keys()
        if ids != files[emotion, "dynamique"].keys() or seen.intersection(ids):
            raise TaskConfigurationError(f"Appariement photo/vidéo incohérent pour {emotion}.")
        seen.update(ids)
    return files


def jitters(count: int, design: dict, rng: Random) -> list[float]:
    """Répartit les fixations de min à max avec davantage de durées courtes."""
    low, high, mean = (design[f"fixation_{suffix}"] for suffix in ("min", "max", "mean"))
    if not 0 < low < mean < high:
        raise TaskConfigurationError("Jitter attendu : 0 < minimum < moyenne < maximum.")
    # La moyenne de x**p sur [0,1] vaut 1/(p+1). Les deux bornes sont incluses.
    power = (high - mean) / (mean - low)
    values = [round(low + (high - low) * (i / (count - 1)) ** power, 4)
              for i in range(count)]
    rng.shuffle(values)
    return values


def session_plan(design: dict, rng: Random, root: Path = ROOT) -> list[list[dict]]:
    """Construit ensemble les trois runs afin de ne jamais recycler un fichier."""
    if design["n_runs"] != RUNS or len(design["blocks"]) != 1:
        raise TaskConfigurationError("EMOSEP requiert trois runs d'un bloc chacun.")
    files = inventory(root)
    runs = [[] for _ in range(RUNS)]
    for emotion in LABELS:
        identities = list(files[emotion, "statique"])
        rng.shuffle(identities)
        count = len(identities) // RUNS
        # Décalage circulaire des groupes de visages entre les deux modalités.
        offset = rng.choice([1, 2])
        for index, trials in enumerate(runs):
            extra_left = rng.choice(list(FORMATS))
            for modality in FORMATS:
                group = index if modality == "statique" else (index + offset) % RUNS
                group_ids = identities[group * count:(group + 1) * count]
                alternatives = [label for label in LABELS if label != emotion]
                rng.shuffle(alternatives)
                n_left = count // 2 + int(count % 2 and modality == extra_left)
                sides = ["left"] * n_left + ["right"] * (count - n_left)
                rng.shuffle(sides)
                for identity, foil, side in zip(group_ids, alternatives, sides):
                    trials.append({
                        "trial_type": f"{modality}_{emotion}",
                        "modality": modality,
                        "emotion": emotion,
                        "face_id": identity,
                        "stimulus": files[emotion, modality][identity],
                        "left_label": emotion if side == "left" else foil,
                        "right_label": emotion if side == "right" else foil,
                        "correct_side": side,
                    })

    for trials in runs:
        rng.shuffle(trials)
        for trial, jitter in zip(trials, jitters(len(trials), design, rng)):
            trial["fixation_target"] = jitter
    validate_plan(runs)
    return runs


def validate_plan(runs: list[list[dict]]) -> None:
    """Contrôle le plan factoriel, les identités, les choix et la non-répétition."""
    expected = {(m, e): 4 if e == "neutre" else 5 for m in FORMATS for e in LABELS}
    if len(runs) != RUNS or len({t["stimulus"] for run in runs for t in run}) != 174:
        raise TaskConfigurationError("Les 174 stimuli doivent apparaître une seule fois.")
    for run in runs:
        if (Counter((t["modality"], t["emotion"]) for t in run) != expected
                or len({t["face_id"] for t in run}) != 58
                or Counter(t["correct_side"] for t in run) != {"left": 29, "right": 29}):
            raise TaskConfigurationError("Run EMOSEP déséquilibré.")
        for trial in run:
            if (trial["left_label"] == trial["right_label"]
                    or trial[trial["correct_side"] + "_label"] != trial["emotion"]):
                raise TaskConfigurationError("Choix de réponse incohérents.")
