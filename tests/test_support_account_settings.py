"""Additional production page accounts preserve both existing account registries."""
import unittest

from pydantic import ValidationError
from sites.support.config import SupportSettings


def account(number):
    return dict(id=str(number) * 32, username=f'account-{number}', role='rev',
                devrev_user_id=f'don:identity:dvrv-jp-1:devo/6M2YuzjOnn:revu/{number}',
                conversation_id=f'don:core:dvrv-jp-1:devo/6M2YuzjOnn:conversation/{number}')


class ProductionPageAccountSettingsTest(unittest.TestCase):
    def config(self, **kwargs):
        return SupportSettings(_env_file=None, mode='conversation-production', **kwargs)

    def test_existing_registries_remain_available(self):
        cfg = self.config(preview_accounts=[account(1)], production_accounts=[account(2)],
                          production_page_accounts=[account(3)])
        self.assertEqual([a.username for a in cfg.configured_accounts],
                         ['account-1', 'account-2', 'account-3'])

    def test_duplicate_identity_across_registries_is_rejected(self):
        duplicate = account(2)
        duplicate['devrev_user_id'] = account(1)['devrev_user_id']
        with self.assertRaises(ValidationError):
            self.config(production_accounts=[account(1)], production_page_accounts=[duplicate])

    def test_page_accounts_are_excluded_outside_production_mode(self):
        cfg = SupportSettings(_env_file=None, mode='disabled', production_page_accounts=[account(1)])
        self.assertEqual(cfg.configured_accounts, [])
