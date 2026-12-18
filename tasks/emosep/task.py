"""Reconnaissance émotionnelle à deux choix, synchronisée sur les flips."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from math import ceil
from pathlib import Path

from core.errors import TaskConfigurationError
from tasks.base import BaseTask
from .media import Face, decode
from .sequence import LABELS, ROOT, session_plan


class Task(BaseTask):
    """Un run de 58 essais du plan factoriel EMOSEP."""

    NAME = "emosep"

    def build_all_trials(self) -> list[list[dict]]:
        """Reconstitue la session avec la même graine pour chaque run BIDS."""
        runs = session_plan(self.design, self.rng)
        return [runs[self.run_in_series - 1]]

    def setup(self) -> None:
        """Prépare les deux boutons, les libellés et la cadence de présentation."""
        from psychopy import visual

        self.keys = {side: self.settings.responses.get(side, side) for side in ("left", "right")}
        self.valid_keys = list(self.keys.values())
        if len(set(self.valid_keys)) != 2 or not all(self.valid_keys):
            raise TaskConfigurationError("Configurer deux boutons distincts (left et right).")
        if self.settings.response_box_backend == "serial" and any(
            len(key) != 1 or not key.isascii() for key in self.valid_keys
        ):
            raise TaskConfigurationError("Boîtier série : configurer un caractère ASCII par bouton.")
        self.period = 1.0 / (self.win.measured_refresh_rate or self.settings.refresh_rate)
        self.height = round(min(self.win.size[1] * 0.8, self.win.size[0]))
        self.text.height = 0.05
        self.labels = {
            (side, emotion): visual.TextStim(
                self.win, text=label, pos=(x, 0), height=0.105, color="white",
                font="Arial", autoLog=False,
            )
            for side, x in (("left", -0.42), ("right", 0.42))
            for emotion, label in LABELS.items()
        }
        self.textures = []

    def instructions(self) -> str:
        """Présente la règle du choix forcé avant chaque trigger."""
        return (
            f"Reconnaissance des émotions   ·   {self.run_in_series} / 3\n\n"
            "Fixez la croix, puis observez le visage.\n"
            "Attendez que deux mots apparaissent.\n\n"
            "Choisissez le mot qui décrit le mieux l’expression du visage.\n"
            "Si le visage n’exprime aucune émotion, choisissez « Neutre ».\n\n"
            "Bouton gauche pour le mot à gauche.\n"
            "Bouton droit pour le mot à droite.\n\n"
            "Répondez aussi vite et précisément que possible."
        )

    def run(self) -> Path | None:
        """Arrête le décodeur en fin de run, y compris en cas d'interruption."""
        with ThreadPoolExecutor(max_workers=1) as self.decoder:
            return super().run()

    def prepare(self) -> None:
        """Valide le plan et décode le premier visage avant l'armement du scanner."""
        super().prepare()
        self.pending = self.decoder.submit(decode, ROOT / self.prepared_blocks[0][0]["stimulus"], self.height)
        self.pending.result()

    def _upload(self, index: int, image) -> None:
        """Réutilise les textures PsychoPy, uniquement sur le thread d'affichage."""
        from psychopy import visual

        if index == len(self.textures):
            self.textures.append(visual.ImageStim(
                self.win, image=image, units="pix", size=image.size,
                interpolate=True, autoLog=False,
            ))
        else:
            texture = self.textures[index]
            texture.size = image.size
            texture.setImage(image, log=False)

    def _fixate(self, duration: float, face: Face) -> float:
        """Charge les textures pendant la croix, jusqu'au flip précédant la cible."""
        self.fixation.draw()
        start = last = self.flip()
        frame = 0
        while frame < len(face.frames) or last + 1.5 * self.period < start + duration:
            self.get_keys([])
            # Sur un écran lent, plusieurs textures peuvent partager un rafraîchissement.
            remaining = max(1, round((start + duration - last) / self.period) - 1)
            batch = ceil((len(face.frames) - frame) / remaining)
            for _ in range(batch):
                self._upload(frame, face.frames[frame])
                frame += 1
            self.fixation.draw()
            last = self.flip()
        if last > start + duration:
            self.logger.warning("Fixation prolongée lors du chargement des textures.")
        return start

    def _show_face(self, face: Face, trial: dict) -> tuple[float, int]:
        """Cadence la vidéo sur le temps écoulé et compte les images distinctes vues."""
        self.textures[0].draw()
        onset = last = self.flip()
        self.hardware.marker(11 + list(LABELS).index(trial["emotion"])
                             + (10 if trial["modality"] == "dynamique" else 0))
        self.hardware.eyetracker_message(f"FACE {trial['trial_type']} {trial['face_id']}")
        previous, shown = 0, 1
        while last + 1.5 * self.period < onset + self.design["stimulus_duration"]:
            self.get_keys([])
            index = face.frame_index(last + self.period - onset)
            if index != previous:
                shown += 1
                previous = index
            self.textures[index].draw()
            last = self.flip()
        return onset, shown

    def _choose(self, trial: dict) -> tuple:
        """Accepte le premier appui horodaté à partir du flip des deux mots."""
        left = self.labels["left", trial["left_label"]]
        right = self.labels["right", trial["right_label"]]
        self.flush_keyboard()
        left.draw()
        right.draw()
        onset = last = self.flip()
        deadline = onset + self.design["choice_duration"]
        self.hardware.marker(30)
        self.hardware.eyetracker_message("CHOICE")
        while True:
            key = self.poll_response(onset, deadline)
            if key is not None or last + 1.5 * self.period >= deadline:
                break
            left.draw()
            right.draw()
            last = self.flip()
        self.fixation.draw()
        post = self.flip()
        # Un appui sur la dernière trame reste admissible jusqu'au timeout.
        if key is None:
            key = self.poll_response(onset, min(deadline, post))
        self.hardware.marker(40 if key is None else 41 + self.valid_keys.index(key.name))
        last = post
        while last + 0.5 * self.period < post + self.design["post_response_duration"]:
            self.get_keys([])
            self.fixation.draw()
            last = self.flip()
        return onset, key, post, last

    def run_trial(self, trial, block_index, trial_index, block) -> dict:
        """Exécute les quatre phases et enregistre temps, alternatives et réponse."""
        face = self.pending.result()
        trials = self.prepared_blocks[block_index]
        if trial_index + 1 < len(trials):
            path = ROOT / trials[trial_index + 1]["stimulus"]
            self.pending = self.decoder.submit(decode, path, self.height)
        fixation = self._fixate(trial["fixation_target"], face)
        onset, shown = self._show_face(face, trial)
        choice, key, post, end = self._choose(trial)
        side = None if key is None else ("left" if key.name == self.keys["left"] else "right")
        return self.record(
            block_index=block_index, trial_index=trial_index, block=block,
            onset=onset, duration=choice - onset, onset_reference="stimulus_flip",
            **trial, run_in_series=self.run_in_series,
            fixation_onset=round(fixation, 4), fixation_duration=round(onset - fixation, 4),
            choice_onset=round(choice, 4), choice_duration=round(post - choice, 4),
            post_onset=round(post, 4), post_duration=round(end - post, 4),
            source_fps=face.fps or None, source_frames=len(face.frames), frames_shown=shown,
            correct_key=self.keys[trial["correct_side"]],
            response_key=key.name if key else None, response_side=side,
            response_emotion=trial[side + "_label"] if side else None,
            rt=round(self.clock.event_time(key.rt) - choice, 6) if key else None,
            is_correct=side == trial["correct_side"] if side else None,
            timeout=key is None,
        )

    def _events_sidecar(self) -> dict:
        """Documente les références temporelles distinctes du visage et du choix."""
        metadata = super()._events_sidecar()
        metadata["Columns"].update({
            "onset": "Premier flip du visage, en secondes depuis le trigger de ce run.",
            "duration": "Durée mesurée du visage jusqu'au premier flip des choix (s).",
            "choice_onset": "Premier flip des deux mots, en secondes depuis le trigger.",
            "response_time": "Délai depuis choice_onset (s), identique à rt. n/a si omission.",
            "is_correct": "1 si correct, 0 si erreur, n/a si omission.",
            "timeout": "1 en l'absence de réponse dans la fenêtre de choix.",
            "frames_shown": "Nombre d'images source distinctes affichées, maintien final inclus une seule fois.",
        })
        return metadata
