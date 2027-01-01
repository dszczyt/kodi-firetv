#!/usr/bin/env python3
"""Patch an upstream checkout of Catch-up TV & More and build the Kodi repository.

usage: build.py UPSTREAM_CHECKOUT UPSTREAM_VERSION

Writes repo/. Stops with an error, before writing anything, if a patch neither
applies nor is already part of the upstream code.
"""
import hashlib
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT / 'repo'
PLUGIN = 'plugin.video.catchuptvandmore'
REPOSITORY = 'repository.dszczyt'
# Same content as the official package (see release.yml upstream)
CONTENT = ('addon.py', 'addon.xml', 'fanart.jpg', 'icon.png', 'LICENSE.txt', 'service.py', 'resources')


def package_version(upstream_version, revision):
    """Kodi asks the official repository first: '10.' keeps our version above any official one."""
    if not re.fullmatch(r'\d+(\.\d+)+(~beta\d+)?', upstream_version):
        sys.exit('Unexpected upstream version: %r' % upstream_version)
    return '10.%s.%d' % (upstream_version, int(revision))


def apply_patches(src):
    def git_apply(*args):
        return subprocess.run(['git', 'apply', *args], cwd=src, capture_output=True, text=True)

    for patch in sorted((ROOT / 'patches').glob('*.patch')):
        if git_apply('--reverse', '--check', str(patch)).returncode == 0:
            print('already upstream:', patch.name)
            continue
        result = git_apply(str(patch))
        if result.returncode:
            sys.exit('%s does not apply:\n%s' % (patch.name, result.stderr))
        print('applied:', patch.name)


def replace_once(text, pattern, replacement):
    text, count = re.subn(pattern, replacement, text, count=1)
    if count != 1:
        sys.exit('Not found in addon.xml: %s' % pattern)
    return text


def add_to_repo(addon_id, src, names):
    version = ET.parse(src / 'addon.xml').getroot().get('version')
    target = REPO / addon_id
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target / ('%s-%s.zip' % (addon_id, version)), 'w', zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            path = src / name
            for file in sorted(path.rglob('*')) if path.is_dir() else [path]:
                if file.is_file() and '__pycache__' not in file.parts:
                    archive.write(file, Path(addon_id) / file.relative_to(src))
    for image in ('icon.png', 'fanart.jpg'):
        if (src / image).exists():
            shutil.copy(src / image, target)


def main():
    src, upstream_version = Path(sys.argv[1]).resolve(), sys.argv[2]
    version = package_version(upstream_version, (ROOT / 'REVISION').read_text())
    apply_patches(src)

    addon_xml = src / 'addon.xml'
    text = addon_xml.read_text(encoding='utf-8')
    text = replace_once(text, r'(<addon id="%s"[^>]* version=")[^"]+' % re.escape(PLUGIN), r'\g<1>' + version)
    text = replace_once(text, r'<reuselanguageinvoker>\w+<', '<reuselanguageinvoker>true<')
    addon_xml.write_text(text, encoding='utf-8')

    add_to_repo(PLUGIN, src, CONTENT)
    add_to_repo(REPOSITORY, ROOT / REPOSITORY, ('addon.xml',))

    addons = ET.Element('addons')
    for folder in (src, ROOT / REPOSITORY):
        addons.append(ET.parse(folder / 'addon.xml').getroot())
    data = ET.tostring(addons, encoding='utf-8', xml_declaration=True)
    (REPO / 'addons.xml').write_bytes(data)
    (REPO / 'addons.xml.md5').write_text(hashlib.md5(data).hexdigest())
    print('built:', version)


if __name__ == '__main__':
    main()
