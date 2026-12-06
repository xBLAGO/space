"""Pure destination/consent guards: no application DB, network or credentials."""
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from tools import staging_help53 as s

class DestinationTests(unittest.TestCase):
    def cfg(self):return {'SPACE_ID':s.SPACE,'BLAGO_HELP53_APPROVED':'synthetic-only','BLAGO_STAGING_APPROVED':'synthetic-only','BLAGO_STAGING_HELP':'synthetic-only','BLAGO_STAGING_BIOGRAPHY':'synthetic-only','BLAGO_STAGING_ORIGIN':s.ORIGIN,'BLAGO_STAGING_MODE':'scripted','BLAGO_STAGING_INVITE':'synthetic-only-invitation-12345'}
    def test_only_exact_new_space(self):
        for field,value in [('SPACE_ID','RomanMaloev/blago-staging'),('SPACE_ID','xBLAGO/blago-staging-help53'),('BLAGO_STAGING_ORIGIN','http://'+s.HOST),('BLAGO_STAGING_MODE','hf')]:
            with self.subTest(field=field,value=value),patch.dict(os.environ,self.cfg()|{field:value},clear=True):
                with self.assertRaises(ValueError):s.settings()
    def test_all_approvals_explicit_and_no_defaults(self):
        for field in ('BLAGO_HELP53_APPROVED','BLAGO_STAGING_APPROVED','BLAGO_STAGING_HELP','BLAGO_STAGING_BIOGRAPHY','BLAGO_STAGING_INVITE'):
            with self.subTest(field=field),patch.dict(os.environ,self.cfg()|{field:''},clear=True):
                with self.assertRaises(ValueError):s.settings()
        with patch.dict(os.environ,self.cfg(),clear=True):self.assertEqual(s.settings(),self.cfg()['BLAGO_STAGING_INVITE'])
    def test_cookie_and_logout_same_partition_scope(self):
        h=object.__new__(s.Handler);h.server=SimpleNamespace(origin=s.ORIGIN)
        for clear in (False,True):
            cookie=h._cookie('' if clear else 'synthetic',clear)
            for attribute in ('Path=/','HttpOnly','Secure','SameSite=None','Partitioned'):self.assertIn(attribute,cookie)
            self.assertNotIn('Domain=',cookie);self.assertIn('Max-Age=0' if clear else 'Max-Age=604800',cookie)
        h.server.origin='https://romanmaloev-blago-staging.hf.space'
        with self.assertRaises(ValueError):h._cookie('synthetic')
