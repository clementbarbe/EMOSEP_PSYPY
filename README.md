# EMOSEP — reconnaissance des expressions faciales en IRMf

## Lancement sur ce poste Linux

Dans le dossier du projet, ouvrir le menu avec `./lancer_emosep.sh`. Renseigner
l'identifiant du participant, choisir l'écran et cliquer sur **EMOSEP → Design 1**.
Pour un essai hors scanner, cocher **Mode Mock**. En acquisition, vérifier les
réglages du boîtier et du trigger dans `config/settings.yaml`.

Le lanceur utilise Python dans `.venv` s'il existe, puis l'environnement Conda
`PSYPY_TEMPLATE` de ce poste, puis le Python courant. Sous Ubuntu/X11, Qt requiert
`libxcb-cursor0`. Sur ce poste le lanceur utilise une copie locale du paquet dans
`.venv/qt-xcb`, sans modification système. Sur un autre poste, installer les
dépendances de `requirements.txt` et la bibliothèque système Qt, puis copier
le dossier `images/` à la racine du projet en conservant son arborescence.

Pour valider le plan sans ouvrir de fenêtre, puis tester en fenêtre sans
enregistrer de données participant, utiliser respectivement

```bash
./lancer_emosep.sh --participant TEST --dry-run --seed 42
./lancer_emosep.sh --participant TEST --mock --windowed --no-save --seed 42
```

Dans un environnement PsychoPy déjà activé, la commande équivalente commence
par `python main.py --task emosep`. Pour une séance randomisée, omettre `--seed`.

## Déroulement

Un lancement enchaîne **3 runs de 58 essais**. Le champ Run désigne le premier
numéro BIDS, indépendant de la position dans la séance. En mode automatique,
l'application choisit trois numéros consécutifs libres. Les deux pauses de 90 s
sont hors acquisition. Avant **chaque** run, l'expérimentateur appuie sur **Entrée**
pour armer le trigger (`t` par défaut, immédiat en mode Mock). Le délai opérateur
et l'attente du trigger s'ajoutent aux pauses. **Échap** arrête la séance et
conserve les essais terminés si la sauvegarde est active.

Chaque run commence et se termine par une croix de fixation. Les durées de
5 s et 10 s ont été retenues pour viser environ 7 min 30 par run avec un temps
de réponse moyen de 1,8 s. Elles sont réglables dans `tasks/emosep/config.yaml`
(le template impose au moins 10 s de repos final). Le déroulement d'un essai est le suivant.

| Phase | Présentation |
| --- | --- |
| Fixation | Croix blanche, 1,5 à 4,5 s, moyenne prévue de 2,21 s |
| Visage | Photo ou clip pendant 3 s, hauteur de 80 % de l'écran, proportions conservées |
| Choix | Deux mots jusqu'au premier appui gauche/droite ou 2,5 s |
| Après le choix ou l'omission | Croix pendant 0,5 s |

Les touches sont les flèches gauche et droite par défaut. Pour un boîtier USB
émulant un clavier, adapter `input.responses.left` et `right`. Pour un boîtier
série, indiquer également le port, le débit et un caractère ASCII par bouton.

### Choix de protocole à valider avant acquisition

- Les 87 clips durent 2 à 2,04 s. Ils sont lus sans son à 24 ou 25 images/s,
  puis la dernière image reste visible jusqu'à 3 s.
- Chaque run contient cinq essais par émotion et par format, plus quatre
  neutres par format. Les 174 fichiers sont présentés une seule fois.
  Les versions photo et vidéo d'une même personne sont dans des runs différents.
  Aucun essai de visage brouillé n'est inclus dans les 174 essais.
- Le mot correct figure 29 fois à gauche et 29 fois à droite par run.
  L'autre mot est choisi parmi les cinq autres catégories, y compris « Neutre ».
  Les cinq distracteurs sont tous utilisés pour chaque condition émotionnelle
  dans chaque run. Aucun retour sur la justesse de la réponse n'est affiché.

### Résultats

Chaque run a son propre trigger, son plan et son fichier `*_events.tsv` dans
`data/sub-<id>/ses-<session>/func/`. Les trois plans partagent une graine.
Le champ `run_in_series` indique la position de 1 à 3. Les temps sont en secondes.

- `onset` correspond au premier affichage du visage depuis le trigger.
  `duration` mesure son affichage jusqu'aux deux mots.
- `choice_onset` repère le début du choix. **`rt` et `response_time` sont relatifs
  au choix**. Les réponses manquantes ont `timeout=1` et `is_correct=n/a`.
- Les colonnes `stimulus`, `face_id`, `modality`, `emotion`, `left_label`,
  `right_label` et `response_emotion` identifient le matériel et la réponse.
  Comparer `source_frames` à `frames_shown` pour contrôler la lecture des clips.
- Si les marqueurs sont activés, les codes 11 à 16 (photos) et 21 à 26 (clips)
  correspondent dans l'ordre à joie, colère, peur, dégoût, tristesse, neutre.
  Le code 30 indique les choix. Les codes 40, 41 et 42 signalent respectivement
  l'omission, la réponse gauche et la réponse droite au début de la croix suivante.

## Framework PSYPY — PsychoPy / PyQt6

Framework compact pour développer et exécuter des tâches comportementales et fMRI avec une architecture commune, reproductible et lisible par un chercheur non spécialiste de Python.

Les quatre autres tâches fournies sont **Flanker**, **N-Back**, **Oddball auditif** et **Stroop**. Le style visuel historique du menu PyQt6 est conservé ; l'acquisition PsychoPy s'exécute désormais dans un **QThread** afin de ne pas bloquer l'interface.

## Architecture

```text
.
├── config/
│   └── settings.yaml       # écran, trigger, réponses, marqueurs, ET, audio
├── core/
│   ├── config.py           # SessionSettings + validation BIDS
│   ├── clock.py            # horloge expérimentale / t=0 scanner
│   ├── data.py             # events.tsv incrémental + sidecar JSON
│   ├── design.py           # DesignGenerator + export du plan
│   ├── experiment.py       # orchestration d'un run
│   ├── logging.py          # console + log fichier
│   └── errors.py
├── hardware/
│   ├── triggers.py         # trigger scanner + marqueurs parallèle/série
│   ├── response_box.py     # clavier / boîtier série
│   ├── eyetracker.py       # EyeLink / Tobii
│   ├── audio.py
│   ├── microphone.py
│   ├── screen.py
│   └── mock.py             # simulation laptop
├── gui/
│   ├── menu.py             # menu PyQt6, style d'origine
│   └── worker.py           # exécution de l'expérience dans un QThread
├── images/                # photos et clips EMOSEP
├── tasks/
│   ├── emosep/
│   ├── base.py             # cycle de vie commun
│   ├── flanker/
│   ├── nback/
│   ├── oddball/
│   └── stroop/
├── stimuli/                # stimuli partagés
├── tests/                  # tests de développement
├── main.py                 # point d'entrée unique
└── requirements.txt
```

## Installation

```bash
python -m venv .venv
source .venv/bin/activate       # Windows : .venv\Scripts\activate
pip install -r requirements.txt
```

Les SDK EyeLink (`pylink`) et Tobii (`tobii_research`) sont optionnels et doivent être installés uniquement sur les postes concernés.

## Lancement

Menu graphique :

```bash
python main.py
```

Lister les tâches et les designs sans importer PsychoPy :

```bash
python main.py --list-tasks
```

Valider un Stroop sans ouvrir de fenêtre :

```bash
python main.py --task stroop --design 4 --participant TEST --dry-run --seed 42
```

Lancer un run en mode simulation hardware :

```bash
python main.py \
  --task flanker \
  --design 1 \
  --participant 01 \
  --session 01 \
  --run auto \
  --mock \
  --windowed
```

Le mode Mock simule le trigger, les marqueurs et l'eye-tracker ; les réponses participant restent saisies au clavier afin de permettre un test réaliste sur un portable.

## Générateur de design commun

`core/design.py` centralise les briques de randomisation utiles aux tâches. Pour un paradigme simple :

```python
from core.design import DesignGenerator

generator = DesignGenerator(
    conditions=["congruent", "incongruent"],
    n_blocks=4,
    trials_per_block=20,
    max_consecutive=3,
    iti=(1.5, 3.0),
    seed=42,
)

design = generator.generate()
```

Le générateur fournit également des helpers explicites pour :

- équilibrer des catégories ;
- mélanger une liste avec une limite de répétitions consécutives ;
- produire un jitter stratifié ;
- exporter un plan JSON + TSV avant l'acquisition.

Les tâches complexes peuvent conserver leur logique scientifique spécifique. Par exemple, le Stroop utilise son générateur spécialisé pour ses contraintes mot/couleur, tout en passant par le même cycle de pré-génération et de sauvegarde du framework.

## Reproductibilité et timing

Avant l'écran de trigger, **tous les trials sont générés et validés**. La graine RNG est enregistrée avec le design. Deux fichiers de plan sont écrits avant `t=0` lorsque la sauvegarde est active :

```text
sub-01_ses-01_task-stroop_run-01_design.json
sub-01_ses-01_task-stroop_run-01_planned_events.tsv
```

Le TSV planifié décrit l'ordre prévu. Il ne doit pas être confondu avec les onsets effectivement mesurés.

L'origine temporelle de l'expérience est remise à zéro à la réception du trigger scanner. Les tâches enregistrent ensuite leurs onsets à partir de cette horloge monotone PsychoPy.

## Données BIDS

Les données fonctionnelles sont écrites sous :

```text
data/
└── sub-01/
    └── ses-01/
        ├── func/
        │   ├── sub-01_ses-01_task-stroop_run-01_events.inprogress.tsv
        │   ├── sub-01_ses-01_task-stroop_run-01_events.tsv
        │   ├── sub-01_ses-01_task-stroop_run-01_events.json
        │   ├── sub-01_ses-01_task-stroop_run-01_design.json
        │   └── sub-01_ses-01_task-stroop_run-01_planned_events.tsv
        └── logs/
```

Après chaque trial, `events.inprogress.tsv` est réécrit de façon atomique et synchronisé sur disque. En cas de crash, il contient donc les essais déjà terminés. À la fin normale, `events.tsv` est finalisé atomiquement et accompagné d'un JSON sidecar.

Un numéro de run déjà existant n'est **jamais écrasé**. En mode `auto`, le premier numéro libre est choisi.

## Console opérateur

Après chaque essai, le framework produit une ligne homogène, par exemple :

```text
[Trial 12/50 | Bloc 2/4] Condition: incongruent | Onset: 10.234s | Réponse: left (Correct, RT: 420 ms)
```

Les détails restent également disponibles dans le fichier de log de session.

## Ajouter une tâche

Créer seulement :

```text
tasks/
└── ma_tache/
    ├── __init__.py
    ├── config.yaml
    └── task.py
```

Une tâche est détectée automatiquement si ces fichiers existent. Aucun registre global n'est nécessaire.

Exemple minimal :

```python
from tasks.base import BaseTask


class Task(BaseTask):
    """Tâche de démonstration."""

    def setup(self) -> None:
        """Crée les stimuli spécifiques."""
        from psychopy import visual
        self.stimulus = visual.TextStim(self.win, text="TEST", color="white")

    def instructions(self) -> str:
        """Retourne les consignes."""
        return "Appuyez sur une touche pour commencer."

    def build_trials(self, block: dict) -> list[dict]:
        """Construit le bloc avant le trigger."""
        return [{"condition": block["condition"]} for _ in range(block["n_trials"])]

    def run_trial(self, trial, block_index, trial_index, block) -> dict:
        """Présente un essai et retourne son événement."""
        self.stimulus.draw()
        self.win.flip()
        onset = self.clock.time
        return self.record(
            block_index=block_index,
            trial_index=trial_index,
            block=block,
            onset=onset,
            duration=1.0,
            trial_type=trial["condition"],
        )
```

## Hardware

Les tâches ne connaissent pas les ports physiques. Elles appellent uniquement la façade `HardwareManager` :

- `wait_for_trigger()` ;
- `marker(code)` ;
- `response_box.get_keys(...)` ;
- `eyetracker_message(...)` ;
- `audio.play_scheduled(...)`.

Les détails BNC/parallèle/série/EyeLink/Tobii restent donc confinés dans `hardware/`.

## Tests

```bash
pytest -q
```

Les tests de design, découverte, configuration et sauvegarde ne nécessitent pas de fenêtre PsychoPy. C'est volontaire : une CI ou un ordinateur de doctorant peut contrôler la logique expérimentale sans disposer du matériel du scanner.
