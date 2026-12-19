"""日志搜索结果状态与搜索框。"""

import contextlib
import tkinter as tk
from collections.abc import Callable, Sequence

import customtkinter as ctk

from luker_launcher.log.window import LogMatch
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


class LogSearch:
    """按稳定日志 ID 保存结果，只给当前渲染窗口创建 Text 标签。"""

    def __init__(
        self,
        get_textbox: Callable[[], tk.Text],
        count_label: ctk.CTkLabel,
        nav_frame: ctk.CTkFrame,
        get_colors: Callable[[], dict[str, str]],
        on_state_change: Callable[[bool], None] | None = None,
        find_entries: Callable[[str], list[LogMatch]] | None = None,
        match_entries: Callable[[Sequence[int], str], list[LogMatch]] | None = None,
        locate: Callable[[int, int], tuple[str, str] | None] | None = None,
        get_position: Callable[[int, int], tuple[str, str] | None] | None = None,
    ) -> None:
        self._get_textbox = get_textbox
        self._count_label = count_label
        self._nav_frame = nav_frame
        self._get_colors = get_colors
        self._on_state_change = on_state_change
        self._find_entries = find_entries or (lambda _query: [])
        self._match_entries = match_entries or (lambda _ids, _query: [])
        self._locate = locate or (lambda _entry_id, _column: None)
        self._get_position = get_position or (lambda _entry_id, _column: None)
        self.query = ""
        self.results: list[LogMatch] = []
        self.current_index = -1
        self.truncated = False
        self._count_text = ""
        self._count_warning = False

    def clear_state(self) -> None:
        """清除高亮、结果和导航状态，不修改历史。"""
        self.query = ""
        self._clear_highlights()
        self.results = []
        self.current_index = -1
        self.truncated = False
        self._nav_frame.pack_forget()
        self._update_count("")
        self._notify_state()

    def refresh_colors(self) -> None:
        """主题切换只重配标签，不重建历史或搜索索引。"""
        self._configure_highlight_tags()
        self._update_count(self._count_text, self._count_warning)

    def perform(self, search_text: str, preserve_current: bool = False) -> None:
        """完整历史仅在查询变化或重放结束时扫描一次。"""
        self.query = search_text
        previous = self.results[self.current_index] if self.results else None
        self.results = self._find_entries(search_text)[:MAX_SEARCH_RESULTS]
        self.truncated = len(self.results) >= MAX_SEARCH_RESULTS
        self.current_index = -1
        self.refresh_visible()
        self._select_previous(previous, preserve_current)

    def append(self, entry_ids: Sequence[int]) -> None:
        """实时日志只检查新增 ID，并保留当前项和视口。"""
        if not self.query or not entry_ids:
            return
        previous = self.results[self.current_index] if self.results else None
        existing = {match.entry_id for match in self.results}
        for match in self._match_entries(entry_ids, self.query):
            if len(self.results) >= MAX_SEARCH_RESULTS:
                self.truncated = True
                break
            if match.entry_id not in existing:
                self.results.append(match)
                existing.add(match.entry_id)
                self._highlight(match)
        self._select_previous(previous, preserve_current=True)

    def evict(self, entry_ids: Sequence[int]) -> None:
        """只清理已淘汰历史，保留仍在存储中的结果和当前项。"""
        if not self.results:
            return
        removed = set(entry_ids)
        previous = self.results[self.current_index] if self.current_index >= 0 else None
        # Text 删除头部时已同步移除对应标签，保留其余可见高亮。
        self.results = [match for match in self.results if match.entry_id not in removed]
        if not self.results:
            self._clear_highlights()
        self._select_previous(previous, preserve_current=True)

    def refresh_visible(self) -> None:
        """换页或定位后重新计算可见高亮，不复用旧 Text 行号。"""
        self._clear_highlights()
        self._configure_highlight_tags()
        for index, match in enumerate(self.results):
            self._highlight(match, current=index == self.current_index)

    def _highlight(self, match: LogMatch, *, current: bool = False) -> None:
        position = self._get_position(match.entry_id, match.column)
        if position is None:
            return
        start, _end = position
        tb = self._get_textbox()
        end = f'{start}+{match.length}c'
        tb.tag_add('search_highlight', start, end)
        if current:
            tb.tag_add('search_current', start, end)
            tb.tag_raise('search_current')

    def count_text(self, index: int) -> str:
        suffix = "+" if self.truncated else ""
        return f"{index + 1}/{len(self.results)}{suffix}"

    def highlight_current(self) -> None:
        self._show_current(scroll=True)

    def next(self) -> None:
        if not self.results:
            return
        self.current_index = (self.current_index + 1) % len(self.results)
        self.highlight_current()

    def prev(self) -> None:
        if not self.results:
            return
        self.current_index = (self.current_index - 1) % len(self.results)
        self.highlight_current()

    def _select_previous(self, previous: LogMatch | None, preserve_current: bool) -> None:
        if not self.results:
            self.current_index = -1
            self._update_count("0/0", warning=True)
            self._notify_state()
            return
        self.current_index = 0
        if preserve_current and previous is not None:
            self.current_index = next(
                (i for i, match in enumerate(self.results) if match.entry_id == previous.entry_id),
                0,
            )
        self._show_current(scroll=not preserve_current)

    def _show_current(self, *, scroll: bool) -> None:
        if not self.results or self.current_index < 0:
            return
        entry_id, column, length = self.results[self.current_index]
        if scroll:
            position = self._locate(entry_id, column)
        else:
            position = self._get_position(entry_id, column)
        if position is None:
            self._update_count(self.count_text(self.current_index))
            self._notify_state()
            return
        tb = self._get_textbox()
        start, _end = position
        tb.tag_remove('search_current', "1.0", "end")
        tb.tag_add('search_current', start, f'{start}+{length}c')
        tb.tag_raise('search_current')
        if scroll:
            tb.see(start)
        self._update_count(self.count_text(self.current_index))
        self._notify_state()

    def _update_count(self, text: str, warning: bool = False) -> None:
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
        find_entries: Callable[[str], list[LogMatch]] | None = None,
        match_entries: Callable[[Sequence[int], str], list[LogMatch]] | None = None,
        locate: Callable[[int, int], tuple[str, str] | None] | None = None,
        get_position: Callable[[int, int], tuple[str, str] | None] | None = None,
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
        self._prev_btn.pack(side="left", padx=(0, GAP_HAIRLINE))
        self._next_btn = self._make_nav_button('▼', 'ghost', self.next)
        self._next_btn.pack(side="left")
        self._clear_btn = self._make_nav_button('✕', 'danger_ghost', self.clear_and_focus)
        self._clear_btn.pack(side="left")

        self.nav.pack_forget()

        self.search = LogSearch(
            get_textbox,
            self.count_label,
            self.nav,
            get_colors,
            on_state_change=self._set_nav_enabled,
            find_entries=find_entries,
            match_entries=match_entries,
            locate=locate,
            get_position=get_position,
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
        """主题切换只更新样式，避免重新生成不可见日志的标签。"""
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

    def adjust(self, entry_ids: Sequence[int]) -> None:
        self.search.evict(entry_ids)

    def has_query(self) -> bool:
        return bool(self.var.get().strip())

    def rerun(self, preserve_current: bool = False, entry_ids: Sequence[int] = ()) -> None:
        if preserve_current and self._job is not None:
            return
        self._job = None
        search_text = self.var.get().strip()
        if not search_text:
            self.search.clear_state()
            return
        self.nav.pack(side="left", padx=(GAP_INLINE_SM, 0))
        if entry_ids and self.search.query == search_text:
            self.search.append(entry_ids)
        else:
            self.search.perform(search_text, preserve_current=preserve_current)

    def reset(self) -> None:
        self.cancel_pending()
        self.search.clear_state()

    def clear_and_focus(self) -> None:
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
        self._update_hint()

    def _set_nav_enabled(self, has_results: bool) -> None:
        state = "normal" if has_results else "disabled"
        self._prev_btn.configure(state=state)
        self._next_btn.configure(state=state)

    def _apply_focus_style(self, *, update_icon: bool = True) -> None:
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
            scale = 1.0
        return round(6 * scale)
