#!/usr/bin/env python3
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def entries():
    result = {}
    for path in (ROOT / 'commands.tsv', ROOT / 'kitty-bindings.tsv'):
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            key, *fields = line.split('\t')
            if key in result or len(fields) != 5:
                raise ValueError(f'Некорректная запись: {path.name} {key}')
            result[key] = fields
    return result


def describe(entry):
    app, keys, title, explanation, example = entry
    return f'{title}\n\nГде: {app}\nКлавиши или команда: {keys}\n\n{explanation}\n\n{example}\n'


def main():
    parser = argparse.ArgumentParser(description='Справка Kitty, OpenCode, Zsh и Git. Не запускает команды.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--list', action='store_true')
    mode.add_argument('--filter', metavar='ЗАПРОС')
    mode.add_argument('--detail', metavar='ID')
    args = parser.parse_args()
    data = entries()
    if args.detail is not None:
        if args.detail not in data:
            parser.error('Нет такой записи')
        print(describe(data[args.detail]), end='')
        return 0
    rows = ''.join('\t'.join((key, *fields[:3])) + '\n' for key, fields in data.items())
    if args.list:
        sys.stdout.write(rows)
        return 0
    fzf = shutil.which('fzf')
    if not fzf:
        print('fzf не найден. Полный список можно вывести с флагом --list.', file=sys.stderr)
        if sys.stdin.isatty() and args.filter is None:
            input('Enter: закрыть')
        return 127
    env = {k: v for k, v in os.environ.items() if not k.startswith('FZF_DEFAULT_')}
    env.update(KITTY_V3_CATALOG=str(Path(__file__).resolve()), KITTY_V3_PYTHON=sys.executable, SHELL='/bin/sh')
    cmd = [fzf, '--delimiter=\t', '--with-nth=2..4', '--ignore-case']
    if args.filter is not None:
        return subprocess.run([*cmd, '--filter', args.filter], input=rows, text=True, env=env).returncode
    cmd += ['--layout=reverse', '--info=inline', '--prompt=Найти: ',
            '--header=Введи задачу · ↑↓ выбор · Enter подробнее · Esc закрыть',
            '--preview="$KITTY_V3_PYTHON" "$KITTY_V3_CATALOG" --detail {1}',
            '--preview-window=down,43%,wrap']
    query = ''
    while True:
        result = subprocess.run([*cmd, '--print-query', '--query', query], input=rows, text=True,
                                stdout=subprocess.PIPE, env=env)
        if result.returncode in (1, 130):
            return 0
        if result.returncode:
            return result.returncode
        query, selection = result.stdout.splitlines()
        print('\033[2J\033[H' + describe(data[selection.split('\t')[0]]))
        try:
            input('Enter: снова искать. Ctrl+C: закрыть. ')
        except (KeyboardInterrupt, EOFError):
            return 0


if __name__ == '__main__':
    raise SystemExit(main())
