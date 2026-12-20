# Вызывается встроенным Python Kitty: kitty +runpy '...' CONFIG
import json
import sys
from kitty.config import load_config
from kitty.fast_data_types import GLFW_MOD_ALT, GLFW_MOD_CONTROL, GLFW_MOD_SHIFT, GLFW_MOD_SUPER
import kitty.fast_data_types as glfw

MODS = [(GLFW_MOD_CONTROL, 'Ctrl'), (GLFW_MOD_ALT, 'Alt'),
        (GLFW_MOD_SHIFT, 'Shift'), (GLFW_MOD_SUPER, 'Super')]
KEYS = {getattr(glfw, n): n.removeprefix('GLFW_FKEY_').replace('_', ' ').title()
        for n in dir(glfw) if n.startswith('GLFW_FKEY_')}


def keys(seq):
    result = []
    for k in seq:
        name = KEYS.get(k.key)
        if not name:
            name = f'код {k.key}' if k.is_native else (chr(k.key).upper() if 32 <= k.key < 0xD800 else str(k.key))
        result.append('+'.join([*(label for bit, label in MODS if k.mods & bit), name or str(k.key)]))
    return ' затем '.join(result)


errors = []
opts = load_config(sys.argv[1], accumulate_bad_lines=errors)
if errors:
    raise ValueError(str(errors))
if '--title-templates' in sys.argv[2:]:
    from kitty.tab_bar import template_has_field

    templates = (opts.tab_title_template, opts.active_tab_title_template)
    print(json.dumps([(title, template_has_field(title, 'custom')) if title else (None, False)
                      for title in templates]))
    sys.exit(0)
mapping = {}
for definitions in opts.keyboard_modes[''].keymap.values():
    for d in definitions:
        mapping[d.full_key_sequence_to_trigger] = d.human_repr()
for idx, (seq, raw) in enumerate(mapping.items(), 1):
    if raw == 'no-op':
        continue
    action = raw.strip().replace('\t', ' ').replace('\n', ' ')
    title = action.split(' ', 1)[0].replace('_', ' ')
    print(f'K{idx:03}\tKitty все клавиши\t{keys(seq)}\t{title}\tНазначение из активной конфигурации Kitty: {action}\tCtrl+Shift+F1: официальная справка Kitty.')
