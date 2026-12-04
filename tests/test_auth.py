import asyncio
import unittest
from unittest.mock import patch

from app import BearerAuth


class AuthTests(unittest.TestCase):
    def request(self, mode='enforce', token='test-only-token', path='/api/recent', headers=(), method='GET'):
        messages = []
        async def downstream(scope, receive, send):
            await send({'type': 'http.response.start', 'status': 204, 'headers': []})
            await send({'type': 'http.response.body', 'body': b''})
        async def receive():
            raise AssertionError('Authentication must not read the request body')
        async def send(message):
            messages.append(message)
        scope = {'type': 'http', 'path': path, 'method': method, 'headers': list(headers),
                 'client': ('192.0.2.8', 1234)}
        asyncio.run(BearerAuth(downstream, mode, token)(scope, receive, send))
        return messages

    def test_enforce_all_routes_methods_and_unknown_api(self):
        for path in ['/api', '/api/', '/api/remember', '/api/recall', '/api/recent',
                     '/api/projects', '/api/retag', '/api/forget', '/api/future']:
            for method in ['GET', 'POST', 'OPTIONS', 'DELETE']:
                with self.subTest(path=path, method=method):
                    result = self.request(path=path, method=method)
                    self.assertEqual(result[0]['status'], 401)
                    self.assertIn((b'www-authenticate', b'Bearer'), result[0]['headers'])

    def test_valid_token_constant_time(self):
        with patch('app.hmac.compare_digest', wraps=__import__('hmac').compare_digest) as compare:
            self.assertEqual(self.request(headers=[(b'authorization', b'bEaReR test-only-token')])[0]['status'], 204)
            compare.assert_called_once_with(b'test-only-token', b'test-only-token')

    def test_reject_invalid_and_duplicate_headers(self):
        for headers in [[], [(b'authorization', b'Basic test-only-token')],
                        [(b'authorization', b'Bearer wrong')], [(b'authorization', b'Bearer')],
                        [(b'authorization', b'Bearer ')], [(b'authorization', b'Bearer \xff')],
                        [(b'authorization', b'Bearer test-only-token')]*2]:
            with self.subTest(headers=headers):
                self.assertEqual(self.request(headers=headers)[0]['status'], 401)

    def test_warn_logs_only_client_metadata(self):
        with self.assertLogs('uvicorn.error', level='WARNING') as logs:
            self.assertEqual(self.request(mode='warn', headers=[
                (b'authorization', b'Bearer secret-not-for-logs'),
                (b'user-agent', b'test-agent\nforged-line')])[0]['status'], 204)
        message = logs.output[0]
        self.assertIn('192.0.2.8', message)
        self.assertIn('test-agent\\nforged-line', message)
        self.assertNotIn('\n', message)
        self.assertNotIn('secret-not-for-logs', message)
        self.assertNotIn('/api/recent', message)

    def test_warn_authenticated_and_off_are_quiet(self):
        with patch('app.logging.getLogger') as logger:
            self.assertEqual(self.request(mode='off')[0]['status'], 204)
            self.assertEqual(self.request(mode='warn', headers=[
                (b'authorization', b'Bearer test-only-token')])[0]['status'], 204)
            logger.assert_not_called()

    def test_health_and_shell_public(self):
        for path in ['/', '/health', '/apiculture']:
            self.assertEqual(self.request(path=path)[0]['status'], 204)

    def test_configuration_fail_closed(self):
        for mode, token in [('typo', 'test'), ('enforce', ''), ('enforce', '   ')]:
            with self.assertRaises(RuntimeError):
                BearerAuth(None, mode, token)
        for mode in ['off', 'warn']:
            BearerAuth(None, mode, '')


class RoutingTests(unittest.TestCase):
    def request(self, path, method='GET', authorized=False):
        import app as gateway
        from fastapi import FastAPI
        protected = FastAPI()
        protected.include_router(gateway.app.router)
        protected.add_middleware(BearerAuth, mode='enforce', token='test-only-token')
        messages = []
        async def receive():
            await asyncio.sleep(0)
            return {'type': 'http.request', 'body': b'', 'more_body': False}
        async def send(message):
            messages.append(message)
        scope = {'type': 'http', 'path': path, 'raw_path': path.encode(), 'method': method,
                 'headers': [(b'authorization', b'Bearer test-only-token')] if authorized else [],
                 'client': ('192.0.2.8', 1234), 'server': ('test', 80), 'scheme': 'http',
                 'query_string': b'', 'root_path': '', 'http_version': '1.1',
                 'asgi': {'version': '3.0', 'spec_version': '2.4'}}
        asyncio.run(protected(scope, receive, send))
        return messages

    def test_real_router_blocks_before_validation_or_database(self):
        with patch('app.conn', side_effect=AssertionError('Database must not be reached')) as conn:
            for path, method in [('/api/recent', 'GET'), ('/api/projects', 'GET'),
                                 ('/api/remember', 'POST'), ('/api/recall', 'POST'),
                                 ('/api/retag', 'POST'), ('/api/forget', 'POST')]:
                self.assertEqual(self.request(path, method)[0]['status'], 401)
            conn.assert_not_called()

    def test_authenticated_request_reaches_validation(self):
        self.assertEqual(self.request('/api/remember', 'POST', authorized=True)[0]['status'], 422)

    def test_real_health_public(self):
        self.assertEqual(self.request('/health')[0]['status'], 200)
