"""设置窗口。"""

import contextlib
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

from luker_launcher.config import config
from luker_launcher.services.version_models import (
    TargetInfo,
    UpdateProgress,
    UpdateTarget,
    VersionCheck,
)
from luker_launcher.theme import (
    PRESET_THEMES,
    ThemeColorKey,
    mix_color,
    shade_color,
    theme_elevation_mode,
)
from luker_launcher.ui.buttons import ButtonRole, apply_button_style, make_button
from luker_launcher.ui.dialogs import select_luker_path
from luker_launcher.ui.dpi import (
    discard_window_scaling,
    get_monitor_info,
    plan_window_placement,
    refit_window_to_monitor,
    sync_window_scaling,
)
from luker_launcher.ui.elevation import ELEVATION_1, ELEVATION_4, ElevatedSurface
from luker_launcher.ui.icons import SectionIcon, menu_icon, section_icon, theme_icon, window_icon
from luker_launcher.ui.motion import WindowFade
from luker_launcher.ui.scrollable_frame import _TrackedScrollableFrame
from luker_launcher.ui.switch import AnimatedSwitch
from luker_launcher.ui.theme_assets import theme_brand_icon, theme_card_image
from luker_launcher.ui.theme_cards import (
    _ThemeCardHighlight,
    bind_click_recursive,
    bind_hover_recursive,
)
from luker_launcher.ui.theme_styles import ThemeStyleRegistry, ThemeTransition
from luker_launcher.ui.tokens import (
    CHECK_SIZE,
    CONTROL_HEIGHT_MD,
    CONTROL_HEIGHT_XL,
    DELAY_BLUR_SETTINGS_MS,
    FONT_BODY,
    FONT_HEADING,
    FONT_MATERIAL_TITLE,
    FONT_SMALL,
    FONT_TITLE,
    GAP_DESCRIPTION,
    GAP_FOOTER,
    GAP_GRID,
    GAP_INLINE,
    GAP_INLINE_SM,
    GAP_RADIO,
    GAP_ROW,
    GAP_SECTION,
    GAP_SECTION_HEADER,
    GAP_TITLEBAR,
    ICON_BOX,
    ICON_THEME,
    MOTION_HOVER_INTERVAL_MS,
    MOTION_HOVER_STEPS,
    MOTION_SETTINGS_FADE_MS,
    MOTION_WINDOW_ALPHA,
    MOTION_WINDOW_FADE_START,
    PAD_ROW_X,
    RADIUS_MATERIAL,
    RADIUS_PILL,
    SEPARATOR_HEIGHT,
    SPACE_16,
    SPACE_24,
    THEME_CARD_ART_SIZE,
    THEME_CARD_COLUMNS,
    THEME_CARD_HEIGHT,
    THEME_CARD_INNER_PAD,
    THEME_CARD_PREVIEW_HEIGHT,
    TITLEBAR_SETTINGS_HEIGHT,
    WINDOW_SETTINGS_HEIGHT,
    WINDOW_SETTINGS_MARGIN,
    WINDOW_SETTINGS_WIDTH,
    WRAP_VERSION_SUMMARY,
)
from luker_launcher.ui.window_utils import (
    apply_window_rounding,
    bind_window_drag,
    get_ui_font,
    sync_window_blur,
)

SETTINGS_WIDTH = WINDOW_SETTINGS_WIDTH
SETTINGS_HEIGHT = WINDOW_SETTINGS_HEIGHT
SETTINGS_MARGIN = WINDOW_SETTINGS_MARGIN

PWA_DESCRIPTION = (
    "用 Edge 的 PWA 独立窗口打开 Luker，隐藏地址栏和标签页。\n"
    "未安装 PWA 时回退到 Edge 应用窗口；标题栏颜色跟随 Luker 主题色。"
)
CLOSE_BEHAVIOR_OPTIONS = (
    ('ask', '每次询问'),
    ('tray', '隐藏到托盘'),
    ('exit', '退出程序'),
)
BUTTON_FADE_STEPS = MOTION_HOVER_STEPS
BUTTON_FADE_INTERVAL_MS = MOTION_HOVER_INTERVAL_MS


def update_button_state_colors(
    colors: dict[str, str],
    progress: float,
) -> tuple[str, str]:
    """返回更新按钮启用/禁用过渡中的文字色和边框色。"""
    factor = max(0.0, min(1.0, progress))
    text = mix_color(colors['text_dim'], colors['accent'], factor)
    border = mix_color(colors['border'], colors['accent'], factor)
    return text, border


def apply_scroll_frame_palette(
    scroll_frame: ctk.CTkScrollableFrame,
    palette: dict[str, str],
) -> None:
    """换色时一并刷新滚动容器内部画布，避免浅/深切换残留旧底色。"""
    scroll_frame.configure(
        fg_color="transparent",
        scrollbar_button_color=palette['border'],
        scrollbar_button_hover_color=palette['accent'],
    )


class SettingsWindow(ctk.CTkToplevel):
    """设置窗口：主题、沉浸应用模式、关闭行为和 Luker 管理。"""

    def __init__(
        self,
        parent: tk.Misc,
        anchor_point: tuple[int, int] | None = None,
        on_close: Callable[[], None] | None = None,
        on_check_luker_update: Callable[[], bool] | None = None,
        on_apply_luker_update: Callable[[UpdateTarget], bool] | None = None,
        on_luker_path_changed: Callable[[], None] | None = None,
        initial_version_check: VersionCheck | None = None,
        initial_version_checking: bool = False,
    ) -> None:
        super().__init__(parent)

        self._destroyed = False
        self._on_close_callback = on_close
        self._on_check_luker_update = on_check_luker_update
        self._on_apply_luker_update = on_apply_luker_update
        self._on_luker_path_changed = on_luker_path_changed
        self._blur_job: str | None = None
        self._theme_highlights: list[_ThemeCardHighlight] = []
        self._theme_cards: dict[str, _ThemeCardHighlight] = {}
        self._theme_card_images: list[ctk.CTkImage] = []
        self._update_button_tone: float | None = None
        self._update_button_target = 0.0
        self._update_button_job: str | None = None
        self._pending_fit = False
        self._version_check: VersionCheck | None = initial_version_check
        self._update_progress: UpdateProgress | None = None
        self._version_checking = initial_version_checking
        self._update_busy = False

        self.COLORS = config.get_theme_colors()
        self._styles = ThemeStyleRegistry()
        self._theme_transition = ThemeTransition(
            self,
            apply_frame=self._apply_theme_colors,
            finish=self._finish_theme_change,
        )
        self.UI_FONT = get_ui_font()
        self._close_behavior_var = tk.StringVar(master=self, value=config.close_behavior)
        self._update_channel_var = tk.StringVar(master=self, value="release")

        self.title("设置")
        self.resizable(False, False)

        # 托盘打开时跟随点击所在显示器；其他入口回退到父窗口显示器
        monitor = (
            get_monitor_info(point=anchor_point)
            if anchor_point is not None
            else get_monitor_info(hwnd=parent.winfo_id())
        )
        scale = sync_window_scaling(self, monitor.scale)
        # 高度不足时由窗口内部的滚动区域承载
        placement = plan_window_placement(
            SETTINGS_WIDTH,
            SETTINGS_HEIGHT,
            monitor,
            scale,
            margin=SETTINGS_MARGIN,
        )
        self.geometry(placement.geometry)
        self._monitor_signature = monitor.signature()

        self.overrideredirect(True)
        self.attributes('-topmost', True)
        self.attributes('-alpha', MOTION_WINDOW_ALPHA if config.blur_enabled else 1.0)
        apply_window_rounding(self, context="设置窗口")
        self.configure(fg_color=self.COLORS['bg'])

        self._build_ui()

        self._fade = WindowFade(self)
        if config.blur_enabled:
            self._fade.start(
                MOTION_WINDOW_FADE_START,
                MOTION_WINDOW_ALPHA,
                duration_ms=MOTION_SETTINGS_FADE_MS,
            )

        self._blur_job = self.after(DELAY_BLUR_SETTINGS_MS, self._setup_blur)

        config.add_theme_change_callback(self._on_theme_change)
        config.add_blur_change_callback(self._on_blur_change)
        config.add_close_behavior_change_callback(self._on_close_behavior_config_change)

        self.bind('<Map>', self._on_map, add='+')
        self.bind('<Configure>', self._on_configure, add='+')
        self.bind('<Destroy>', self._on_destroy)
        # CTkToplevel 的标题栏换色会先 withdraw 再恢复；150% 下可能停留在
        # withdrawn，这里显式恢复一次，避免设置窗口创建后不可见。
        self.after(0, self._present)

    def _present(self) -> None:
        if self._destroyed or not self.winfo_exists():
            return
        self.deiconify()
        self.lift()

    def _on_map(self, event: tk.Event) -> None:
        # 窗口已显示时 DWM 不一定会重新取整，Map 后再补一次
        if event.widget == self and not self._destroyed:
            apply_window_rounding(self, context="设置窗口")

    def _on_configure(self, event: tk.Event) -> None:
        # 合并拖动过程中连续的 Configure 事件，空闲时只检查一次显示器
        if event.widget == self and not self._pending_fit:
            self._pending_fit = True
            self.after_idle(self._run_scheduled_fit)

    def _run_scheduled_fit(self) -> None:
        self._pending_fit = False
        self._fit_to_current_monitor()

    def _fit_to_current_monitor(self) -> None:
        """移动到不同 DPI 的显示器后重新限制尺寸和位置。"""
        if self._destroyed or not self.winfo_exists():
            return

        result = refit_window_to_monitor(
            self,
            width=SETTINGS_WIDTH,
            height=SETTINGS_HEIGHT,
            margin=SETTINGS_MARGIN,
            signature=self._monitor_signature,
        )
        if result is None:
            return
        self._monitor_signature = result.signature

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget == self:
            self._destroyed = True
            self._theme_transition.cancel()
            self._cancel_theme_highlights()
            self._cancel_update_button_fade()
            if self._blur_job is not None:
                with contextlib.suppress(tk.TclError):
                    self.after_cancel(self._blur_job)
            self._blur_job = None
            fade = self.__dict__.get('_fade')
            if fade is not None:
                fade.cancel()
            config.remove_theme_change_callback(self._on_theme_change)
            config.remove_blur_change_callback(self._on_blur_change)
            config.remove_close_behavior_change_callback(self._on_close_behavior_config_change)
            discard_window_scaling(self)
            if self._on_close_callback is not None:
                self._on_close_callback()

    def _cancel_theme_highlights(self) -> None:
        for highlight in self._theme_highlights:
            highlight.cancel()
        self._theme_highlights.clear()

    def _cancel_update_button_fade(self) -> None:
        if self._update_button_job is not None:
            with contextlib.suppress(tk.TclError):
                self.after_cancel(self._update_button_job)
            self._update_button_job = None

    def _apply_update_button_tone(self) -> None:
        tone = self._update_button_tone
        if tone is None:
            return
        text, border = update_button_state_colors(self.COLORS, tone)
        with contextlib.suppress(tk.TclError):
            apply_button_style(
                self._update_button,
                text_color=text,
                text_color_disabled=text,
                border_color=border,
            )

    def _set_update_button_enabled(self, enabled: bool) -> None:
        target = 1.0 if enabled else 0.0
        if self._update_button_tone is None:
            self._update_button_tone = target
            self._update_button_target = target
            self._apply_update_button_tone()
            return

        self._update_button_target = target
        self._apply_update_button_tone()
        if self._update_button_job is None and self._update_button_tone != target:
            try:
                self._update_button_job = self.after(0, self._tick_update_button)
            except tk.TclError:
                self._update_button_job = None

    def _tick_update_button(self) -> None:
        self._update_button_job = None
        tone = self._update_button_tone
        if self._destroyed or tone is None:
            return
        try:
            if not self._update_button.winfo_exists():
                return
        except tk.TclError:
            return

        target = self._update_button_target
        step = 1.0 / BUTTON_FADE_STEPS
        if tone < target:
            tone = min(target, tone + step)
        elif tone > target:
            tone = max(target, tone - step)
        self._update_button_tone = tone
        self._apply_update_button_tone()

        if tone != target:
            try:
                self._update_button_job = self.after(
                    BUTTON_FADE_INTERVAL_MS,
                    self._tick_update_button,
                )
            except tk.TclError:
                self._update_button_job = None

    def is_alive(self) -> bool:
        """窗口是否仍存在，供主窗口复用单例前检查。"""
        if self._destroyed:
            return False
        try:
            return bool(self.winfo_exists())
        except tk.TclError:
            return False

    def _setup_blur(self) -> None:
        self._blur_job = None
        if self._destroyed:
            return
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        fade = self.__dict__.get('_fade')
        if fade is not None:
            fade.cancel()
        sync_window_blur(
            self,
            self.COLORS['bg'],
            enabled=config.blur_enabled,
            window_alpha=MOTION_WINDOW_ALPHA,
            tint_alpha=0xEE,
            context="设置窗口",
        )

    def _on_blur_change(self, enabled: bool) -> None:
        if self._destroyed:
            return
        switch = self.__dict__.get('blur_switch')
        if switch is not None:
            with contextlib.suppress(tk.TclError):
                if enabled:
                    switch.select()
                else:
                    switch.deselect()
        self._setup_blur()

    def _on_theme_change(self, new_colors: dict[str, str]) -> None:
        if self._destroyed:
            return
        self._theme_transition.start(self.COLORS, new_colors)

    def _apply_theme_colors(self, palette: dict[str, str]) -> None:
        self.COLORS = palette
        with contextlib.suppress(tk.TclError):
            self.configure(fg_color=palette['bg'])
        self._styles.apply(palette)
        self._render_luker_state()
        self._apply_update_button_tone()

    def _finish_theme_change(self) -> None:
        if self._destroyed:
            return
        for theme_id, highlight in self._theme_cards.items():
            highlight.set_selected(theme_id == config.theme_name)
        self._sync_blur_switch()
        self._cancel_blur_job()
        self._setup_blur()

    def _bind_theme(self, widget: tk.Misc, **options: ThemeColorKey) -> None:
        self._styles.bind(widget, **options)

    def _register_button(self, widget: tk.Misc, role: ButtonRole) -> None:
        self._styles.register_button(widget, role)

    def _make_label(
        self,
        parent: tk.Misc,
        text: str,
        *,
        color: ThemeColorKey,
        size: int = FONT_BODY,
        bold: bool = False,
        **kwargs: object,
    ) -> ctk.CTkLabel:
        label = ctk.CTkLabel(
            parent,
            text=text,
            text_color=self.COLORS[color],
            font=ctk.CTkFont(
                family=self.UI_FONT,
                size=size,
                weight='bold' if bold else 'normal',
            ),
            **kwargs,
        )
        self._bind_theme(label, text_color=color)
        return label

    def _make_radio(self, parent: tk.Misc, **kwargs: object) -> ctk.CTkRadioButton:
        radio = ctk.CTkRadioButton(
            parent,
            text_color=self.COLORS['text'],
            fg_color=self.COLORS['accent'],
            hover_color=shade_color(self.COLORS['accent'], 0.85),
            border_color=self.COLORS['border'],
            **kwargs,
        )

        def apply_radio(palette: dict[str, str], widget: ctk.CTkRadioButton = radio) -> None:
            widget.configure(
                text_color=palette['text'],
                fg_color=palette['accent'],
                hover_color=shade_color(palette['accent'], 0.85),
                border_color=palette['border'],
            )

        self._styles.register(apply_radio)
        return radio

    def _sync_blur_switch(self) -> None:
        switch = self.__dict__.get('blur_switch')
        if switch is None:
            return
        available = config.blur_available
        switch.set_immediate(config.blur_enabled)
        switch.configure(state='normal' if available else 'disabled')
        label = self.__dict__.get('_blur_label')
        if label is not None:
            label.configure(text_color=self.COLORS['text_dim' if available else 'text_muted'])

    def _cancel_blur_job(self) -> None:
        if self._blur_job is not None:
            with contextlib.suppress(tk.TclError):
                self.after_cancel(self._blur_job)
            self._blur_job = None

    def _build_ui(self) -> None:
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=SPACE_16, pady=SPACE_16)

        self._build_titlebar(main)

        scroll_frame = _TrackedScrollableFrame(
            main,
            fg_color="transparent",
            scrollbar_button_color=self.COLORS['border'],
            scrollbar_button_hover_color=self.COLORS['accent'],
        )
        scroll_frame.pack(fill="both", expand=True, pady=(0, GAP_FOOTER))
        self._scroll_frame = scroll_frame
        self._styles.register(lambda palette: apply_scroll_frame_palette(scroll_frame, palette))

        self._build_theme_section(scroll_frame)

        self._build_pwa_section(scroll_frame)

        self._build_close_behavior_section(scroll_frame)

        self._build_luker_section(scroll_frame)

        self._build_footer(main)

    def _build_titlebar(self, parent: tk.Misc) -> None:
        bar = ctk.CTkFrame(parent, fg_color="transparent", height=TITLEBAR_SETTINGS_HEIGHT)
        bar.pack(fill="x", pady=(0, GAP_TITLEBAR))
        bar.pack_propagate(False)

        bind_window_drag(self, bar)

        title = ctk.CTkFrame(bar, fg_color="transparent")
        title.pack(side="left", padx=GAP_GRID, pady=GAP_SECTION)
        bind_window_drag(self, title)
        icon_label = ctk.CTkLabel(
            title,
            text="",
            image=section_icon('settings', self.COLORS['text_dim']),
        )
        icon_label.pack(side="left", padx=(0, GAP_INLINE))
        self._styles.register(
            lambda palette: icon_label.configure(
                image=section_icon('settings', palette['text_dim'])
            )
        )
        label = self._make_label(title, "设置", color='text', size=FONT_MATERIAL_TITLE)
        label.pack(side="left")

        close_button = make_button(
            bar,
            'ghost',
            self.COLORS,
            text="",
            image=window_icon('close', self.COLORS['text_dim']),
            width=40,
            height=40,
            corner_radius=RADIUS_MATERIAL,
            font_family=self.UI_FONT,
            font_size=FONT_HEADING,
            font_weight='bold',
            command=self.destroy,
        )
        close_button.pack(side="right", padx=PAD_ROW_X)
        self._register_button(close_button, 'ghost')
        self._styles.register(
            lambda palette: close_button.configure(image=window_icon('close', palette['text_dim']))
        )

    def _make_switch(
        self,
        parent: tk.Misc,
        *,
        text: str,
        command: Callable[[], None],
        selected: bool,
        font_size: int = FONT_BODY,
    ) -> AnimatedSwitch:
        """创建统一配色、带平滑切换动画的开关。"""
        switch = AnimatedSwitch(
            parent,
            colors=self.COLORS,
            text=text,
            font=ctk.CTkFont(family=self.UI_FONT, size=font_size),
            command=command,
            selected=selected,
        )
        self._styles.register(switch.apply_colors)
        return switch

    def _create_switch_row(
        self,
        parent: tk.Misc,
        title: str,
        command: Callable[[], None],
        selected: bool,
        icon: SectionIcon = 'globe',
    ) -> AnimatedSwitch:
        """创建“标题 + 右侧开关”的 section 头部。"""
        header = ctk.CTkFrame(parent, fg_color="transparent")
        header.pack(fill="x", pady=(0, GAP_SECTION_HEADER))
        self._make_section_heading(header, icon, title).pack(side="left")
        switch = self._make_switch(header, text="", command=command, selected=selected)
        switch.pack(side="right")
        return switch

    def _create_section(self, parent: tk.Misc) -> tuple[ElevatedSurface, ctk.CTkFrame]:
        """创建 Material 海拔分区表面和内容区。"""
        section = ElevatedSurface(
            parent,
            fill_color=self.COLORS['card'],
            background_color=self.COLORS['bg'],
            elevation=ELEVATION_1,
            corner_radius=RADIUS_MATERIAL,
            mode=theme_elevation_mode(config.theme_name),
        )
        section.pack(fill="x", pady=(0, SPACE_24))

        def apply_section(palette: dict[str, str], surface: ElevatedSurface = section) -> None:
            surface.set_fill_color(palette['card'])
            surface.set_background_color(palette['bg'])
            surface.set_mode(theme_elevation_mode(config.theme_name))

        self._styles.register(apply_section)
        inner = ctk.CTkFrame(section.content, fg_color="transparent")
        inner.pack(fill="x", padx=SPACE_16, pady=SPACE_16)
        return section, inner

    def _make_section_heading(self, parent: tk.Misc, kind: SectionIcon, text: str) -> ctk.CTkFrame:
        heading = ctk.CTkFrame(parent, fg_color="transparent")
        icon_label = ctk.CTkLabel(
            heading,
            text="",
            image=section_icon(kind, self.COLORS['text_dim']),
        )
        icon_label.pack(side="left", padx=(0, GAP_INLINE))

        def apply_icon(palette: dict[str, str], widget: ctk.CTkLabel = icon_label) -> None:
            widget.configure(image=section_icon(kind, palette['text_dim']))

        self._styles.register(apply_icon)
        label = self._make_label(heading, text, color='text', size=FONT_TITLE, bold=True)
        label.pack(side="left")
        return heading

    def _create_path_row(
        self,
        parent: tk.Misc,
        current_value: str,
        command: Callable[[], None],
    ) -> tuple[ctk.CTkLabel, ctk.CTkButton]:
        """创建“路径显示 + 选择按钮”行，返回路径标签和按钮。"""
        path_row = ctk.CTkFrame(parent, fg_color="transparent")
        path_row.pack(fill="x")

        path_display = ctk.CTkFrame(
            path_row,
            fg_color="transparent",
            corner_radius=RADIUS_MATERIAL,
            border_width=1,
            border_color=self.COLORS['border'],
            height=40,
        )
        path_display.pack(side="left", fill="x", expand=True, padx=(0, GAP_INLINE))
        path_display.pack_propagate(False)
        self._bind_theme(path_display, border_color='border')

        value_label = self._make_label(
            path_display,
            current_value,
            color='text_muted',
            size=FONT_BODY,
            anchor="w",
        )
        value_label.pack(fill="x", padx=PAD_ROW_X, pady=10)

        button = make_button(
            path_row,
            'secondary',
            self.COLORS,
            text="选择",
            image=menu_icon('folder', self.COLORS['text'], size=14),
            compound='left',
            font_family=self.UI_FONT,
            font_size=FONT_BODY,
            height=40,
            width=88,
            command=command,
        )
        button.pack(side="right")
        self._register_button(button, 'secondary')
        self._styles.register(
            lambda palette: button.configure(image=menu_icon('folder', palette['text'], size=14))
        )
        return value_label, button

    def _build_theme_section(self, parent: tk.Misc) -> None:
        _section, inner = self._create_section(parent)
        header = ctk.CTkFrame(inner, fg_color="transparent")
        header.pack(fill="x", pady=(0, GAP_SECTION_HEADER))

        self._make_section_heading(header, 'theme', '主题颜色').pack(side="left")

        self.blur_switch = self._make_switch(
            header,
            text="",
            command=self._on_blur_toggle,
            selected=config.blur_enabled,
            font_size=FONT_SMALL,
        )
        self.blur_switch.pack(side="right")
        self._blur_label = self._make_label(
            header,
            "毛玻璃",
            color='text_dim',
            size=FONT_SMALL,
        )
        self._blur_label.pack(side="right", padx=(0, GAP_INLINE))
        self._blur_label.bind('<Button-1>', self._on_blur_label_click)
        self._sync_blur_switch()

        grid = ctk.CTkFrame(inner, fg_color="transparent")
        grid.pack(fill="x")

        current_theme = config.theme_name

        row = 0
        col = 0
        for theme_id, colors in PRESET_THEMES.items():
            container = ctk.CTkFrame(
                grid,
                fg_color="transparent",
                height=THEME_CARD_HEIGHT,
            )
            container.grid(row=row, column=col, padx=GAP_GRID, pady=GAP_GRID, sticky="nsew")
            container.grid_propagate(False)
            container.rowconfigure(0, weight=1)
            container.columnconfigure(0, weight=1)
            card = self._create_theme_card(
                container,
                theme_id,
                colors,
                current_theme == theme_id,
            )
            card.grid(row=0, column=0, sticky="nsew")

            col += 1
            if col >= THEME_CARD_COLUMNS:
                col = 0
                row += 1

        for i in range(THEME_CARD_COLUMNS):
            grid.columnconfigure(i, weight=1)

    def _create_theme_card(
        self,
        parent: tk.Misc,
        theme_id: str,
        colors: dict[str, str],
        is_selected: bool,
    ) -> ElevatedSurface:
        surface = ElevatedSurface(
            parent,
            fill_color=colors['card'],
            background_color=self.COLORS['card'],
            elevation=ELEVATION_1,
            reserve_elevation=ELEVATION_4,
            compact_shadow=True,
            corner_radius=RADIUS_MATERIAL,
            mode=theme_elevation_mode(config.theme_name),
        )
        card = surface.content
        card.configure(
            border_width=2,
            border_color=colors['accent'] if is_selected else colors['border'],
        )

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(
            fill="both",
            expand=True,
            padx=THEME_CARD_INNER_PAD,
            pady=THEME_CARD_INNER_PAD,
        )

        self._build_theme_card_header(inner, theme_id, colors)
        art = theme_card_image(colors)
        if art is not None:
            self._build_theme_card_art(inner, art)

        highlight = _ThemeCardHighlight(
            self,
            card,
            colors,
            is_selected,
            surface=surface,
        )
        self._theme_highlights.append(highlight)
        self._theme_cards[theme_id] = highlight
        bind_click_recursive(card, lambda _event: self._select_theme(theme_id))
        bind_hover_recursive(card, highlight.enter, highlight.leave)

        def apply_theme_card(palette: dict[str, str], surface: ElevatedSurface = surface) -> None:
            surface.set_background_color(palette['card'])
            surface.set_mode(theme_elevation_mode(config.theme_name))

        self._styles.register(apply_theme_card)
        return surface

    def _build_theme_card_header(
        self,
        parent: tk.Misc,
        theme_id: str,
        colors: dict[str, str],
    ) -> None:
        header = ctk.CTkFrame(parent, fg_color="transparent")
        header.pack(fill="x", pady=(0, GAP_ROW))

        brand = theme_brand_icon(PRESET_THEMES[theme_id])
        if brand is not None:
            image = ctk.CTkImage(
                light_image=brand,
                dark_image=brand,
                size=(ICON_THEME, ICON_THEME),
            )
        else:
            image = theme_icon(colors['icon'], colors['accent'])

        ctk.CTkLabel(
            header,
            image=image,
            text="",
            width=ICON_BOX,
            height=ICON_BOX,
        ).pack(side="left")

        ctk.CTkLabel(
            header,
            text=colors['short_name'],
            font=ctk.CTkFont(family=self.UI_FONT, size=FONT_HEADING, weight="bold"),
            text_color=colors['text'],
            height=ICON_BOX,
        ).pack(side="left", padx=(GAP_GRID, 0))

    def _build_theme_card_art(
        self,
        parent: tk.Misc,
        image: Image.Image,
    ) -> None:
        preview = ctk.CTkFrame(
            parent,
            fg_color="transparent",
            height=THEME_CARD_PREVIEW_HEIGHT,
        )
        preview.pack(fill="x", pady=(0, GAP_INLINE_SM))
        preview.pack_propagate(False)

        ctk_image = ctk.CTkImage(
            light_image=image,
            dark_image=image,
            size=(THEME_CARD_ART_SIZE, THEME_CARD_ART_SIZE),
        )
        self._theme_card_images.append(ctk_image)
        label = ctk.CTkLabel(
            preview,
            text="",
            image=ctk_image,
            fg_color="transparent",
        )
        label.place(relx=0.5, rely=0.5, anchor="center")

    def _select_theme(self, theme_id: str) -> None:
        if theme_id in PRESET_THEMES and theme_id != config.theme_name:
            config.theme_name = theme_id

    def _on_blur_toggle(self) -> None:
        if self.blur_switch is None:
            return
        config.blur_enabled = self.blur_switch.get() == 1
        self.update()

    def _on_blur_label_click(self, _event: tk.Event | None = None) -> None:
        if config.blur_available and self.blur_switch is not None:
            self.blur_switch.toggle()

    def _build_pwa_section(self, parent: tk.Misc) -> None:
        """构建沉浸应用模式开关区域。"""
        _section, inner = self._create_section(parent)
        self.pwa_switch = self._create_switch_row(
            inner,
            "沉浸应用模式",
            self._on_pwa_toggle,
            config.use_pwa_mode,
        )

        self._make_label(
            inner,
            PWA_DESCRIPTION,
            color='text_muted',
            size=FONT_SMALL,
            justify="left",
        ).pack(anchor="w")

    def _on_pwa_toggle(self) -> None:
        config.use_pwa_mode = self.pwa_switch.get() == 1

    def _build_close_behavior_section(self, parent: tk.Misc) -> None:
        """构建关闭窗口行为选择区域。"""
        _section, inner = self._create_section(parent)

        self._make_section_heading(inner, 'close_behavior', "当关闭日志窗口时").pack(
            anchor="w", pady=(0, GAP_DESCRIPTION)
        )

        self._close_behavior_var.set(config.close_behavior)
        row = ctk.CTkFrame(inner, fg_color="transparent")
        row.pack(fill="x")

        for value, label in CLOSE_BEHAVIOR_OPTIONS:
            radio = self._make_radio(
                row,
                text=label,
                value=value,
                variable=self._close_behavior_var,
                command=lambda value=value: self._on_close_behavior_change(value),
                width=128,
                font=ctk.CTkFont(family=self.UI_FONT, size=FONT_SMALL),
                radiobutton_width=CHECK_SIZE,
                radiobutton_height=CHECK_SIZE,
                corner_radius=RADIUS_PILL,
                border_width_unchecked=2,
                border_width_checked=6,
            )
            radio.pack(side="left", padx=(0, GAP_RADIO))

    def _on_close_behavior_change(self, value: str) -> None:
        config.close_behavior = value

    def _on_close_behavior_config_change(self, value: str) -> None:
        if self._destroyed:
            return
        variable = getattr(self, '_close_behavior_var', None)
        if variable is not None:
            variable.set(value)

    def _build_luker_section(self, parent: tk.Misc) -> None:
        _section, inner = self._create_section(parent)

        self._make_section_heading(inner, 'folder', "Luker 管理").pack(
            anchor="w", pady=(0, GAP_DESCRIPTION)
        )

        self._make_label(
            inner,
            "启动路径",
            color='text_dim',
            size=FONT_BODY,
            bold=True,
        ).pack(anchor="w", pady=(0, GAP_GRID))

        self.path_label, self.path_button = self._create_path_row(
            inner,
            config.luker_path or "未设置",
            self._select_path,
        )

        separator = ctk.CTkFrame(inner, height=SEPARATOR_HEIGHT, fg_color=self.COLORS['border'])
        separator.pack(fill="x", pady=GAP_SECTION)
        self._bind_theme(separator, fg_color='border')

        self._make_label(
            inner,
            "版本管理",
            color='text_dim',
            size=FONT_BODY,
            bold=True,
        ).pack(anchor="w", pady=(0, GAP_GRID))

        self._current_label = self._make_label(
            inner,
            "",
            color='text_dim',
            size=FONT_SMALL,
            justify="left",
            anchor="w",
            wraplength=WRAP_VERSION_SUMMARY,
        )
        self._current_label.pack(fill="x", pady=(0, GAP_ROW))

        self._release_summary = self._create_version_choice(
            inner,
            "release",
            "最新发行版",
        )
        self._commit_summary = self._create_version_choice(
            inner,
            "commit",
            "最新提交",
        )

        actions = ctk.CTkFrame(inner, fg_color="transparent")
        actions.pack(fill="x", pady=(GAP_DESCRIPTION, 0))

        self._check_button = make_button(
            actions,
            'secondary',
            self.COLORS,
            text="检查更新",
            width=100,
            height=CONTROL_HEIGHT_MD,
            font_family=self.UI_FONT,
            font_size=FONT_SMALL,
            command=self._on_check_update,
        )
        self._check_button.pack(side="left")
        self._register_button(self._check_button, 'secondary')

        self._update_button = make_button(
            actions,
            'outline',
            self.COLORS,
            text="更新",
            width=190,
            height=CONTROL_HEIGHT_MD,
            font_family=self.UI_FONT,
            font_size=FONT_SMALL,
            command=self._on_apply_update,
            state="disabled",
        )
        self._update_button.pack(side="right")
        self._register_button(self._update_button, 'outline')

        self._status_font = ctk.CTkFont(family=self.UI_FONT, size=FONT_SMALL)
        self._status_font_bold = ctk.CTkFont(
            family=self.UI_FONT,
            size=FONT_SMALL,
            weight="bold",
        )
        self._version_status = ctk.CTkLabel(
            inner,
            text="",
            font=self._status_font,
            text_color=self.COLORS['text_muted'],
            justify="left",
            anchor="w",
            wraplength=WRAP_VERSION_SUMMARY,
        )
        self._version_status.pack(fill="x", pady=(GAP_ROW, 0))

        self._render_luker_state()

    def _create_version_choice(
        self,
        parent: tk.Misc,
        value: str,
        label: str,
    ) -> ctk.CTkLabel:
        """创建“单选项 + 一行版本摘要”，返回摘要标签。"""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(0, GAP_INLINE_SM))

        radio = self._make_radio(
            row,
            text=label,
            value=value,
            variable=self._update_channel_var,
            command=self._on_update_channel_change,
            width=110,
            font=ctk.CTkFont(family=self.UI_FONT, size=FONT_SMALL),
            radiobutton_width=CHECK_SIZE,
            radiobutton_height=CHECK_SIZE,
            corner_radius=RADIUS_PILL,
            border_width_unchecked=2,
            border_width_checked=6,
        )
        radio.pack(side="left")
        if value == "release":
            self._release_radio = radio
        else:
            self._commit_radio = radio

        summary = self._make_label(
            row,
            "尚未检查",
            color='text_muted',
            size=FONT_SMALL,
            justify="left",
            anchor="w",
            wraplength=400,
        )
        summary.pack(side="left", padx=(8, 0), fill="x", expand=True)
        return summary

    def _render_luker_state(self) -> None:
        if self._destroyed:
            return

        busy = self._version_checking or self._update_busy
        state = "disabled" if busy else "normal"
        self.path_button.configure(state=state)
        self._release_radio.configure(state=state)
        self._commit_radio.configure(state=state)
        self._check_button.configure(
            state="disabled" if busy or self._on_check_luker_update is None else "normal",
            text="检查中..." if self._version_checking else "检查更新",
        )

        self._current_label.configure(text=self._current_text())
        check = self._version_check
        release = check.release if check is not None else None
        commit = check.commit if check is not None else None
        self._release_summary.configure(text=self._summary_text(release))
        self._commit_summary.configure(text=self._summary_text(commit))

        target = self._selected_target()
        can_update = bool(
            target is not None
            and target.actionable
            and not busy
            and self._on_apply_luker_update is not None
        )
        self._set_update_button_enabled(can_update)
        self._update_button.configure(
            state="normal" if can_update else "disabled",
            text=self._update_button_text(target),
        )
        emphasize = (
            self._update_progress is None
            and not self._version_checking
            and self._status_emphasis(target)
        )
        self._version_status.configure(
            text=self._status_text(target),
            text_color=self._status_color(target),
            font=self._status_font_bold if emphasize else self._status_font,
        )

    def _selected_target(self) -> TargetInfo | None:
        check = self._version_check
        if check is None:
            return None
        if self._update_channel_var.get() == "commit":
            return check.commit
        return check.release

    @staticmethod
    def _status_emphasis(target: TargetInfo | None) -> bool:
        """有可用的新版本或需要回退时，加粗状态提示。"""
        return bool(target is not None and (target.relation == "behind" or target.downgrade))

    def _current_text(self) -> str:
        check = self._version_check
        if check is None:
            return "当前版本：尚未检查"
        local = check.local
        if local.error:
            return f"当前版本：无法读取（{local.error}）"

        sha = local.short_head or (local.head[:7] if local.head else "")
        parts = []
        if local.current_tag:
            parts.append(f"Tag {local.current_tag}")
        if sha:
            parts.append(f"提交 {sha}")
        if local.date:
            parts.append(local.date)
        version = " · ".join(parts) or "未知"
        lines = [f"当前版本：{version}"]
        if local.dirty:
            lines.append("存在未提交的跟踪文件修改，更新已禁用。")
        if not local.path_matches:
            lines.append("Luker 路径已更改，请先重启应用新路径。")
        return "\n".join(lines)

    @staticmethod
    def _summary_text(target: TargetInfo | None) -> str:
        if target is None:
            return "尚未检查"
        commit = target.commit
        if target.kind == "release":
            tag = target.tag or target.label
            published = target.published_at or "未知"
            return f"{tag} · 发布于 {published} · 提交 {commit.short_sha}"
        return f"提交于 {commit.date or '未知'} · {commit.short_sha}"

    def _update_button_text(self, target: TargetInfo | None) -> str:
        if target is None:
            return "更新"
        if not target.actionable:
            if target.relation == "up_to_date":
                return "已是最新"
            return "当前不可更新"
        if target.downgrade:
            return f"回退到 {target.label}"
        if target.kind == "commit":
            return "更新到最新提交"
        return f"更新到 {target.label}"

    def _status_text(self, target: TargetInfo | None) -> str:
        if self._version_checking:
            return "正在检查更新..."
        if self._update_progress is not None:
            return self._update_progress.message
        check = self._version_check
        if check is None:
            return ""
        if check.error and target is None:
            return check.error
        if check.local.error:
            return check.local.error
        if target is None:
            return check.error or "没有可用的版本信息。"
        if self._on_check_luker_update is None:
            return "版本管理未连接启动器。"
        return target.status

    def _status_color(self, target: TargetInfo | None) -> str:
        if self._update_progress is not None:
            return {
                "info": self.COLORS['text_muted'],
                "success": self.COLORS['success'],
                "warning": self.COLORS['warning'],
                "error": self.COLORS['error'],
            }.get(self._update_progress.level, self.COLORS['text_muted'])
        if self._version_checking:
            return self.COLORS['text_muted']
        check = self._version_check
        if check is None:
            return self.COLORS['text_muted']
        if check.error and target is None:
            return self.COLORS['error']
        if check.local.error:
            return self.COLORS['error']
        if target is None:
            return self.COLORS['text_muted']
        if target.downgrade:
            return self.COLORS['warning']
        if target.actionable:
            return self.COLORS['text_muted']
        if target.relation == "up_to_date":
            return self.COLORS['success']
        if target.relation in ("ahead", "unknown"):
            return self.COLORS['warning']
        if target.relation == "diverged":
            return self.COLORS['error']
        if check.error:
            return self.COLORS['warning']
        return self.COLORS['error']

    def _on_update_channel_change(self) -> None:
        self._render_luker_state()

    def _on_check_update(self) -> None:
        if self._version_checking or self._update_busy:
            return
        if self._on_check_luker_update is None:
            self._update_progress = UpdateProgress(
                "error",
                "版本管理未连接启动器。",
                "warning",
                False,
            )
            self._render_luker_state()
            return

        self._version_checking = True
        self._update_progress = None
        self._render_luker_state()
        if not self._on_check_luker_update():
            self._version_checking = False
            self._update_progress = UpdateProgress(
                "error",
                "暂时无法检查版本，请稍后再试。",
                "warning",
                False,
            )
            self._render_luker_state()

    def set_version_check(self, check: VersionCheck) -> None:
        """接收后台检查结果；主题重建后仍按该结果渲染。"""
        if self._destroyed:
            return
        self._version_checking = False
        self._version_check = check
        self._update_progress = None
        self._render_luker_state()

    def set_update_progress(self, progress: UpdateProgress) -> None:
        """接收更新阶段和最终结果。"""
        if self._destroyed:
            return
        self._update_progress = progress
        self._update_busy = progress.busy
        if not progress.busy and progress.stage in ("done", "error"):
            # 更新后当前版本可能已变化，强制重新检查，避免继续显示旧目标
            self._version_check = None
        self._render_luker_state()

    def _on_apply_update(self) -> None:
        if self._update_busy or self._version_checking:
            return
        target = self._selected_target()
        if target is None or not target.actionable:
            return
        if self._on_apply_luker_update is None:
            return

        if target.kind == "commit" and target.relation == "up_to_date":
            text = (
                f"将提交 {target.commit.short_sha} 切回默认分支 {target.branch}，无需重装依赖。\n"
                "如果 Luker 正在运行，会先停止并在切换后重启。\n是否继续？"
            )
        elif target.downgrade:
            text = (
                f"当前已包含 {target.label}，领先 {target.ahead} 个提交。\n"
                f"更新会回退代码到 {target.label}，并重新安装依赖。\n"
                "更新完成后，如果 Luker 原本在运行会自动重启。\n是否继续？"
            )
        else:
            text = (
                f"将停止 Luker，更新到 {target.label} 并安装依赖。\n"
                "更新完成后，如果 Luker 原本在运行会自动重启。\n是否继续？"
            )
        if not messagebox.askyesno("更新 Luker", text, parent=self):
            return

        update_target = UpdateTarget(
            kind=target.kind,
            label=target.label,
            sha=target.commit.sha,
            tag=target.tag,
            branch=target.branch,
        )
        self._update_busy = True
        self._update_progress = UpdateProgress(
            "preparing",
            "正在准备更新...",
            "info",
            True,
        )
        self._render_luker_state()
        if not self._on_apply_luker_update(update_target):
            self._update_busy = False
            self._update_progress = UpdateProgress(
                "error",
                "更新未启动，请稍后再试。",
                "warning",
                False,
            )
            self._render_luker_state()

    def _select_path(self) -> None:
        path = select_luker_path(self)
        if path:
            self.path_label.configure(text=path)
            self._version_check = None
            self._update_progress = None
            self._version_checking = False
            self._update_busy = False
            if self._on_luker_path_changed is not None:
                self._on_luker_path_changed()
            self._render_luker_state()

    def _build_footer(self, parent: tk.Misc) -> None:
        footer = ctk.CTkFrame(parent, fg_color="transparent")
        footer.pack(fill="x", pady=(GAP_ROW, 0))

        done_button = make_button(
            footer,
            'primary',
            self.COLORS,
            text="完成",
            font_family=self.UI_FONT,
            height=CONTROL_HEIGHT_XL,
            width=120,
            command=self.destroy,
        )
        done_button.pack(side="right")
        self._register_button(done_button, 'primary')
