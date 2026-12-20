from pathlib import Path as _status_path

from kitty.fast_data_types import (
    add_timer as _status_add_timer,
    get_boss as _status_get_boss,
    mark_os_window_dirty as _status_mark_window_dirty,
    remove_timer as _status_remove_timer,
)
from kitty.tab_bar import load_custom_draw_tab_module as _status_tab_module

_status_previous_title = globals().get('draw_title')
_status_seen = {}
_status_timer = None
_status_badges = {
    'attention': ('!', '_8a1f17', '_ff8777'),
    'running': ('▶', '_285443', '_a9b665'),
    'idle': ('○', None, None),
}


def _status_for_tab(tab):
    states = set()
    for window in tab:
        pid, _, state = window.user_vars.get('opencode_status', '').partition(':')
        if state not in _status_badges or not (pid.isascii() and pid.isdecimal() and len(pid) <= 10):
            continue
        try:
            if _status_path(f'/proc/{pid}/comm').read_text().strip() == 'opencode':
                states.add(state)
        except OSError:
            pass
    return next((state for state in _status_badges if state in states), '')


def _status_refresh(timer_id):
    if _status_tab_module().get('draw_title') is not draw_title:
        _status_remove_timer(timer_id)
        return
    boss = _status_get_boss()
    if not boss:
        return
    for tab_id in tuple(_status_seen):
        tab = boss.tab_for_id(tab_id)
        if tab is None:
            _status_seen.pop(tab_id, None)
            continue
        state = _status_for_tab(tab)
        if state != _status_seen[tab_id]:
            _status_seen[tab_id] = state
            tab.mark_tab_bar_dirty()
            _status_mark_window_dirty(tab.os_window_id)


def draw_title(data):
    global _status_timer
    tab_id = data['tab_id']
    tab = _status_get_boss().tab_for_id(tab_id)
    if not tab:
        return ''
    if tab_id not in _status_seen:
        _status_seen[tab_id] = _status_for_tab(tab)
    if _status_timer is None:
        _status_timer = _status_add_timer(_status_refresh, 0.4, True)

    manager = tab.tab_manager_ref()
    active = manager is not None and manager.active_tab is tab
    badge = ''
    state = _status_seen[tab_id]
    if state:
        symbol, dark_color, light_color = _status_badges[state]
        fg = data['fmt'].fg
        background = fg.draw_data.tab_bg(fg.tab_data)
        red, green, blue = background >> 16, (background >> 8) & 255, background & 255
        color = dark_color if 299 * red + 587 * green + 114 * blue >= 128_000 else light_color
        badge = f'{getattr(fg, color)}{symbol}{fg.tab} ' if color else f'{symbol} '

    if _status_previous_title and _status_original_custom[active]:
        if badge and data['max_title_length'] > 2:
            data = {**data, 'max_title_length': data['max_title_length'] - 2}
        return badge + str(_status_previous_title(data))
    return badge
