import unittest
from unittest.mock import patch, AsyncMock
from iwright.apps import match_processes, terminate


class AppTests(unittest.IsolatedAsyncioTestCase):
    def test_match(self):
        apps = [dict(path='/var/X Y.app', bundleIdentifier='x')]
        rows = [dict(executableURL=dict(relative='file:///private/var/X%20Y.app/'+path),
                     processIdentifier=i) for i,path in enumerate(['X','PlugIns/Q.appex/Q'],12)]
        self.assertEqual(match_processes(apps, rows), {'x':12})

    async def test_terminate(self):
        with patch('iwright.apps.running_apps', AsyncMock(return_value={'x':12})), \
                patch('iwright.apps.DvtProvider'), patch('iwright.apps.ProcessControl') as service:
            ctrl = service.return_value.__aenter__.return_value
            ctrl.process_identifier_for_bundle_identifier.side_effect = [14,12,0]
            self.assertFalse(await terminate(None, 'other'))
            with self.assertRaises(RuntimeError):
                await terminate(None,'x')
            ctrl.kill.assert_not_called()
            self.assertTrue(await terminate(None,'x'))
            ctrl.kill.assert_awaited_once_with(12)
