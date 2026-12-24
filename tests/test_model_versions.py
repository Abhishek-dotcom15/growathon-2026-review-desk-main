"""Check existing workspaces against reviews the two model editions classify differently."""

from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import create_app
from feedback.classifier import get_provider
from feedback.hosted import MODEL, operate, prepare
from feedback.intake import prepare_batch
from feedback.runner import analyze_run
from feedback.store import Store


V1 = 'review-en-es-1/schema-1/taxonomy-1/redaction-1/local-1'
V2 = 'review-en-es-1/schema-1/taxonomy-1/redaction-1/local-2'
PAYMENT = 'My first payment went through twice.'
NINE_REVIEWS = ('text\n' + (PAYMENT + '\n') * 9).encode()


class ModelVersions(unittest.TestCase):
    def test_new_workspaces_use_the_new_default(self):
        hosted = operate('step', {'document': prepare(NINE_REVIEWS)})
        self.assertEqual(hosted['report']['run']['version'], V2)
        self.assertEqual(hosted['report']['cards'][0]['category'], 'price_billing')
        for version, category in ((None, 'price_billing'), (V2, 'price_billing'), (V1, 'other')):
            provider = get_provider('local', version=version)
            observation = provider.classify('R01', PAYMENT)['observations'][0]
            self.assertEqual((observation['category'], observation['quote']), (category, PAYMENT[:-1]))
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            get_provider('local', version='unsupported-version')

    def test_hosted_partial_completed_and_legacy_checkpoints_keep_the_original_model(self):
        original = {**prepare(NINE_REVIEWS), 'version': V1}
        with patch.object(MODEL, 'classify', side_effect=AssertionError('Old work used the new model')):
            partial = operate('step', {'document': original})
            self.assertEqual((partial['report']['coverage']['analyzed'], partial['report']['run']['version']), (8, V1))
            # The earliest public release stored just the processed count and edits.
            for legacy in (False, True):
                with self.subTest(legacy=legacy):
                    doc = dict(partial['document'])
                    if legacy:
                        del doc['committed']
                    final = operate('step', {'document': doc})
                    self.assertEqual(final['report']['run']['model'], 'shop-review-knn-en-es-1')
                    self.assertEqual([(c['category'], c['count']) for c in final['report']['cards']], [('other', 9)])
                    edit = dict(review_id='R09', observation_index=0, category='price_billing', polarity='negative',
                                reason='Verified the payment description.', revision=final['report']['revision'])
                    changed = operate('correct', {'document': final['document'], 'edit': edit})
                    self.assertEqual(changed['report']['corrections'][0]['original']['category'], 'other')
                    saved = dict(changed['document'])
                    if legacy:
                        del saved['committed']
                    # Reloading a finished document retains timestamps, revision, edits, and export bytes.
                    self.assertEqual(operate('step', {'document': saved}), changed)
                    self.assertEqual(operate('step', {'document': final['document']}), final)
            self.assertEqual(partial['report']['cards'][0]['count'], 8)

    def test_desktop_resumes_old_worker_and_exports_immutable_old_revisions(self):
        old_provider = get_provider('local', version=V1)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'existing.db'
            store = Store(path)
            run = store.create_run(prepare_batch(NINE_REVIEWS), old_provider.meta)

            def interrupt_after_first(state):
                if state['reviews'][0]['state'] == 'analyzed':
                    raise InterruptedError('Fixture simulated desktop shutdown')

            with self.assertRaises(InterruptedError):
                analyze_run(store, run, old_provider, on_progress=interrupt_after_first)
            partial = store.snapshot(run)
            self.assertEqual(partial['coverage']['analyzed'], 1)
            with TestClient(create_app(path), base_url='http://localhost') as client:
                base = '/api/runs/' + run
                old_revision = {'revision': partial['revision']}
                prior_export = client.get(base + '/export', params=old_revision).content
                self.assertEqual(client.post(base + '/analyze').json(), {'started': True})
                for _ in range(250):
                    status = client.get(base + '/progress').json()
                    if not status['active']:
                        break
                    time.sleep(.02)
                self.assertFalse(status['active'])
                self.assertIsNone(status['error'])
                done = client.get(base + '/report').json()
                self.assertEqual((done['run']['version'], done['run']['calls']), (V1, 9))
                self.assertEqual([(c['category'], c['count']) for c in done['cards']], [('other', 9)])
                self.assertEqual(client.post(base + '/analyze').json(), {'started': False})
                edit = dict(review_id='R01', observation_index=0, category='price_billing', polarity='negative',
                            reason='Verified the payment description.', revision=done['revision'])
                changed = client.post(base + '/correct', json=edit).json()
                self.assertEqual(changed['run']['version'], V1)
                self.assertEqual(changed['corrections'][0]['corrected']['category'], 'price_billing')
                self.assertEqual(client.get(base + '/export', params=old_revision).content, prior_export)
                self.assertEqual(client.get(base + '/report', params=old_revision).json(), partial)
