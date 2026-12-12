import hashlib
import io
import pathlib
import tempfile
import unittest
import zipfile

from src import portable_update as up


class PortableUpdates(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.install = pathlib.Path(temp.name)
        (self.install / 'OpticsLab.exe').write_bytes(b'old')
        (self.install / '_internal').mkdir()
        (self.install / 'my-experiment.json').write_text('observations')

    def archive(self, extra=None):
        blob = io.BytesIO()
        with zipfile.ZipFile(blob, 'w') as z:
            for path in ('OpticsLab.exe', '_internal/base_library.zip', '_internal/PyQt5/Qt5/plugins/platforms/qwindows.dll'):
                z.writestr(path, b'new')
            if extra:
                z.writestr(extra, b'bad')
        return blob.getvalue()

    def metadata(self, blob, tag='v1.0-build.11'):
        name = f'OpticsLab-{tag}-Windows-x64.zip'
        return dict(tag_name=tag, draft=False, prerelease=False, assets=[dict(
            name=name, size=len(blob), digest='sha256:'+hashlib.sha256(blob).hexdigest(),
            browser_download_url=f'https://github.com/Lucian-Eav/OpticsLab/releases/download/{tag}/{name}')])

    def test_build_order_old_tag_prerelease_and_foreign_asset(self):
        meta = self.metadata(b'x'); current = 'v1.0-build.9'
        self.assertEqual(up.offer(meta, current).tag, 'v1.0-build.11')
        self.assertIsNone(up.offer(meta, 'v1.0-build.12'))
        self.assertIsNone(up.offer(dict(meta, tag_name='v1.0-optics-workbenches'), current))
        self.assertIsNone(up.offer(dict(meta, prerelease=True), current))
        meta['assets'][0]['browser_download_url'] = 'https://example.org/update.zip'
        with self.assertRaises(ValueError):
            up.offer(meta, current)

    def test_verified_update_in_staging_only(self):
        blob = self.archive(); release = up.offer(self.metadata(blob), 'v1.0')
        stage = up.prepare(self.install, release, lambda _: io.BytesIO(blob))
        self.assertEqual((stage/'new'/'OpticsLab.exe').read_bytes(), b'new')
        self.assertEqual((self.install/'OpticsLab.exe').read_bytes(), b'old')
        self.assertEqual((self.install/'my-experiment.json').read_text(), 'observations')

    def test_corrupt_or_unexpected_payload_never_alters_installation(self):
        for extra in (None, '../outside', '_internal/../OpticsLab.exe', '资料/user.txt', '_internal/CON.txt'):
            blob = self.archive(extra); release = up.offer(self.metadata(blob), 'v1.0')
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                up.prepare(self.install, release, lambda _: io.BytesIO(blob if extra else blob[:-1]))
            self.assertEqual({p.name for p in self.install.iterdir()}, {'OpticsLab.exe','_internal','my-experiment.json'})
