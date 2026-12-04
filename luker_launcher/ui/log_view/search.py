"""日志搜索结果状态与搜索框。"""

import contextlib
import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from luker_launcher.theme import mix_color
from luker_launcher.ui.buttons import ButtonRole, apply_button_style, button_colors, make_button
from luker_launcher.ui.icons import toolbar_icon
from luker_launcher.ui.tokens import (
    CONTROL_HEIGHT_MD,
    CONTROL_HEIGHT_XS,
    COUNT_LABEL_WIDTH,
    FONT_BODY,
    FONT_CAPTION,
    FONT_NAV,
    GAP_GRID,
    GAP_HAIRLINE,
    GAP_INLINE,
    GAP_INLINE_SM,
    HINT_SIZE,
    ICON_BOX,
    RADIUS_MATERIAL,
)

MAX_SEARCH_RESULTS = 5000
SEARCH_DEBOUNCE_MS = 250
SEARCH_HINT_TEXT = "搜索日志（Ctrl+F）"
# 与 log.display 写入的 "[HH:MM:SS] " 前缀保持一致
TIMESTAMP_PREFIX_LENGTH = 11
# log.display 用 40 个 ─ 作为时间分隔线
SEPARATOR_LENGTH = 40


def decorative_skip_target(textbox: tk.Text, pos: str) -> str | None:
    """匹配落在时间戳或分隔线内时，返回应跳到的正文位置。"""
    line, separator, column_text = pos.partition(".")
    if not separator:
        return None
    column_text = column_text.partition("+")[0]
    try:
        column = int(column_text)
    except ValueError:
        return None

    if column < TIMESTAMP_PREFIX_LENGTH:
        prefix = textbox.get(f"{line}.0", f"{line}.{TIMESTAMP_PREFIX_LENGTH}")
        if (
            len(prefix) == TIMESTAMP_PREFIX_LENGTH
            and prefix[0] == "["
            and prefix[9] == "]"
            and prefix[10] == " "
        ):
            return f"{line}.{TIMESTAMP_PREFIX_LENGTH}"

    if column < SEPARATOR_LENGTH and textbox.get(f"{line}.0", f"{line}.1") == "─":
        try:
            return f"{int(line) + 1}.0"
        except ValueError:
            return None
    return None


class LogSearch:
    """负责搜索结果、当前选中项和高亮标签，不负责输入防抖。"""

    def __init__(
        self,
        get_textbox: Callable[[], tk.Text],
        count_label: ctk.CTkLabel,
        nav_frame: ctk.CTkFrame,
        get_colors: Callable[[], dict[str, str]],
        on_state_change: Callable[[bool], None] | None = None,
    ) -> None:
        self._get_textbox = get_textbox
        self._count_label = count_label
        self._nav_frame = nav_frame
        self._get_colors = get_colors
        self._on_state_change = on_state_change
        self.results: list[tuple[str, str]] = []
        self.current_index = -1
        self.truncated = False
        self._count_text = ""
        self._count_warning = False

    def clear_state(self) -> None:
        """清除高亮、结果和导航状态。"""
        self._clear_highlights()
        self.results = []
        self.current_index = -1
        self.truncated = False
        self._nav_frame.pack_forget()
        self._update_count("")
        self._notify_state()

    def refresh_colors(self) -> None:
        """主题切换后重配高亮标签，保留已有搜索结果。"""
        self._configure_highlight_tags()
        self._update_count(self._count_text, self._count_warning)

    def perform(self, search_text: str, preserve_current: bool = False) -> None:
        """执行搜索并高亮全部结果；实时刷新时可保留当前结果和视口。"""
        tb = self._get_textbox()
        previous = None
        if 0 <= self.current_index < len(self.results):
            previous = self.results[self.current_index]

        self._clear_highlights()
        self._configure_highlight_tags()

        self.results = []
        self.truncated = False
        start_pos = "1.0"

        while len(self.results) < MAX_SEARCH_RESULTS:
            pos = self._next_match(tb, search_text, start_pos)
            if not pos:
                break

            end_pos = f"{pos}+{len(search_text)}c"
            self.results.append((pos, end_pos))
            tb.tag_add('search_highlight', pos, end_pos)
            start_pos = end_pos

        if len(self.results) >= MAX_SEARCH_RESULTS:
            # 达到上限后再看一眼是否还有匹配，用于显示截断标记
            self.truncated = bool(self._next_match(tb, search_text, start_pos))

        if self.results:
            if preserve_current:
                self.current_index = 0
                if previous is not None:
                    with contextlib.suppress(ValueError):
                        self.current_index = self.results.index(previous)
                self._show_current(scroll=False)
            else:
                self.current_index = 0
                self.highlight_current()
        else:
            self.current_index = -1
            self._update_count("0/0", warning=True)
            self._notify_state()

    def adjust(self, removed_lines: int) -> None:
        """文本头部被裁剪后，同步平移已保存的搜索结果位置。"""
        if not self.results:
            return

        adjusted = []
        removed_before_current = 0
        for index, (start, end) in enumerate(self.results):
            start_line, start_col = map(int, start.split("."))
            end_base, sep, end_offset = end.partition("+")
            end_line, end_col = map(int, end_base.split("."))
            start_line -= removed_lines
            end_line -= removed_lines
            if start_line >= 1:
                new_end = f"{end_line}.{end_col}"
                if sep:
                    new_end += f"+{end_offset}"
                adjusted.append((f"{start_line}.{start_col}", new_end))
            elif index < self.current_index:
                removed_before_current += 1

        self.results = adjusted
        if adjusted:
            new_index = self.current_index - removed_before_current
            self.current_index = max(0, min(new_index, len(adjusted) - 1))
            # 不滚动窗口，只把“当前结果”标记移到仍然有效的位置
            self._show_current(scroll=False)
        else:
            self.current_index = -1
            self._update_count("0/0", warning=True)
            self._notify_state()

    def count_text(self, index: int) -> str:
        """生成“当前/总数”文本，结果被截断时追加 +。"""
        suffix = "+" if self.truncated else ""
        return f"{index + 1}/{len(self.results)}{suffix}"

    def highlight_current(self) -> None:
        """高亮并滚动到当前选中的搜索结果。"""
        self._show_current(scroll=True)

    def next(self) -> None:
        """跳转到下一个搜索结果。"""
        if not self.results:
            return
        self.current_index = (self.current_index + 1) % len(self.results)
        self.highlight_current()

    def prev(self) -> None:
        """跳转到上一个搜索结果。"""
        if not self.results:
            return
        self.current_index = (self.current_index - 1) % len(self.results)
        self.highlight_current()

    def _next_match(self, textbox: tk.Text, search_text: str, start_pos: str) -> str:
        """跳过时间戳和分隔线，返回下一个正文匹配位置。"""
        while True:
            pos = textbox.search(search_text, start_pos, stopindex="end", nocase=True)
            if not pos:
                return ""
            skip = decorative_skip_target(textbox, pos)
            if skip is None:
                return pos
            start_pos = skip

    def _show_current(self, *, scroll: bool) -> None:
        if not self.results or self.current_index < 0:
            return

        tb = self._get_textbox()
        tb.tag_remove('search_current', "1.0", "end")
        pos, end_pos = self.results[self.current_index]
        tb.tag_add('search_current', pos, end_pos)
        # 确保当前高亮在所有高亮之上
        tb.tag_raise('search_current')
        if scroll:
            tb.see(pos)
        self._update_count(self.count_text(self.current_index))
        self._notify_state()

    def _update_count(self, text: str, warning: bool = False) -> None:
        """更新计数文本和颜色；无结果时用警示色。"""
        self._count_text = text
        self._count_warning = warning
        key = 'warning' if warning else 'text_muted'
        self._count_label.configure(text=text, text_color=self._get_colors()[key])

    def _notify_state(self) -> None:
        if self._on_state_change is not None:
            self._on_state_change(bool(self.results))

    def _configure_highlight_tags(self) -> None:
        colors = self._get_colors()
        tb = self._get_textbox()
        tb.tag_configure(
            'search_highlight',
            background=mix_color(colors['card'], colors['warning'], 0.5),
            foreground=colors['text'],
        )
        tb.tag_configure(
            'search_current', background=colors['accent'], foreground=colors['on_accent']
        )

    def _clear_highlights(self) -> None:
        tb = self._get_textbox()
        try:
            tb.tag_remove('search_highlight', "1.0", "end")
            tb.tag_remove('search_current', "1.0", "end")
        except tk.TclError:
            pass


class SearchBar:
    """管理搜索输入、防抖、提示覆盖层和结果导航。"""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        host: tk.Misc,
        ui_font: str,
        get_colors: Callable[[], dict[str, str]],
        get_textbox: Callable[[], tk.Text],
        get_scaling: Callable[[], float] | None = None,
    ) -> None:
        self._host = host
        self._ui_font = ui_font
        self._get_colors = get_colors
        self._get_scaling = get_scaling
        self._job: str | None = None
        self._focused = False
        self._clearing = False
        self._buttons: list[tuple[ctk.CTkButton, ButtonRole]] = []

        colors = get_colors()
        self.frame = ctk.CTkFrame(
            parent,
            fg_color=colors['bg'],
            corner_radius=RADIUS_MATERIAL + 1,
        )
        self._field = ctk.CTkFrame(
            self.frame,
            fg_color=colors['card'],
            corner_radius=RADIUS_MATERIAL,
            border_width=2,
            border_color=colors['border'],
        )
        self._field.pack(fill="both", expand=True, padx=1, pady=1)

        inner = ctk.CTkFrame(self._field, fg_color="transparent")
        inner.pack(fill="x", expand=True, padx=GAP_INLINE, pady=GAP_INLINE_SM)

        self.icon = ctk.CTkLabel(
            inner,
            image=toolbar_icon('search', colors['text']),
            text="",
            width=ICON_BOX,
            height=ICON_BOX,
        )
        self.icon.pack(side="left", padx=(GAP_INLINE_SM, GAP_GRID))

        self.var = ctk.StringVar()
        self.entry = ctk.CTkEntry(
            inner,
            font=ctk.CTkFont(family=ui_font, size=FONT_BODY),
            fg_color="transparent",
            border_width=0,
            text_color=colors['text'],
            width=150,
            height=CONTROL_HEIGHT_MD,
            textvariable=self.var,
        )
        self.entry.pack(side="left", fill="x", expand=True)

        # 原生 placeholder 与 textvariable 同用时不会生效，改用独立 hint 覆盖层
        self.hint = ctk.CTkLabel(
            inner,
            text=SEARCH_HINT_TEXT,
            font=ctk.CTkFont(family=ui_font, size=FONT_BODY),
            text_color=colors['text_muted'],
            fg_color="transparent",
            height=HINT_SIZE,
        )
        self.hint.bind("<Button-1>", lambda _event: self.entry.focus_set())
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        self.entry.bind("<Return>", self._on_entry_next)
        self.entry.bind("<KP_Enter>", self._on_entry_next)
        self.entry.bind("<Shift-Return>", self._on_entry_prev)
        self.entry.bind("<Escape>", self._on_entry_escape)

        self.nav = ctk.CTkFrame(inner, fg_color="transparent")
        self.nav.pack(side="left", padx=(GAP_INLINE_SM, 0))

        self.count_label = ctk.CTkLabel(
            self.nav,
            text="",
            font=ctk.CTkFont(family=ui_font, size=FONT_CAPTION),
            text_color=colors['text_muted'],
            width=COUNT_LABEL_WIDTH,
        )
        self.count_label.pack(side="left")

        self._prev_btn = self._make_nav_button('▲', 'ghost', self.prev)
        self._prev_btn.pack(side="left", padx=GAP_HAIRLINE)
        self._next_btn = self._make_nav_button('▼', 'ghost', self.next)
        self._next_btn.pack(side="left", padx=GAP_HAIRLINE)
        self._clear_btn = self._make_nav_button('✕', 'danger_ghost', self.clear_and_focus)
        self._clear_btn.pack(side="left", padx=GAP_HAIRLINE)

        self.nav.pack_forget()

        self.search = LogSearch(
            get_textbox,
            self.count_label,
            self.nav,
            get_colors,
            on_state_change=self._set_nav_enabled,
        )
        self._set_nav_enabled(False)
        self.var.trace_add('write', self._on_change)
        self._update_hint()

    @property
    def focused(self) -> bool:
        return self._focused

    def _make_nav_button(
        self,
        text: str,
        role: ButtonRole,
        command: Callable[[], None],
    ) -> ctk.CTkButton:
        button = make_button(
            self.nav,
            role,
            self._get_colors(),
            text=text,
            width=CONTROL_HEIGHT_XS,
            height=CONTROL_HEIGHT_XS,
            corner_radius=RADIUS_MATERIAL,
            font_family=self._ui_font,
            font_size=FONT_NAV,
            command=command,
        )
        self._buttons.append((button, role))
        return button

    def refresh_colors(self, *, update_icon: bool = True) -> None:
        """主题切换后重配搜索框、图标、提示和导航按钮。

        update_icon=False 用于主题渐变的中间帧，避免每帧重建放大镜图标。
        """
        colors = self._get_colors()
        field = getattr(self, '_field', None)
        if field is not None:
            field.configure(fg_color=colors['card'])
        self.entry.configure(text_color=colors['text'])
        self.hint.configure(text_color=colors['text_muted'])
        self.count_label.configure(text_color=colors['text_muted'])
        for button, role in self._buttons:
            apply_button_style(button, **button_colors(role, colors))
        self.search.refresh_colors()
        self._apply_focus_style(update_icon=update_icon)
        self._set_nav_enabled(bool(self.search.results))

    def adjust(self, removed_lines: int) -> None:
        self.search.adjust(removed_lines)

    def has_query(self) -> bool:
        return bool(self.var.get().strip())

    def rerun(self, preserve_current: bool = False) -> None:
        """按当前输入重新搜索；防抖和实时刷新共用。"""
        if preserve_current and self._job is not None:
            # 输入防抖尚未完成时，不拿旧查询的结果去抢当前视口
            return
        self._job = None
        search_text = self.var.get().strip()
        if not search_text:
            self.search.clear_state()
            return

        self.nav.pack(side="left", padx=(GAP_INLINE_SM, 0))
        self.search.perform(search_text, preserve_current=preserve_current)

    def reset(self) -> None:
        """取消防抖并清除高亮、结果和导航。"""
        self.cancel_pending()
        self.search.clear_state()

    def clear_and_focus(self) -> None:
        """清空输入并把焦点交还搜索框。"""
        self.cancel_pending()
        self._clearing = True
        try:
            self.var.set("")
        finally:
            self._clearing = False
        self.search.clear_state()
        self._update_hint()
        self.entry.focus_set()

    def focus(self) -> None:
        """聚焦搜索框；已有查询时全选，方便直接替换。"""
        self.entry.focus_set()
        if self.var.get():
            self.entry.select_range(0, "end")

    def cancel_pending(self) -> None:
        if self._job is None:
            return
        with contextlib.suppress(tk.TclError):
            self._host.after_cancel(self._job)
        self._job = None

    def next(self) -> None:
        self.search.next()

    def prev(self) -> None:
        self.search.prev()

    def on_map(self) -> None:
        """窗口显示后重新对齐 hint，此时 DPI 缩放已经注册。"""
        self._update_hint()

    def _set_nav_enabled(self, has_results: bool) -> None:
        """无结果时禁用上下跳转，清除按钮保持可用。"""
        state = "normal" if has_results else "disabled"
        self._prev_btn.configure(state=state)
        self._next_btn.configure(state=state)

    def _apply_focus_style(self, *, update_icon: bool = True) -> None:
        """聚焦时用强调色描边，图标保持正文色。"""
        colors = self._get_colors()
        field = getattr(self, '_field', None)
        if field is not None:
            field.configure(border_color=colors['accent'] if self._focused else colors['border'])
        ring = mix_color(colors['bg'], colors['accent'], 0.12) if self._focused else colors['bg']
        self.frame.configure(fg_color=ring)
        if update_icon:
            self.icon.configure(image=toolbar_icon('search', colors['text']))

    def _on_entry_next(self, _event: tk.Event | None = None) -> str:
        self.next()
        return "break"

    def _on_entry_prev(self, _event: tk.Event | None = None) -> str:
        self.prev()
        return "break"

    def _on_entry_escape(self, _event: tk.Event | None = None) -> str:
        self.clear_and_focus()
        return "break"

    def _on_change(self, *args: str) -> None:
        self.cancel_pending()
        if self._clearing:
            return

        if not self.var.get().strip():
            self.search.clear_state()
            self._update_hint()
            return

        self._job = self._host.after(SEARCH_DEBOUNCE_MS, self.rerun)
        self._update_hint()

    def _on_focus_in(self, _event: tk.Event | None = None) -> None:
        self._focused = True
        self._apply_focus_style()
        self._update_hint()

    def _on_focus_out(self, _event: tk.Event | None = None) -> None:
        self._focused = False
        self._apply_focus_style()
        self._update_hint()

    def _update_hint(self) -> None:
        """输入为空且未聚焦时，把浅色提示覆盖在输入框文字起点上。"""
        if self._focused or self.var.get():
            self.hint.place_forget()
            return
        self.hint.place(
            in_=self.entry,
            x=self._hint_x(),
            rely=0.5,
            anchor='w',
        )

    def _hint_x(self) -> int:
        try:
            scale = self._get_scaling() if self._get_scaling is not None else 1.0
        except AttributeError:
            # 构造早期缩放尚未注册，先按 1.0 放置，Map 后会重新校正
            scale = 1.0
        return round(6 * scale)
