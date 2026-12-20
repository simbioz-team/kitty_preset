#!/usr/bin/env python3
import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
MARKER = b'\n# Kitty/OpenCode workstation v3\ninclude workstation-v3/profile.conf\n'
STATUS_START = b'# BEGIN KITTY PRESET OPENCODE STATUS'
STATUS_END = b'# END KITTY PRESET OPENCODE STATUS'
STATUS_PLUGIN = './kitty-status'


def location(default, name):
    p = Path(os.environ.get(name) or default)
    if not p.is_absolute() or p.resolve() != p:
        raise ValueError(f'Нужен абсолютный путь без симлинков: {p}')
    return p


def read(path):
    location(path, '')
    if path.exists():
        if not path.is_file():
            raise ValueError(f'Не обычный файл: {path}')
        return path.read_bytes()
    return None


def write(path, data, mode=0o600):
    location(path, '')
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.profile-v3-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    if read(path) != data:
        raise OSError(f'Записанный файл не совпадает: {path}')


def dump(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + '\n').encode()


def kitty_quote(value):
    return "'" + str(value).replace("'", "'\"'\"'") + "'"


def plan(args, xdg):
    kitty = location(xdg / 'kitty', 'KITTY_CONFIG_DIRECTORY')
    oc = location(xdg / 'opencode', 'OPENCODE_CONFIG_DIR')
    base_path, cli_path = kitty / 'kitty.conf', oc / 'cli.json'
    base = read(base_path)
    colors = read(kitty / 'current-theme.conf')
    tab_bar = read(kitty / 'tab_bar.py')
    if not base or not colors or not tab_bar:
        raise ValueError('Этот профиль дополняет действующую конфигурацию рабочей станции. Нужны kitty.conf, current-theme.conf и tab_bar.py.')
    if b'workstation-v3/profile.conf' in base and MARKER not in base:
        raise ValueError('Уже есть пользовательский include v3. Проверь вручную.')
    updated_base = base if MARKER in base else base.rstrip(b'\n') + b'\n' + MARKER
    folder = kitty / 'workstation-v3'
    cfg = (ROOT / 'profile.conf.in').read_text().replace('@PYTHON@', 'python3').replace('@CATALOG@', kitty_quote(folder / 'catalog.py')).encode()
    cli = json.loads(read(cli_path) or b'{}')
    if not isinstance(cli, dict) or not isinstance(cli.get('theme', {}), dict):
        raise ValueError('В cli.json ожидается объект theme.')
    cli.setdefault('theme', {}).update(name=args.theme, mode='light')
    plugins = cli.setdefault('plugins', [])
    if not isinstance(plugins, list):
        raise ValueError('В cli.json ожидается массив plugins.')
    if not any((item.get('package') if isinstance(item, dict) else item) == STATUS_PLUGIN for item in plugins):
        plugins.append(STATUS_PLUGIN)
    theme = (ROOT / 'paper-workstation.json').read_bytes()
    if not isinstance(json.loads(theme).get('light'), dict):
        raise ValueError('Не найдена светлая палитра.')
    with tempfile.TemporaryDirectory(prefix='kitty-v3-check-') as tmp:
        staged = Path(tmp)
        # Preserve relative includes while substituting the profile under test.
        for path in kitty.iterdir():
            if path.name not in {'kitty.conf', 'current-theme.conf', 'tab_bar.py', folder.name}:
                (staged / path.name).symlink_to(path)
        write(staged / 'kitty.conf', updated_base)
        write(staged / 'current-theme.conf', colors)
        write(staged / 'workstation-v3/profile.conf', cfg)
        parser = ['kitty', '+runpy', 'import runpy,sys; p=sys.argv.pop(1); runpy.run_path(p, run_name="__main__")',
                  str(ROOT / 'kitty-bindings.py'), str(staged / 'kitty.conf')]
        env = {**os.environ, 'KITTY_CONFIG_DIRECTORY': tmp}
        templates = json.loads(subprocess.check_output([*parser, '--title-templates'], env=env))
        (_, custom), (active_title, active_custom) = templates
        for option, (template, has_custom) in zip(('tab_title_template', 'active_tab_title_template'), templates):
            if template and not has_custom:
                cfg += f'\n{option} {{custom}}{template}\n'.encode()
        write(staged / 'workstation-v3/profile.conf', cfg)
        bindings = subprocess.check_output(parser, env=env)
    before, marker, remainder = tab_bar.partition(STATUS_START)
    after = b''
    if marker:
        _, end, after = remainder.partition(STATUS_END)
        if not end:
            raise ValueError('Не найден конец блока статусов OpenCode в tab_bar.py.')
    fallback = active_custom if active_title else custom
    status = (ROOT / 'kitty-status.py').read_bytes().rstrip()
    tab_bar = ((before + after).rstrip(b'\n') + b'\n\n' + STATUS_START + b'\n'
               + f'_status_original_custom = ({custom!r}, {fallback!r})\n'.encode()
               + status + b'\n' + STATUS_END + b'\n')
    compile(tab_bar, str(kitty / 'tab_bar.py'), 'exec')
    if b'Ctrl+F1\tlaunch' not in bindings:
        raise ValueError('В разобранном конфиге нет Ctrl+F1.')
    return {folder / 'commands.tsv': (ROOT / 'commands.tsv').read_bytes(),
            folder / 'catalog.py': (ROOT / 'catalog.py').read_bytes(),
             folder / 'kitty-bindings.tsv': bindings,
             kitty / 'tab_bar.py': tab_bar,
             folder / 'profile.conf': cfg,
             oc / 'kitty-status/tui.js': (ROOT / 'opencode-kitty-status/tui.js').read_bytes(),
            oc / 'themes/paper-workstation.json': theme,
            cli_path: dump(cli), base_path: updated_base}


def rollback(backup):
    manifest = json.loads((backup / 'manifest.json').read_bytes())
    prepared = []
    for i, row in enumerate(manifest):
        path = Path(row['path'])
        previous = (backup / f'{i}.before').read_bytes() if row['existed'] else None
        if read(path) != (backup / f'{i}.after').read_bytes():
            raise ValueError(f'После установки изменился файл, откат отменён: {path}')
        prepared.append((path, previous, row['mode']))
    for path, data, mode in reversed(prepared):
        write(path, data, mode)
    print(f'Откат проверен: {len(prepared)} файлов.')


def main():
    parser = argparse.ArgumentParser(description='Профиль Kitty и OpenCode v3 для рабочей станции.')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--apply', action='store_true')
    mode.add_argument('--rollback', type=Path, metavar='ПАПКА')
    parser.add_argument('--theme', choices=['paper-workstation', 'flexoki'], default='paper-workstation')
    args = parser.parse_args()
    if args.rollback:
        rollback(args.rollback)
        return
    for name in ('kitty', 'opencode', 'fzf'):
        if not shutil.which(name):
            raise ValueError(f'Не найдено в PATH: {name}')
    xdg = location(Path.home() / '.config', 'XDG_CONFIG_HOME')
    changes = []
    for path, data in plan(args, xdg).items():
        old = read(path)
        if old != data:
            changes.append((path, old, data, stat.S_IMODE(path.stat().st_mode) if old is not None else 0o600))
            print(f'{"Обновить" if old is not None else "Добавить"}: {path}')
    print(f'Изменений файлов: {len(changes)}. OpenCode: {args.theme} / light.')
    if args.check or not changes:
        return
    bdir = xdg / 'kitty-profile-v3-backups'
    location(bdir, '').mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = Path(tempfile.mkdtemp(prefix='v3-', dir=bdir))
    manifest = []
    for i, (path, old, data, mode) in enumerate(changes):
        if old is not None:
            write(backup / f'{i}.before', old)
        write(backup / f'{i}.after', data)
        manifest.append(dict(path=str(path), existed=old is not None, mode=mode))
    write(backup / 'manifest.json', dump(manifest))
    print(f'Проверенная резервная копия: {backup}', flush=True)
    done = []
    try:
        for path, old, data, mode in changes:
            if read(path) != old:
                raise ValueError(f'Файл изменился после проверки: {path}')
            done.append((path, old, data, mode))
            write(path, data, mode)
    except BaseException:
        for path, old, data, mode in reversed(done):
            if read(path) == data:
                write(path, old, mode)
        raise
    print('Установлено. Рабочие окна не перезапускались.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as err:
        raise SystemExit(f'Ошибка: {err}') from err
