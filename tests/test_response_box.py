"""Impulsions de boîtiers USB émulateurs de clavier."""

import sys
from types import SimpleNamespace
from unittest.mock import Mock

from hardware.response_box import KeyboardResponseBox, ResponseEvent


def test_brief_and_held_presses_are_each_delivered_once(monkeypatch):
    device = Mock()
    keyboard = SimpleNamespace(Keyboard=lambda clock: device)
    monkeypatch.setitem(sys.modules, "psychopy.hardware", SimpleNamespace(keyboard=keyboard))
    clock = SimpleNamespace(getTime=lambda: 4.0)
    box = KeyboardResponseBox(clock)
    brief = ResponseEvent("left", 1.0)
    held = ResponseEvent("right", 2.0)
    later = ResponseEvent("right", 5.0)
    device.getKeys.side_effect = [
        [held], [brief, brief],  # appui bref déjà terminé et touche encore enfoncée
        [], [held],             # relâchement de la touche déjà signalée
        [], [held, later],      # événement antérieur au nettoyage et nouvel appui
    ]
    assert box.get_keys() == [brief, held]
    assert box.get_keys() == []
    box.clear_events()
    assert box.get_keys() == [later]
