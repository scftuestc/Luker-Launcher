"""统一的按钮配色、尺寸、按压高光与创建入口。"""

import contextlib
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import customtkinter as ctk

from luker_launcher.theme import mix_color, readable_text_color
from luker_launcher.ui.ctk_adapter import CtkButtonPressAdapter
from luker_launcher.ui.tokens import (
    BUTTON_SECONDARY_HEIGHT,
    CONTROL_HEIGHT_MD,
    CONTROL_HEIGHT_XL,
    FONT_BODY,
    FONT_BUTTON_PRIMARY,
    FONT_SMALL,
    RADIUS_MATERIAL,
)

ButtonRole = Literal[
    'primary',
    'secondary',
    'outline',
    'danger_outline',
    'ghost',
    'danger_ghost',
    'danger',
    'menu',
]
FontWeight = Literal['normal', 'bold']

PRESS_HIGHLIGHT_RATIO = 0.14

BUTTON_RADIUS: dict[ButtonRole, int] = {
    role: RADIUS_MATERIAL
    for role in (
        'primary',
        'secondary',
        'outline',
        'danger_outline',
        'ghost',
        'danger_ghost',
        'danger',
        'menu',
    )
}
BUTTON_HEIGHT: dict[ButtonRole, int] = {
    'primary': CONTROL_HEIGHT_XL,
    'secondary': CONTROL_HEIGHT_XL,
    'outline': CONTROL_HEIGHT_XL,
    'danger_outline': CONTROL_HEIGHT_XL,
    'ghost': CONTROL_HEIGHT_MD,
    'danger_ghost': CONTROL_HEIGHT_MD,
    'danger': CONTROL_HEIGHT_XL,
    'menu': BUTTON_SECONDARY_HEIGHT,
}
BUTTON_FONT_SIZE: dict[ButtonRole, int] = {
    'primary': FONT_BUTTON_PRIMARY,
    'secondary': FONT_BODY + 1,
    'outline': FONT_BODY + 1,
    'danger_outline': FONT_BODY + 1,
    'ghost': FONT_SMALL + 1,
    'danger_ghost': FONT_SMALL + 1,
    'danger': FONT_BUTTON_PRIMARY,
    'menu': FONT_SMALL + 1,
}
BUTTON_FONT_WEIGHT: dict[ButtonRole, FontWeight] = {
    'primary': 'normal',
    'secondary': 'normal',
    'outline': 'normal',
    'danger_outline': 'normal',
    'ghost': 'normal',
    'danger_ghost': 'normal',
    'danger': 'normal',
    'menu': 'normal',
}


def button_colors(role: ButtonRole, colors: dict[str, str]) -> dict[str, object]:
    """返回角色对应的 CTkButton 颜色参数。"""
    if role == 'primary':
        return {
            'fg_color': colors['accent'],
            'hover_color': mix_color(colors['accent'], '#ffffff', 0.12),
            'text_color': colors['on_accent'],
            'border_width': 0,
        }
    if role == 'secondary':
        return {
            'fg_color': mix_color(colors['card'], colors['accent'], 0.10),
            'hover_color': mix_color(colors['card'], colors['accent'], 0.18),
            'text_color': colors['accent'],
            'text_color_disabled': colors['text_muted'],
            'border_width': 0,
        }
    if role == 'outline':
        return {
            'fg_color': 'transparent',
            'hover_color': mix_color(colors['card'], colors['accent'], 0.10),
            'text_color': colors['accent'],
            'text_color_disabled': colors['text_muted'],
            'border_width': 1,
            'border_color': mix_color(colors['border'], colors['accent'], 0.45),
        }
    if role == 'danger_outline':
        return {
            'fg_color': 'transparent',
            'hover_color': mix_color(colors['card'], colors['error'], 0.10),
            'text_color': readable_text_color(colors['error'], colors['card']),
            'text_color_disabled': colors['text_muted'],
            'border_width': 1,
            'border_color': mix_color(colors['border'], colors['error'], 0.45),
        }
    if role == 'danger_ghost':
        return {
            'fg_color': 'transparent',
            'hover_color': mix_color(colors['card'], colors['error'], 0.10),
            'text_color': colors['text_dim'],
            'text_color_disabled': colors['text_muted'],
            'border_width': 0,
        }
    if role == 'danger':
        return {
            'fg_color': colors['error'],
            'hover_color': mix_color(colors['error'], '#ffffff', 0.10),
            'text_color': colors['bg'],
            'border_width': 0,
        }
    if role == 'menu':
        return {
            'fg_color': 'transparent',
            'hover_color': colors['card_hover'],
            'text_color': colors['text'],
            'border_width': 0,
        }
    return {
        'fg_color': 'transparent',
        'hover_color': mix_color(colors['card'], colors['text'], 0.08),
        'text_color': colors['text_dim'],
        'text_color_disabled': colors['text_muted'],
        'border_width': 0,
    }


def attach_press_feedback(button: ctk.CTkButton) -> None:
    """按下时把按钮面混白，松开后交回 CTk 的 hover/底色状态。"""
    if getattr(button, '_press_feedback_attached', False):
        return
    adapter = CtkButtonPressAdapter(button)
    if not adapter.supported:
        return
    button._press_feedback_attached = True
    state = {'inside': False, 'pressed': False}

    def press_color() -> str | None:
        color = button.cget('fg_color')
        if not isinstance(color, str) or color == 'transparent':
            color = button.cget('hover_color')
        if not isinstance(color, str) or color == 'transparent':
            return None
        return mix_color(color, '#ffffff', PRESS_HIGHLIGHT_RATIO)

    def on_enter(_event: tk.Event | None = None) -> None:
        state['inside'] = True

    def on_leave(_event: tk.Event | None = None) -> None:
        state['inside'] = False
        if state['pressed']:
            state['pressed'] = False
            adapter.restore(False)

    def on_press(_event: tk.Event | None = None) -> None:
        if state['pressed'] or str(button.cget('state')) != 'normal':
            return
        color = press_color()
        if color is None:
            return
        state['pressed'] = True
        adapter.apply(color)

    def on_release(_event: tk.Event | None = None) -> None:
        if not state['pressed']:
            return
        state['pressed'] = False
        adapter.restore(state['inside'])

    button.bind('<Enter>', on_enter)
    button.bind('<Leave>', on_leave)
    button.bind('<ButtonPress-1>', on_press)
    button.bind('<ButtonRelease-1>', on_release)


@dataclass
class _FocusRing:
    width: object
    color: object
    focused: bool = False

    def options(self, text_color: object) -> dict[str, object]:
        try:
            width = max(2, int(str(self.width)))
        except ValueError:
            width = 2
        return {
            'border_width': width,
            'border_color': text_color if isinstance(text_color, str) else '#ffffff',
        }


def apply_button_style(button: tk.Misc, **options: object) -> None:
    """更新按钮样式；聚焦时保留焦点环并记住最新的普通描边。"""
    ring = getattr(button, '_button_focus_ring', None)
    if isinstance(ring, _FocusRing):
        ring.width = options.get('border_width', ring.width)
        ring.color = options.get('border_color', ring.color)
        if ring.focused:
            text_color = options.get('text_color')
            if not isinstance(text_color, str):
                text_color = button.cget('text_color')
            options.update(ring.options(text_color))
    button.configure(**options)


def attach_focus_ring(button: ctk.CTkButton) -> None:
    """键盘聚焦时用文字色加 2px 描边；失焦恢复最新角色描边。"""
    if getattr(button, '_button_focus_ring', None) is not None:
        return
    ring = _FocusRing(button.cget('border_width'), button.cget('border_color'))

    def on_focus(_event: tk.Event | None = None) -> None:
        ring.focused = True
        with contextlib.suppress(tk.TclError):
            button.configure(**ring.options(button.cget('text_color')))

    def on_blur(_event: tk.Event | None = None) -> None:
        ring.focused = False
        with contextlib.suppress(tk.TclError):
            button.configure(border_width=ring.width, border_color=ring.color)

    button._button_focus_ring = ring
    button.bind('<FocusIn>', on_focus)
    button.bind('<FocusOut>', on_blur)


def make_button(
    parent: tk.Misc,
    role: ButtonRole,
    colors: dict[str, str],
    *,
    text: str = "",
    command: Callable[[], None] | None = None,
    width: int | None = None,
    height: int | None = None,
    corner_radius: int | None = None,
    font_size: int | None = None,
    font_family: str | None = None,
    font_weight: FontWeight | None = None,
    press_feedback: bool = True,
    focus_ring: bool = True,
    **kwargs: object,
) -> ctk.CTkButton:
    """按统一角色创建按钮；kwargs 透传给 CTkButton。"""
    font = ctk.CTkFont(
        family=font_family,
        size=font_size if font_size is not None else BUTTON_FONT_SIZE[role],
        weight=font_weight if font_weight is not None else BUTTON_FONT_WEIGHT[role],
    )
    options: dict[str, object] = {
        **button_colors(role, colors),
        'text': text,
        'font': font,
        'height': height if height is not None else BUTTON_HEIGHT[role],
        'corner_radius': (corner_radius if corner_radius is not None else BUTTON_RADIUS[role]),
    }
    if width is not None:
        options['width'] = width
    if command is not None:
        options['command'] = command
    options.update(kwargs)
    button = ctk.CTkButton(parent, **options)
    if press_feedback:
        attach_press_feedback(button)
    if focus_ring:
        attach_focus_ring(button)
    return button
