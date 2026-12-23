"""Builds dist/WartalesModdingTool.exe (one file) with the languages inside, and puts the README next to it. The code of the Character
Editor goes along as files (editor.py asks it whether it opens with a mod)."""
import ast
import glob
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(HERE, os.environ.get('MODDINGTOOL_DIST', 'dist'))
EDITOR = os.path.join(HERE, '..', 'chareditor', 'core')


def modules(folder):
    return sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(folder, '*.py')))


def needs(folder):
    """What the modules of a folder import from outside it: PyInstaller does not look inside files that go as data."""
    out = set()
    for p in glob.glob(os.path.join(folder, '*.py')):
        with open(p, encoding='utf-8') as f:
            for n in ast.walk(ast.parse(f.read())):
                out |= {a.name for a in n.names} if isinstance(n, ast.Import) else {n.module} if isinstance(n, ast.ImportFrom) and n.module and not n.level else set()
    return sorted(out - set(modules(folder)))


def main():
    sep = ';' if os.name == 'nt' else ':'
    cmd = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed',
           '--name', 'WartalesModdingTool', '--icon', os.path.join(HERE, 'assets', 'icon.ico'),
           '--distpath', DIST, '--workpath', os.path.join(HERE, 'build'), '--specpath', os.path.join(HERE, 'build'),
           '--paths', os.path.join(HERE, 'core'), '--paths', EDITOR,
           '--add-data', '%s%sui' % (os.path.join(HERE, 'ui'), sep),
           '--add-data', '%s%slanguages' % (os.path.join(HERE, 'languages'), sep),
           *(x for m in modules(EDITOR) for x in ('--add-data', '%s%seditor' % (os.path.join(EDITOR, m + '.py'), sep))),
           '--hidden-import', 'webview.platforms.edgechromium', '--hidden-import', 'webview.platforms.winforms',
           '--hidden-import', 'clr',
           os.path.join(HERE, 'main.py')]
    for m in ['gamedata'] + modules(os.path.join(HERE, 'core')) + needs(EDITOR):
        cmd[-1:-1] = ['--hidden-import', m]
    subprocess.check_call(cmd, cwd=HERE)
    shutil.copy2(os.path.join(HERE, 'README.md'), os.path.join(DIST, 'README.md'))
    print('built', os.path.join(DIST, 'WartalesModdingTool.exe'))


if __name__ == '__main__':
    main()
