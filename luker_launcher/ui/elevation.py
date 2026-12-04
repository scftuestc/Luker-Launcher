"""Material 海拔阴影：Pillow 渲染与 Tk 阴影层。

阴影层是卡片背后的兄弟 Label，只在不透明浅色主题启用；
深色和毛玻璃主题由调用方改用表面色阶，避免阴影与半透明背景互相污染。
"""

from __future__ import annotations

import contextlib
import math
import tkinter as tk
from dataclasses import dataclass
from functools import lru_cache

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFilter, ImageTk

from luker_launcher.theme import ElevationMode, is_light_color, mix_color
from luker_launcher.ui import ctk_adapter
from luker_launcher.ui.tokens import (
    ELEVATION_1,
    ELEVATION_2,
    ELEVATION_4,
    ELEVATION_8,
    RADIUS_MATERIAL,
)


@dataclass(frozen=True)
class ShadowPass:
    """单层阴影：向下偏移、模糊半径和黑色透明度。"""

    offset_y: float
    blur: float
    alpha: float


# 与 design.md 的 Elevation 1/2/4/8 对应；每级由两层阴影叠加。
SHADOW_PASSES: dict[int, tuple[ShadowPass, ...]] = {
    ELEVATION_1: (
        ShadowPass(offset_y=1, blur=3, alpha=0.12),
        ShadowPass(offset_y=1, blur=2, alpha=0.24),
    ),
    ELEVATION_2: (
        ShadowPass(offset_y=3, blur=6, alpha=0.16),
        ShadowPass(offset_y=3, blur=6, alpha=0.23),
    ),
    ELEVATION_4: (
        ShadowPass(offset_y=10, blur=20, alpha=0.19),
        ShadowPass(offset_y=6, blur=6, alpha=0.23),
    ),
    ELEVATION_8: (
        ShadowPass(offset_y=14, blur=28, alpha=0.25),
        ShadowPass(offset_y=10, blur=10, alpha=0.22),
    ),
}

# 主题卡受 600px 设置页宽度限制，E4 原始阴影单边需要 32px；
# 这里保留原透明度和向下偏移，只压缩模糊半径，使单边 margin 仍为 16px。
COMPACT_SHADOW_PASSES: dict[int, tuple[ShadowPass, ...]] = {
    ELEVATION_4: (
        ShadowPass(offset_y=4, blur=10, alpha=0.19),
        ShadowPass(offset_y=3, blur=6, alpha=0.23),
    ),
}

# 深色/毛玻璃主题不做黑色阴影叠加，用 Material 表面色阶表达海拔。
# 比例参考深色主题的 surface tint：E1 为基准，E4 悬停明显但不过曝。
TONAL_ELEVATION_RATIO: dict[int, float] = {
    ELEVATION_1: 0.0,
    ELEVATION_2: 0.03,
    ELEVATION_4: 0.05,
    ELEVATION_8: 0.09,
}


def normalize_elevation(level: int) -> int:
    """把任意海拔值夹到 1/2/4/8 四档。"""
    if level >= ELEVATION_8:
        return ELEVATION_8
    if level >= ELEVATION_4:
        return ELEVATION_4
    if level >= ELEVATION_2:
        return ELEVATION_2
    return ELEVATION_1


def shadow_passes(level: int, compact: bool = False) -> tuple[ShadowPass, ...]:
    """返回指定海拔的阴影层；compact 只压缩模糊，不削弱透明度。"""
    normalized = normalize_elevation(level)
    if compact and normalized in COMPACT_SHADOW_PASSES:
        return COMPACT_SHADOW_PASSES[normalized]
    return SHADOW_PASSES[normalized]


def tonal_surface_color(base_color: str, level: int) -> str:
    """按海拔把表面色向白/黑混合，供深色和毛玻璃主题使用。"""
    ratio = TONAL_ELEVATION_RATIO[normalize_elevation(level)]
    if ratio <= 0:
        return base_color
    target = '#000000' if is_light_color(base_color) else '#ffffff'
    return mix_color(base_color, target, ratio)


def shadow_margin(
    level: int,
    scale: float = 1.0,
    shadow_scale: float = 1.0,
    compact: bool = False,
) -> int:
    """返回阴影图相对卡片的单边物理像素留白。"""
    passes = shadow_passes(level, compact)
    extent = max(item.blur + abs(item.offset_y) for item in passes)
    dpi_scale = max(0.5, min(4.0, scale))
    density = max(0.1, min(1.0, shadow_scale))
    return max(1, math.ceil(extent * dpi_scale * density) + 2)


@lru_cache(maxsize=32)
def shadow_image(
    logical_size: tuple[int, int],
    corner_radius: int,
    level: int,
    scale: float = 1.0,
    shadow_scale: float = 1.0,
    compact: bool = False,
) -> Image.Image:
    """按逻辑尺寸和 DPI 生成 RGBA 阴影图；缓存键包含全部参数。"""
    scale = max(0.5, min(4.0, scale))
    density = max(0.1, min(1.0, shadow_scale))
    width = max(1, round(logical_size[0] * scale))
    height = max(1, round(logical_size[1] * scale))
    margin = shadow_margin(level, scale, density, compact)
    canvas = Image.new('RGBA', (width + margin * 2, height + margin * 2), (0, 0, 0, 0))
    radius = max(0, min(round(corner_radius * scale), width // 2, height // 2))

    for item in shadow_passes(level, compact):
        layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        left = margin
        top = margin + round(item.offset_y * scale * density)
        draw.rounded_rectangle(
            (left, top, left + width, top + height),
            radius=radius,
            fill=(0, 0, 0, round(item.alpha * 255)),
        )
        blurred = layer.filter(
            ImageFilter.GaussianBlur(max(0.5, item.blur * scale * density * 0.5))
        )
        canvas = Image.alpha_composite(canvas, blurred)

    return canvas


def should_render_shadow(mode: ElevationMode, width: int, height: int) -> bool:
    """只有阴影模式且卡片已有有效尺寸时才渲染。"""
    return mode == 'shadow' and width > 1 and height > 1


class ShadowLayer:
    """跟随卡片几何的阴影 Label；由所属视图负责创建和销毁。"""

    def __init__(
        self,
        card: tk.Misc,
        *,
        background_color: str,
        level: int = ELEVATION_1,
        mode: ElevationMode = 'shadow',
        corner_radius: int = RADIUS_MATERIAL,
        shadow_scale: float = 1.0,
        compact: bool = False,
    ) -> None:
        parent = card.master
        if parent is None:
            raise ValueError('阴影层需要卡片有父控件')

        self._card = card
        self._background_color = background_color
        self._level = normalize_elevation(level)
        self._mode = mode
        self._corner_radius = corner_radius
        self._shadow_scale = max(0.1, min(1.0, shadow_scale))
        self._compact = compact
        self._label = tk.Label(
            parent,
            bd=0,
            highlightthickness=0,
            bg=background_color,
        )
        self._label.lower()
        self._photo: ImageTk.PhotoImage | None = None
        self._job: str | None = None
        self._destroyed = False
        self._configure_binding = card.bind('<Configure>', self._on_configure, add='+')
        self._destroy_binding = card.bind('<Destroy>', self._on_destroy, add='+')
        self.refresh()

    def refresh(self) -> None:
        """按卡片当前物理几何重绘阴影；尺寸无效时隐藏。"""
        if self._destroyed:
            return
        try:
            width = self._card.winfo_width()
            height = self._card.winfo_height()
            if not should_render_shadow(self._mode, width, height):
                self._hide()
                return
            x = self._card.winfo_x()
            y = self._card.winfo_y()
            scale = ctk_adapter.get_widget_scaling(self._card)
        except tk.TclError:
            self._hide()
            return

        logical_size = (
            max(1, round(width / scale)),
            max(1, round(height / scale)),
        )
        image = shadow_image(
            logical_size,
            self._corner_radius,
            self._level,
            scale,
            self._shadow_scale,
            self._compact,
        )
        photo = ImageTk.PhotoImage(image, master=self._label)
        self._photo = photo

        margin_x = max(0, (image.width - width) // 2)
        margin_y = max(0, (image.height - height) // 2)
        with contextlib.suppress(tk.TclError):
            self._label.configure(image=photo, bg=self._background_color)
            self._label.place(
                x=x - margin_x,
                y=y - margin_y,
                width=image.width,
                height=image.height,
            )
            self._label.lower(self._card)

    def set_level(self, level: int) -> None:
        normalized = normalize_elevation(level)
        if normalized == self._level:
            return
        self._level = normalized
        self.refresh()

    def set_background_color(self, color: str) -> None:
        """更新阴影周围页面底色；不重新生成阴影图。"""
        if color == self._background_color or self._destroyed:
            return
        self._background_color = color
        with contextlib.suppress(tk.TclError):
            self._label.configure(bg=color)

    def set_mode(self, mode: ElevationMode) -> None:
        if mode == self._mode or self._destroyed:
            return
        self._mode = mode
        if mode == 'shadow':
            self.refresh()
        else:
            self._hide()

    def destroy(self) -> None:
        if self._destroyed:
            return
        self._destroyed = True
        self._cancel_job()
        for sequence, binding in (
            ('<Configure>', self._configure_binding),
            ('<Destroy>', self._destroy_binding),
        ):
            with contextlib.suppress(tk.TclError):
                self._card.unbind(sequence, binding)
        with contextlib.suppress(tk.TclError):
            self._label.destroy()
        self._photo = None

    def _on_configure(self, _event: tk.Event | None = None) -> None:
        if self._destroyed:
            return
        self._cancel_job()
        try:
            self._job = self._card.after_idle(self._run_refresh)
        except tk.TclError:
            self._job = None

    def _run_refresh(self) -> None:
        self._job = None
        self.refresh()

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is self._card:
            self.destroy()

    def _cancel_job(self) -> None:
        if self._job is None:
            return
        with contextlib.suppress(tk.TclError):
            self._card.after_cancel(self._job)
        self._job = None

    def _hide(self) -> None:
        with contextlib.suppress(tk.TclError):
            self._label.place_forget()
        self._photo = None


class ElevatedSurface(ctk.CTkFrame):
    """带阴影层的 Material 表面。

    外层预留在阴影边距，内层 ``content`` 才是卡片本体；这样父容器不会
    裁掉阴影。调用方把子控件放进 ``content``，并传入页面底色。
    """

    def __init__(
        self,
        master: tk.Misc,
        *,
        fill_color: str,
        background_color: str,
        elevation: int = ELEVATION_1,
        reserve_elevation: int | None = None,
        mode: ElevationMode = 'shadow',
        corner_radius: int = RADIUS_MATERIAL,
        shadow_scale: float = 1.0,
        compact_shadow: bool = False,
        **kwargs: object,
    ) -> None:
        margin = shadow_margin(
            reserve_elevation or elevation,
            1.0,
            shadow_scale,
            compact_shadow,
        )
        super().__init__(
            master,
            fg_color=background_color,
            corner_radius=0,
            border_width=0,
            **kwargs,
        )
        self._base_fill_color = fill_color
        self._elevation = normalize_elevation(elevation)
        self._mode = mode
        self.content = ctk.CTkFrame(
            self,
            fg_color=self._surface_fill(),
            corner_radius=corner_radius,
            border_width=0,
        )
        self.content.pack(fill="both", expand=True, padx=margin, pady=margin)
        self._shadow = ShadowLayer(
            self.content,
            background_color=background_color,
            level=elevation,
            mode=mode,
            corner_radius=corner_radius,
            shadow_scale=shadow_scale,
            compact=compact_shadow,
        )

    def _surface_fill(self) -> str:
        """返回当前模式下应显示的表面色；tonal 模式叠加海拔色阶。"""
        if self._mode == 'tonal':
            return tonal_surface_color(self._base_fill_color, self._elevation)
        return self._base_fill_color

    def set_fill_color(self, color: str) -> None:
        self._base_fill_color = color
        with contextlib.suppress(tk.TclError):
            self.content.configure(fg_color=self._surface_fill())

    def set_background_color(self, color: str) -> None:
        with contextlib.suppress(tk.TclError):
            self.configure(fg_color=color)
        self._shadow.set_background_color(color)

    def set_elevation(self, level: int) -> None:
        self._elevation = normalize_elevation(level)
        self._shadow.set_level(level)
        with contextlib.suppress(tk.TclError):
            self.content.configure(fg_color=self._surface_fill())

    def set_mode(self, mode: ElevationMode) -> None:
        self._mode = mode
        self._shadow.set_mode(mode)
        with contextlib.suppress(tk.TclError):
            self.content.configure(fg_color=self._surface_fill())

    def destroy(self) -> None:
        self._shadow.destroy()
        super().destroy()
