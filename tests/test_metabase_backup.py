"""Exercise restore activation and rollback without touching a running database."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import metabase_backup


class RestoreSwitchTest(unittest.TestCase):
    def restore(self, fail_second_rename=False):
        calls = []

        def pg(user, program, *args, **kwargs):
            calls.append((program, args))
            return subprocess.CompletedProcess([], 0, stdout='2\n')

        def rename(user, source, target):
            calls.append(('rename', source, target))
            if fail_second_rename and source.startswith('mb_restore_'):
                raise RuntimeError('simulated activation failure')

        def docker(*args, **kwargs):
            calls.append(('docker', *args))

        with tempfile.TemporaryDirectory() as directory:
            dump = Path(directory) / 'test.dump'
            dump.write_bytes(b'fake dump; pg_restore is mocked')
            with patch.object(metabase_backup, 'pg', side_effect=pg), \
                 patch.object(metabase_backup, 'rename_db', side_effect=rename), \
                 patch.object(metabase_backup, 'docker', side_effect=docker):
                if fail_second_rename:
                    with self.assertRaisesRegex(RuntimeError, 'simulated activation failure'):
                        metabase_backup.restore('taximeter', dump, True)
                else:
                    metabase_backup.restore('taximeter', dump, True)
        return calls

    def test_activation_preserves_previous_database(self):
        calls = self.restore()
        renames = [c for c in calls if c[0] == 'rename']
        self.assertEqual(renames[0][1], 'metabase')
        self.assertTrue(renames[0][2].startswith('mb_previous_'))
        self.assertTrue(renames[1][1].startswith('mb_restore_'))
        self.assertEqual(renames[1][2], 'metabase')
        self.assertEqual([c[1:] for c in calls if c[0] == 'docker'], [('stop', 'metabase'), ('start', 'metabase')])

    def test_activation_failure_rolls_back_name_and_restarts(self):
        calls = self.restore(fail_second_rename=True)
        renames = [c for c in calls if c[0] == 'rename']
        self.assertEqual(renames[2][1], renames[0][2])
        self.assertEqual(renames[2][2], 'metabase')
        self.assertEqual([c[1:] for c in calls if c[0] == 'docker'], [('stop', 'metabase'), ('start', 'metabase')])


if __name__ == '__main__':
    unittest.main()
