import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from scenarios import release_stage


class ReleaseTests(unittest.TestCase):
    def test_only_released_stage_is_visible(self):
        with tempfile.TemporaryDirectory() as directory:
            pack = Path(directory)
            root = pack / 'consulting'
            (root / 'documents').mkdir(parents=True)
            (root / 'documents' / 'now.txt').write_bytes(b'current source')
            (root / 'private-expectations.json').write_text('not valid JSON; never read')
            m = {'company': {'hidden': 'future identity'}, 'stages': [
                {'key': 'first', 'text': 'current message', 'files': ['now.txt']},
                {'key': 'later', 'text': 'future answer', 'files': ['missing-future.txt']}],
                'files': {'now.txt': {'bytes': 14, 'sha256': hashlib.sha256(b'current source').hexdigest()}}}
            (root / 'manifest.json').write_text(json.dumps(m))
            result = release_stage('consulting', 0, pack)
            self.assertEqual(len(result['documents']), 1)
            self.assertNotIn('future', json.dumps(result))
            (root / 'documents' / 'now.txt').write_bytes(b'altered')
            with self.assertRaisesRegex(ValueError, 'Frozen source mismatch'):
                release_stage('consulting', 0, pack)

    def test_invalid_stage_is_not_python_negative_index(self):
        with self.assertRaises(ValueError):
            release_stage('consulting', -1)


if __name__ == '__main__':
    unittest.main()
