#!/usr/bin/env python3
"""Check a built package with a mocked Kodi.

usage: check.py PACKAGE.zip

Run with -I, without any secret in the environment: it executes upstream code.
"""
import sys
import tempfile
import types
import warnings
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from build import package_version  # noqa: E402

LIVE = 'plugin://plugin.video.catchuptvandmore/resources/lib/channels/fr/tf1plus/get_live_url/'
REPLAY = LIVE.replace('get_live_url', 'get_video_url')


class Fake(types.ModuleType):
    """A module where every missing name is a mock"""
    __path__ = []

    def __getattr__(self, name):
        if name.startswith('__'):
            raise AttributeError(name)
        return MagicMock()


class Finder:
    """Mock every import that the standard library does not provide"""
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.split('.')[0] in sys.stdlib_module_names:
            return None
        from importlib.machinery import ModuleSpec
        return ModuleSpec(name, Finder, is_package=True)

    @staticmethod
    def create_module(spec):
        return Fake(spec.name)

    @staticmethod
    def exec_module(module):
        if module.__name__ == 'codequick':
            route = types.SimpleNamespace(register=lambda f, **_: f)
            module.Route = module.Resolver = route
            module.Listitem = Item


class Item:
    def __init__(self):
        self.property, self.art, self.info, self.subtitles = {}, {}, {}, []


def load(path, name, **names):
    scope = {'__name__': name}
    exec(compile(path.read_text(encoding='utf-8'), str(path), 'exec'), scope)
    scope.update(names)
    return scope


def kodi_compare(a, b):
    """Port of CAddonVersion::CompareComponent (Kodi 21)"""
    import re

    def order(char):
        return -1 if char == '~' else 1 + ord(char)
    parts_a, parts_b = (re.findall(r'\d+|\D', v.lower()) for v in (a, b))
    for x, y in zip(parts_a, parts_b):
        if x.isdigit() and y.isdigit():
            if int(x) != int(y):
                return -1 if int(x) < int(y) else 1
        elif x != y:
            if '~' in (x, y):
                return -1 if x == '~' else 1
            if x.isdigit() != y.isdigit():
                return -1 if x.isdigit() else 1
            return -1 if order(x) < order(y) else 1
    rest_a, rest_b = parts_a[len(parts_b):], parts_b[len(parts_a):]
    if not rest_a and not rest_b:
        return 0
    return (-1 if rest_a[0] == '~' else 1) if rest_a else (1 if rest_b[0] == '~' else -1)


def check_versions():
    ordered = ['0.2.42', '0.2.43~beta11', '0.2.43', '1.0.0',
               package_version('0.2.43~beta11', 1), package_version('0.2.43~beta11', 2),
               package_version('0.2.43', 1), package_version('0.2.44', 1)]
    for older, newer in zip(ordered, ordered[1:]):
        assert kodi_compare(older, newer) == -1 and kodi_compare(newer, older) == 1, (older, newer)


def check_files(addon):
    ids = [s.get('id') for s in ET.parse(addon / 'resources/settings.xml').iter('setting')]
    assert 'mycanal.live_source' in ids
    for path in addon.rglob('*.xml'):
        ET.parse(path)
    for path in addon.rglob('*.py'):
        compile(path.read_text(encoding='utf-8'), str(path), 'exec')


def check_tf1_plays_60_s_behind_live(addon):
    expected = {20: ('inputstream.adaptive.live_delay', '60'),
                21: ('inputstream.adaptive.live_delay', '60'),
                22: ('inputstream.adaptive.manifest_config', '{"live_delay": 60}')}
    for version, (key, value) in expected.items():
        proxy = load(addon / 'resources/lib/resolver_proxy.py', 'proxy', INPUTSTREAM_PROP='inputstream',
                     get_selected_item_art=dict, get_selected_item_info=dict, get_selected_item_label=str,
                     GENERIC_HEADERS={'User-Agent': 'x'}, get_kodi_version=lambda v=version: v)
        proxy['__set_ia_quality'] = lambda *_: True
        item = proxy['get_stream_with_quality'](MagicMock(), 'url', license_url='l', live_delay=60)
        assert item.property.get(key) == value, (version, item.property)
    for channel in ('fr/tf1plus.py', 'wo/arte.py'):
        assert 'live_delay=60' in (addon / 'resources/lib/channels' / channel).read_text(encoding='utf-8')


def check_video_stops_before_live(addon):
    def stops(url, version, android, playing):
        calls = []
        player = types.SimpleNamespace(isPlaying=lambda: playing and not calls, stop=lambda: calls.append('stop'))
        load(addon / 'addon.py', 'addon',
             sys=types.SimpleNamespace(argv=[url]), get_kodi_version=lambda: version, run=lambda: calls.append('run'),
             xbmc=types.SimpleNamespace(Player=lambda: player, Monitor=MagicMock,
                                        getCondVisibility=lambda _: android))['main']()
        return calls
    for case, expected in (((LIVE, 21, True, True), ['stop', 'run']),
                           ((LIVE, 21, True, False), ['run']),
                           ((LIVE, 22, True, True), ['run']),
                           ((LIVE, 21, False, True), ['run']),
                           ((REPLAY, 21, True, True), ['run'])):
        assert stops(*case) == expected, case


def check_mycanal_source(addon):
    setting = [s for s in ET.parse(addon / 'resources/settings.xml').iter('setting')
               if s.get('id') == 'mycanal.live_source'][0]
    assert setting.get('default') == 'MyCanal'

    def source(value, choice=None):
        dialog, proxy, helper = MagicMock(), MagicMock(), MagicMock()
        dialog.Dialog().select.return_value = choice
        proxy.get_stream_dailymotion.return_value = 'dailymotion'
        helper.Helper().check_inputstream.side_effect = StopIteration  # reached the MyCanal part
        plugin = MagicMock()
        plugin.setting.get_string.return_value = value
        scope = load(addon / 'resources/lib/channels/fr/mycanal.py', 'mycanal',
                     xbmcgui=dialog, resolver_proxy=proxy, inputstreamhelper=helper)
        try:
            result = scope['get_live_url'](plugin, 'cnews')
        except StopIteration:
            result = 'mycanal'
        return result, dialog.Dialog().select.called
    assert source('MyCanal') == ('mycanal', False)
    assert source('Dailymotion') == ('dailymotion', False)
    assert source('Dialog', 0) == ('mycanal', True)
    assert source('Dialog', 1) == ('dailymotion', True)
    assert source('Dialog', -1) == (False, True)


def check_lost_request_does_not_freeze_live(addon):
    """Kodi plays about 8 s ahead: it must give up on a lost request before that"""
    with tempfile.TemporaryDirectory() as profile:
        settings = Path(profile) / 'advancedsettings.xml'

        def local(path):
            return path.replace('special://profile/', profile + '/')
        vfs = types.SimpleNamespace(exists=lambda path: Path(local(path)).exists(),
                                    File=lambda path, mode='r': open(local(path), mode, encoding='utf-8'))

        def start_kodi():
            sys.modules['kodi_six'] = types.SimpleNamespace(xbmc=MagicMock(), xbmcaddon=MagicMock(), xbmcvfs=vfs)
            try:
                load(addon / 'service.py', 'service')
            finally:
                del sys.modules['kodi_six']

        start_kodi()
        root = ET.parse(settings).getroot()
        assert root.tag == 'advancedsettings'
        for name in ('curlclienttimeout', 'curllowspeedtime'):
            assert 1 <= int(root.findtext('network/' + name)) < 8, name

        settings.write_text('<advancedsettings/>', encoding='utf-8')
        start_kodi()
        assert settings.read_text(encoding='utf-8') == '<advancedsettings/>', 'existing settings must be kept'


def main():
    warnings.simplefilter('ignore', SyntaxWarning)  # old regular expressions upstream
    sys.meta_path.insert(0, Finder)
    check_versions()
    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(sys.argv[1]) as archive:
            archive.extractall(folder)
        addon = Path(folder) / 'plugin.video.catchuptvandmore'
        for check in (check_files, check_tf1_plays_60_s_behind_live, check_video_stops_before_live,
                      check_mycanal_source, check_lost_request_does_not_freeze_live):
            check(addon)
            print('ok', check.__name__)


if __name__ == '__main__':
    main()
