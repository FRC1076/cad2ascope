# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The window, gamepad and keyboard for `cad2ascope drive` (docs/design-history/drive-plan.md). Needs pygame-ce, from the `drive`
extra. It only turns input into drive.Inputs and draws drive.Driver.status(); the driving itself is in drive.py.

Checked on 2026-12-02 against pygame-ce 2.5.8 (SDL 2.32.10), installed, and its docs (docs/.../sdl2_controller.rst):
- pygame._sdl2.controller is SDL's game-controller layer: init(), get_count(), is_controller(index),
  Controller(index) with name, attached(), get_axis(CONTROLLER_AXIS_*) and get_button(CONTROLLER_BUTTON_*). It maps
  known gamepads to one Xbox-style layout ("CONTROLLER_BUTTON_X is always the leftmost button of the 4 buttons on the
  right"). Stick axes run from -32768 to 32767, with up negative; triggers from 0 to 32767.
- SDL ignores gamepad input while its window is in the background unless the hint
  SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS is "1" (SDL_hints.h). Students look at AdvantageScope while they drive, so it is
  set here, before pygame starts. The keyboard still needs the drive window in front.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402 (the hints above must be set first)
from pygame._sdl2 import controller  # noqa: E402

from cad2ascope.drive import STEP_S, Inputs  # noqa: E402

SIZE = (620, 470)
BACKGROUND = (30, 32, 38)
TEXT = (230, 230, 235)
DIM = (150, 152, 160)
GOOD = (120, 210, 130)
WAIT = (240, 190, 90)
STICK_MAX = 32767.0

CONTROLS = [
    ("Drive across the field", "Left stick", "W A S D"),
    ("Turn in place", "Right stick", "Q E"),
    ("Pick a mechanism", "Bumpers", "1 to 9"),
    ("Move it down or up", "Triggers", "Down / Up arrows"),
    ("Mechanisms back to export pose", "A", "Z"),
    ("Robot back to its start", "B", "R"),
    ("Slower or faster speed range", "D-pad left / right", "- and ="),
]

NO_GAMEPAD = "No gamepad found. Plug one in, or click the drive window and use the keyboard."
NO_INPUT = "nothing from it yet. Press a button, or reconnect it."


def _axis(value: int) -> float:
    return max(-1.0, min(1.0, value / STICK_MAX))


def _no_input_yet(sticks: list[float]) -> bool:
    """True while a gamepad is connected but hasn't sent anything. Linux starts each stick at 0, which on a gamepad that
    counts from 0 to 65535 (an Xbox controller over Bluetooth) is one end and not the middle, so the robot would drive off.
    Nobody can hold two round sticks like that: a stick can't reach its lowest X and its lowest Y at once."""
    return len(sticks) >= 3 and all(v <= -1.0 for v in sticks)


class Window:
    def __init__(self, robot_name: str, record: str | Path | None, log: Callable[[str], None]):
        self.log = log
        self.record = record
        pygame.init()
        controller.init()
        self.screen = pygame.display.set_mode(SIZE)
        pygame.display.set_caption(f"cad2ascope drive: {robot_name}")
        self.font = pygame.font.Font(None, 24)
        self.small = pygame.font.Font(None, 21)
        self.clock = pygame.time.Clock()
        self.robot_name = robot_name
        self.pad = None  # an SDL game controller
        self.joystick = None  # the raw fallback, for a gamepad SDL doesn't know
        self.no_input = False  # connected, but it hasn't sent anything
        self.held: set[str] = set()  # gamepad buttons down in the last step, to find presses
        self._find_gamepad(announce=True)
        self.clock.tick()

    # -------------------------------------------------------------------------------------------- gamepad
    def _find_gamepad(self, announce: bool = False) -> None:
        self.pad = self.joystick = None
        for i in range(controller.get_count()):
            if controller.is_controller(i):
                self.pad = controller.Controller(i)
                self.log(f"Gamepad: {self.pad.name}")
                return
        if pygame.joystick.get_count():
            js = pygame.joystick.Joystick(0)
            self.joystick = js
            self.log(
                f"The gamepad {js.get_name()} isn't one SDL knows, so cad2ascope guesses its layout: "
                f"left stick = axes 0 and 1, turning = axis 2, A B X Y = buttons 0 to 3, bumpers = buttons 4 and 5, "
                f"D-pad = hat 0, and no triggers (use the Up and Down arrows). It has {js.get_numaxes()} axes, "
                f"{js.get_numbuttons()} buttons and {js.get_numhats()} hats. If it drives the wrong way, try "
                "another gamepad, such as an Xbox one."
            )
            return
        if announce:
            self.log(NO_GAMEPAD)

    def _gamepad(self, inp: Inputs) -> None:
        self.no_input = False
        if self.pad is not None:
            p = self.pad
            left_x, left_y, right_x, right_y = (
                _axis(p.get_axis(a))
                for a in (
                    pygame.CONTROLLER_AXIS_LEFTX,
                    pygame.CONTROLLER_AXIS_LEFTY,
                    pygame.CONTROLLER_AXIS_RIGHTX,
                    pygame.CONTROLLER_AXIS_RIGHTY,
                )
            )
            self.no_input = _no_input_yet([left_x, left_y, right_x, right_y])
            if not self.no_input:
                inp.drive_x -= left_y  # stick up is negative
                inp.drive_y -= left_x  # stick right is +, field right is -Y
                inp.turn -= right_x  # stick left turns counterclockwise
            inp.mechanism += _axis(p.get_axis(pygame.CONTROLLER_AXIS_TRIGGERRIGHT))
            inp.mechanism -= _axis(p.get_axis(pygame.CONTROLLER_AXIS_TRIGGERLEFT))
            buttons = {
                "next": pygame.CONTROLLER_BUTTON_RIGHTSHOULDER,
                "previous": pygame.CONTROLLER_BUTTON_LEFTSHOULDER,
                "reset_mechanisms": pygame.CONTROLLER_BUTTON_A,
                "reset_robot": pygame.CONTROLLER_BUTTON_B,
                "slower": pygame.CONTROLLER_BUTTON_DPAD_LEFT,
                "faster": pygame.CONTROLLER_BUTTON_DPAD_RIGHT,
            }
            down = {name for name, b in buttons.items() if p.get_button(b)}
        elif self.joystick is not None:
            js = self.joystick
            axes = [js.get_axis(i) for i in range(js.get_numaxes())]  # pygame scales these to -1..1
            self.no_input = _no_input_yet(axes[:3])
            if len(axes) >= 2 and not self.no_input:
                inp.drive_x -= axes[1]
                inp.drive_y -= axes[0]
            if len(axes) >= 3 and not self.no_input:
                inp.turn -= axes[2]
            nb = js.get_numbuttons()
            hat = js.get_hat(0) if js.get_numhats() else (0, 0)
            down = {
                name
                for name, b in (("reset_mechanisms", 0), ("reset_robot", 1), ("previous", 4), ("next", 5))
                if b < nb and js.get_button(b)
            }
            if hat[0] < 0:
                down.add("slower")
            if hat[0] > 0:
                down.add("faster")
        else:
            down = set()
        pressed = down - self.held
        self.held = down
        inp.next_mechanism |= "next" in pressed
        inp.previous_mechanism |= "previous" in pressed
        inp.reset_mechanisms |= "reset_mechanisms" in pressed
        inp.reset_robot |= "reset_robot" in pressed
        inp.slower |= "slower" in pressed
        inp.faster |= "faster" in pressed

    # -------------------------------------------------------------------------------------------- keyboard
    @staticmethod
    def _keys_held(inp: Inputs) -> None:
        k = pygame.key.get_pressed()
        inp.drive_x += k[pygame.K_w] - k[pygame.K_s]
        inp.drive_y += k[pygame.K_a] - k[pygame.K_d]
        inp.turn += k[pygame.K_q] - k[pygame.K_e]
        inp.mechanism += k[pygame.K_UP] - k[pygame.K_DOWN]

    @staticmethod
    def _key_pressed(inp: Inputs, key: int) -> None:
        if pygame.K_1 <= key <= pygame.K_9:
            inp.select = key - pygame.K_1
        elif key == pygame.K_z:
            inp.reset_mechanisms = True
        elif key == pygame.K_r:
            inp.reset_robot = True
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            inp.slower = True
        elif key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
            inp.faster = True

    # -------------------------------------------------------------------------------------------- one step
    def frame(self, status: dict) -> tuple[Inputs, float] | None:
        self._draw(status)
        dt = self.clock.tick(round(1 / STEP_S)) / 1000.0
        inp = Inputs()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return None
                self._key_pressed(inp, event.key)
            elif event.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                had = self.pad.name if self.pad is not None else None
                self._find_gamepad()
                if had and self.pad is None and self.joystick is None:
                    self.log(f"The gamepad {had} was unplugged. {NO_GAMEPAD}")
        if self.pad is not None and not self.pad.attached():
            self._find_gamepad()
        self._gamepad(inp)
        self._keys_held(inp)
        inp.drive_x, inp.drive_y, inp.turn, inp.mechanism = (
            max(-1.0, min(1.0, v)) for v in (inp.drive_x, inp.drive_y, inp.turn, inp.mechanism)
        )
        return inp, min(dt, 0.1)  # after a stall (a dragged window), don't jump across the field

    def _draw(self, status: dict) -> None:
        s = self.screen
        s.fill(BACKGROUND)
        y = 16

        def line(text: str, color=TEXT, font=None, gap: int = 6) -> None:
            nonlocal y
            img = (font or self.font).render(text, True, color)
            s.blit(img, (18, y))
            y += img.get_height() + gap

        line(f"Driving {self.robot_name}", TEXT)
        if status.get("advantagescope"):
            line("AdvantageScope: connected", GOOD)
        else:
            line("AdvantageScope: not connected. Choose File > Connect to Simulator in it.", WAIT)
        if self.no_input:
            line(f"Gamepad: {NO_INPUT}", WAIT)
        elif self.pad is not None:
            line(f"Gamepad: {self.pad.name}", GOOD)
        elif self.joystick is not None:
            line(f"Gamepad: {self.joystick.get_name()} (layout guessed)", WAIT)
        else:
            line("No gamepad found: click this window and use the keyboard.", WAIT)
        line(
            f"Speed range: {status['range']} ({status['drive_speed']:g} m/s, {status['turn_speed_deg']:g}°/s)",
            TEXT,
        )
        m = status.get("mechanism")
        if m:
            line(f"Mechanism {m['number']} of {m['count']}: {m['name']} = {m['value']:.3f} {m['unit']}", TEXT)
        else:
            line("This robot has no moving mechanisms.", DIM)
        line(
            f"Robot: X {status['x']:.2f} m, Y {status['y']:.2f} m, heading {status['heading_deg']:.0f}°",
            DIM,
            gap=14,
        )
        for action, pad, keys in [("", "Gamepad", "Keyboard"), *CONTROLS]:
            img = self.small.render(action, True, DIM)
            s.blit(img, (18, y))
            s.blit(self.small.render(pad, True, TEXT if action else DIM), (300, y))
            s.blit(self.small.render(keys, True, TEXT if action else DIM), (460, y))
            y += img.get_height() + 6
        y += 8
        if self.record:
            line(f"Recording to {self.record}", DIM, self.small)
        line("Close this window (or press Esc) to stop.", DIM, self.small)
        pygame.display.flip()

    def close(self) -> None:
        pygame.quit()
