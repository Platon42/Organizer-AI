"""Offline integration tests. Only operate in a fresh temporary directory."""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.core import smart, executor


class MockAPI(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.send_header('Content-length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != '/v1/models':
            self.send_error(404)
            return
        self.send({'data': [{'id': 'plan'}, {'id': 'sort'}]})

    def do_POST(self):
        if self.path != '/v1/chat/completions':
            self.send_error(404)
            return
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.calls.append(payload)
        self.send({'choices': [{'message': {'content': json.dumps(self.server.answer)}}],
                   'usage': {'completion_tokens': 9, 'total_tokens': 42}})


class SmartTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), MockAPI)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.files = []
        for name in ['a', 'b']:
            folder = self.root / name
            folder.mkdir()
            path = folder / 'тест.txt'
            path.write_text('Договор ' + name, encoding='utf8')
            self.files.append(str(path))
        self.opts = dict(root=temp.name, target=temp.name, paths=self.files, model='sort',
                         lang='ru', folders=['Работа/Банк', 'Дом'], chars=200, timeout=5,
                         base=f'http://127.0.0.1:{self.server.server_port}/v1')
        self.server.calls = []
        self.server.answer = {'items': [{'id': 1, 'folder': 0, 'reason': 'B'},
                                        {'id': 0, 'folder': 0, 'reason': 'A'}]}

    def run_op(self, op, **options):
        return smart.dispatch(op, {**self.opts, **options})

    def test_api(self):
        self.assertEqual(self.run_op('models')['models'], ['plan', 'sort'])
        self.server.answer = {'ok': True}
        self.assertTrue(self.run_op('test')['ok'])
        self.server.answer = {'folders': self.opts['folders']}
        self.assertEqual(self.run_op('suggest', model='plan')['folders'], self.opts['folders'])
        call = self.server.calls[-1]
        self.assertEqual(call['model'], 'plan')
        payload = call['messages'][1]['content']
        self.assertIn('Договор a', payload)
        self.assertNotIn(str(self.root), payload)
        self.assertNotIn(self.root.name, payload)

    def test_manual_id_and_no_content(self):
        with patch.object(Path, 'open', side_effect=AssertionError('unexpected read')):
            result = self.run_op('classify', model='custom/v2', chars=0)
        self.assertEqual(self.server.calls[-1]['model'], 'custom/v2')
        self.assertNotIn('Договор', self.server.calls[-1]['messages'][1]['content'])
        self.assertEqual(result['usage']['tokens'], 42)
        self.assertEqual([r['reason'] for r in result['rows']], ['A', 'B'])

    def test_fail_closed(self):
        self.server.answer = {'items': [{'id': 0, 'folder': 0}, {'id': 0, 'folder': 1},
                                        {'id': 1, 'folder': '../../x'}, {'id': 23, 'folder': 1}]}
        self.assertFalse(any(r['folder'] for r in self.run_op('classify')['rows']))
        self.server.answer = {'folders': ['X/../Y']}
        with self.assertRaises(ValueError):
            self.run_op('suggest')

    def test_invalid_folders(self):
        for name in ('', '../a', 'A//B', '/x', r'a\b', 'X:foo', 'com1.txt', 'NUL', 'a.', 'a/b/c/d', 'a\x00b'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                smart.folders([name])
        with self.assertRaises(ValueError):
            smart.folders(['Home', 'HOME'])

    def test_endpoint(self):
        for base in ('http://localhost.evil/v1', 'https://other.invalid', 'http://127.0.0.1@other.invalid',
                     'http://localhost/v1?token=x', 'file:///local'):
            with self.subTest(base=base), self.assertRaises(ValueError):
                smart.endpoint({'base': base})
        self.assertEqual(smart.endpoint({'base': 'https://example.org/v1/', 'remote': True}),
                         'https://example.org/v1')

    def test_unavailable(self):
        result = self.run_op('classify', paths=[str(self.root.parent / 'outside'), str(self.root / 'x.tmp')])
        self.assertTrue(all(not r['stamp'] for r in result['rows']))
        self.assertFalse(self.server.calls)

    def test_stale(self):
        rows = self.run_op('classify')['rows']
        plan = self.run_op('preview', rows=rows)['plan']
        Path(self.files[0]).write_text('changed')
        for action, data in [('preview', rows), ('verify', plan)]:
            with self.assertRaises(ValueError):
                self.run_op(action, rows=data)

    def test_taken_after_preview(self):
        plan = self.run_op('preview', rows=self.run_op('classify')['rows'])['plan']
        dst = Path(plan[0]['dst'])
        dst.parent.mkdir(parents=True)
        dst.write_text('another file')
        with self.assertRaises(ValueError):
            self.run_op('verify', rows=plan)
        self.assertEqual(dst.read_text(), 'another file')

    def test_preview_execute_undo(self):
        plan = self.run_op('preview', rows=self.run_op('classify')['rows'])['plan']
        self.assertNotEqual(plan[0]['dst'], plan[1]['dst'])
        self.assertFalse((self.root / 'Работа').exists())
        self.assertTrue(self.run_op('verify', rows=plan)['ok'])
        log = []
        with patch.object(executor, '_sync_index_after_move'), \
                patch.object(executor.db, 'log_operation', side_effect=lambda batch, action, src, dst:
                             log.append(dict(action=action, src=src, dst=dst))), \
                patch.object(executor.db, 'list_operations', return_value=log), \
                patch.object(executor.db, 'mark_undone'):
            result = executor.execute(plan, batch_id='test')
            self.assertTrue(all(r['ok'] for r in result['results']))
            self.assertTrue(all(Path(r['dst']).exists() for r in plan))
            self.assertEqual(executor.undo('test')['undone'], 2)
        self.assertEqual([Path(p).read_text(encoding='utf8') for p in self.files], ['Договор a', 'Договор b'])


if __name__ == '__main__':
    unittest.main()
