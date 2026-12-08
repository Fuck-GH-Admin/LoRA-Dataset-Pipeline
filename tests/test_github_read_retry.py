import subprocess
import unittest
from unittest.mock import patch
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import coordinator_v2_cli as cli

class GitHubReadRetryTests(unittest.TestCase):
    def test_get_retries_502_then_succeeds(self):
        ok=subprocess.CompletedProcess([],0,b'{"ok":true}',b'')
        bad=subprocess.CompletedProcess([],1,b'',b'gh: Server Error (HTTP 502)')
        with patch.object(cli.subprocess,'run',side_effect=[bad,bad,ok]) as run, patch.object(cli.time,'sleep') as sleep:
            self.assertEqual(cli.gh('actions/runs/1/jobs',sleep=sleep),{'ok':True})
        self.assertEqual(run.call_count,3); self.assertEqual([x.args[0] for x in sleep.call_args_list],[1,2])
    def test_write_is_never_retried(self):
        bad=subprocess.CompletedProcess([],1,b'',b'HTTP 503')
        with patch.object(cli.subprocess,'run',return_value=bad) as run, patch.object(cli.time,'sleep') as sleep:
            with self.assertRaises(cli.ProtocolError): cli.gh('actions/jobs/1/rerun','POST')
        self.assertEqual(run.call_count,1); sleep.assert_not_called()
    def test_404_missing_is_not_retried(self):
        bad=subprocess.CompletedProcess([],1,b'',b'HTTP 404 Not Found')
        with patch.object(cli.subprocess,'run',return_value=bad) as run:
            self.assertIsNone(cli.gh('contents/missing','GET',missing=True))
        self.assertEqual(run.call_count,1)

if __name__=='__main__': unittest.main()
