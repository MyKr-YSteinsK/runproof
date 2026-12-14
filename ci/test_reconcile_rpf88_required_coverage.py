"""RPF89 rev-3 controls; original Runtime test methods are never executed.
The twelve rev-1 rejection/schema controls remain alongside physical fixtures.
"""
import ast
import copy
import os
import re
import sqlite3
import time
import uuid
from contextlib import closing
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('r89',Path(__file__).with_name('reconcile-rpf88-required-coverage.py'))
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)


def hosted_environment(**values):
    # patch.dict clears the process environment on exit. Windows drops empty Git config
    # values on restore, breaking later subprocesses. These checks only read os.environ.
    env = {**os.environ, 'GITHUB_ACTIONS': 'true', **values}
    return patch.object(r.os, 'environ', env)


class ProductCoverage(unittest.TestCase):
    def setUp(self):
        self.scope = json.loads((r.ROOT / r.PRODUCT_SCOPE_PATH).read_bytes())
        self.excluded = [dict(id=method, required=True, route=group['route'], effective_actual='UNAVAILABLE')
                         for group in self.scope['exclusions'] for method in group['ids']]
        self.portable = dict(id='test_product.Current.test_readback', required=True,
                             route='PORTABLE', effective_actual='PASS')

    def test_only_explicit_method_ids_leave_scope(self):
        required = [
            ('test_other.Private.test_unreviewed_evidence', 'FROZEN_PRIVATE_ARTIFACT'),
            ('test_effectwitness_pge_r78.FrozenAcceptanceTests.test_new_unreviewed_check', 'FROZEN_PRIVATE_ARTIFACT'),
            ('test_effectwitness_pge_r73r2.RunnerContractTests.test_new_unreviewed_check', 'DEDICATED_RUNNER'),
            ('test_effectwitness_pge_r68.R68Tests.test_new_unreviewed_sdk_check', 'LEGACY_SDK_PRECONDITION'),
            ('test_effectwitness_pge_r73.FactoryContractTests.test_factory_is_still_required', 'WINDOWS_NATIVE'),
        ]
        missing = [dict(id=method, required=True, route=route, effective_actual='UNAVAILABLE')
                   for method, route in required]
        component = dict(self.portable, id='test_effectwitness_pge_r78.ComponentTests.test_component_12_no_unknown_unlock')
        rows = [*self.excluded, *missing, component, dict(self.portable, effective_actual='SKIP')]
        coverage = r.product_coverage(rows, self.scope)
        self.assertEqual((coverage['inventory'], coverage['required'], coverage['passed'], coverage['skipped'],
                          coverage['unavailable'], coverage['status']),
                         (len(rows), len(missing) + 2, 1, 1, len(missing), 'BLOCKED'))
        self.assertEqual(coverage['out_of_scope'], sorted(row['id'] for row in self.excluded))

    def test_coverage_can_be_satisfied_when_every_applicable_result_is_present(self):
        rows = [*self.excluded, self.portable]
        coverage = r.product_coverage(rows, self.scope)
        self.assertEqual((coverage['required'], coverage['passed'], coverage['unavailable'],
                          coverage['status']), (1, 1, 0, 'SATISFIED'))
        summary = r.format_product_summary(coverage, rows)
        self.assertNotIn('Missing group', summary)
        self.assertNotIn('<details>', summary)

    def test_windows_scope_requires_exact_method_and_route(self):
        archived = dict(self.portable, id='test_legacy.Windows.test_old_launcher',
                        route='WINDOWS_NATIVE', effective_actual='UNAVAILABLE')
        current = dict(archived, id='test_legacy.Windows.test_new_required_check')
        scope = {'policy': 'product-runtime/v1', 'exclusions': [
            {'route': 'WINDOWS_NATIVE', 'reason': 'Archived launcher', 'ids': [archived['id']]},
        ]}
        coverage = r.product_coverage([archived, current, self.portable], scope)
        self.assertEqual((coverage['status'], coverage['required'], coverage['unavailable']), ('BLOCKED', 2, 1))
        with self.assertRaisesRegex(r.Invalid, '^PRODUCT_SCOPE_ROUTE$'):
            r.product_coverage([dict(archived, route='DEDICATED_RUNNER'), current, self.portable], scope)

    def test_old_owner_scope_keeps_unlisted_methods_required(self):
        archived = dict(self.portable, id='test_legacy.Suite.test_old_journal',
                        route='LEGACY_OWNER_ROOT', effective_actual='UNAVAILABLE')
        other = dict(archived, id='test_legacy.Suite.test_other_journal')
        scope = {'policy': 'product-runtime/v1', 'exclusions': [
            {'route': 'LEGACY_OWNER_ROOT', 'reason': 'Archived journal', 'ids': [archived['id']]},
        ]}
        coverage = r.product_coverage([archived, other, self.portable], scope)
        self.assertEqual(coverage['out_of_scope'], [archived['id']])
        self.assertEqual((coverage['status'], coverage['required'], coverage['unavailable']), ('BLOCKED', 2, 1))
        with self.assertRaisesRegex(r.Invalid, '^PRODUCT_SCOPE_ROUTE$'):
            r.product_coverage([dict(archived, route='WINDOWS_NATIVE'), other, self.portable], scope)

    def test_summary_groups_current_missing_methods_only(self):
        archived = dict(self.portable, id='test_legacy.Windows.test_old_launcher',
                        route='WINDOWS_NATIVE', effective_actual='UNAVAILABLE')
        scope = {'policy': 'product-runtime/v1', 'exclusions': [
            {'route': 'WINDOWS_NATIVE', 'reason': 'Archived launcher', 'ids': [archived['id']]},
        ]}
        rows = [
            archived,
            dict(archived, id='test_current.Windows.test_native'),
            dict(archived, id='test_current.Runner.test_receipt_b', route='DEDICATED_RUNNER'),
            dict(archived, id='test_current.Runner.test_receipt_a', route='DEDICATED_RUNNER'),
            dict(self.portable, effective_actual='SKIP'),
            dict(self.portable, id='test_current.Portable.test_available'),
        ]
        summary = r.format_product_summary(r.product_coverage(rows, scope), rows)
        self.assertIn('3 missing required results', summary)
        self.assertIn('| Dedicated runner (`DEDICATED_RUNNER`) | 2 |', summary)
        self.assertIn('| Windows native (`WINDOWS_NATIVE`) | 1 |', summary)
        self.assertIn('<summary>Dedicated runner (2 missing)</summary>', summary)
        self.assertIn('<summary>Windows native (1 missing)</summary>', summary)
        self.assertEqual(summary.count('<details>'), 2)
        self.assertEqual([group.split('\n```', 1)[0].splitlines() for group in summary.split('```text\n')[1:]],
                         [['test_current.Runner.test_receipt_a', 'test_current.Runner.test_receipt_b'],
                          ['test_current.Windows.test_native']])

    def test_inconsistent_or_empty_scope_is_refused(self):
        for rows, reason in [
            (self.excluded, 'PRODUCT_EMPTY_SCOPE'),
            (self.excluded[1:] + [self.portable], 'PRODUCT_SCOPE_INVENTORY'),
            (self.excluded + [self.portable] * 2, 'PRODUCT_METHOD_ID'),
            ([dict(self.excluded[0], route='PORTABLE'), *self.excluded[1:], self.portable], 'PRODUCT_SCOPE_ROUTE'),
            (self.excluded + [dict(self.portable, effective_actual='ERROR')], 'PRODUCT_METHOD_STATUS'),
            (self.excluded + [dict(self.portable, effective_actual='SKIP', route='WINDOWS_NATIVE')], 'PRODUCT_SKIP_ROUTE'),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(r.Invalid, reason):
                r.product_coverage(rows, self.scope)

    def test_scope_groups_reject_duplicates_wildcards_and_unknown_routes(self):
        group = self.scope['exclusions'][0]
        for changed, reason in [
            ([group, group], 'PRODUCT_SCOPE_METHOD'),
            ([dict(group, ids=['test_effectwitness_pge_r73r2.RunnerContractTests.*'])], 'PRODUCT_SCOPE_METHOD'),
            ([dict(group, route='UNKNOWN_ROUTE')], 'PRODUCT_SCOPE_GROUP_ROUTE'),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(r.Invalid, reason):
                r.exclusion_routes(dict(self.scope, exclusions=changed))

    def test_scope_file_must_match_the_candidate_commit(self):
        commit = r.git('rev-parse', 'HEAD').decode().strip()
        scope, digest = r.load_product_scope(commit)
        raw = (r.ROOT / r.PRODUCT_SCOPE_PATH).read_bytes().replace(b'\r\n', b'\n')
        self.assertEqual(scope, self.scope)
        self.assertEqual(digest, r.sha(raw))
        with patch.object(r, 'git', return_value=b'{}'), self.assertRaisesRegex(r.Invalid, 'PRODUCT_SCOPE_SOURCE'):
            r.load_product_scope(commit)

    def test_one_final_coverage_command_and_exact_workflow_identity(self):
        path = '.github/workflows/release-gate.yml'
        raw = (r.ROOT / path).read_bytes().replace(b'\r\n', b'\n')
        reviewed = r.git('cat-file', 'blob', r.PINS[path])
        self.assertEqual(r.workflow_source(raw, reviewed), raw)
        self.assertEqual(raw.count(b'ci/reconcile-rpf88-required-coverage.py enforce'), 1)
        self.assertNotIn(b'ci/reconcile-rpf86-required-coverage.py enforce', raw)
        self.assertIn(b'Check current product Runtime coverage\n        if: ${{ always() }}', raw)
        actions = re.findall(rb'uses: actions/[a-z-]+@([a-f0-9]{40}) ', raw)
        self.assertEqual(len(actions), raw.count(b'uses: actions/'))
        self.assertEqual(len(set(actions)), 5)
        for changed in (raw.replace(actions[0], b'0' * 40, 1), raw.replace(b'set -euo pipefail', b'set +e'), raw + b'\n  new-job: {}\n'):
            with self.assertRaisesRegex(r.Invalid, 'WORKFLOW_UNAUTHORIZED_DELTA'):
                r.workflow_source(changed, reviewed)

    def test_admission_counts_follow_current_results_and_preserve_new_gaps(self):
        context = SimpleNamespace(run='local', attempt='1', commit='a'*40, synthetic=True, job='LOCAL_SYNTHETIC_JOB')
        baseline = local_baseline(context)
        ids = r.load_pinned(r.R88).IDS
        original = r.derive(baseline, ids, {}, context)

        rows = baseline['effective_required']['methods']
        removed = next(row for row in rows if row['effective_actual'] == 'PASS' and row['route'] == 'PORTABLE')
        rows.remove(removed)
        rows.extend([
            dict(removed, id='test_new.Current.test_primary'),
            dict(removed, id='test_new.Optional.test_platform', original_actual='SKIP', effective_actual='SKIP'),
            dict(removed, id='test_new.Native.test_evidence', route='DEDICATED_RUNNER',
                 original_actual='UNAVAILABLE', effective_actual='UNAVAILABLE'),
        ])
        recount_baseline(baseline, rows)
        self.assertEqual(r.validate_baseline(baseline, context), 1)
        derived = r.derive(baseline, ids, {}, context)
        self.assertEqual(derived['effective_required']['required'], original['effective_required']['required'] + 2)
        self.assertEqual(derived['effective_required']['counts']['SKIP'], original['effective_required']['counts']['SKIP'] + 1)
        self.assertEqual(derived['unavailable_remaining'], original['unavailable_remaining'] + 1)
        self.assertEqual(derived['dedicated_unavailable_remaining'], original['dedicated_unavailable_remaining'] + 1)
        self.assertEqual(r.product_coverage(derived['effective_required']['methods'], self.scope)['status'], 'BLOCKED')
        fallback = r.derive(baseline, ids, {}, context, 'MISSING_EVIDENCE')
        self.assertEqual(fallback['unavailable_remaining'], derived['unavailable_remaining'] + len(ids))
        baseline['unavailable_remaining'] = 0
        with self.assertRaisesRegex(r.Invalid, 'BASELINE_COUNTS'):
            r.validate_baseline(baseline, context)


class Preconditions(unittest.TestCase):
    def test_source_pins_and_inventory(self):
        v=r.audit();self.assertEqual(len(v['selected']),18);self.assertEqual(len(v['excluded']),7);self.assertEqual(len(v['method_ast']),25)
        self.assertEqual(v['new_admissions'],0);self.assertFalse(v['baseline_counts_reverified'])
    def test_missing_clock_is_observed_not_inferred(self):
        v=r.audit();self.assertFalse(v['clock']['own_completion_clock_declared']);self.assertFalse(v['clock']['actual_run_evidence_read']);self.assertFalse(v['clock']['timestamp_inference_from_step_order'])
    def test_unidentifiable_schedules(self):
        self.assertEqual(r.model_observations(10,20),r.model_observations(30,20))
        with self.assertRaises(r.Invalid):r.model_observations(True,20)
    def test_both_admission_commands_refuse_before_any_receipt_io(self):
        for command in ['assess','enforce']:
            with patch.object(Path,'open',side_effect=AssertionError('NO_IO')),patch.object(Path,'stat',side_effect=AssertionError('NO_METADATA')),contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(r.main([command,'--rpf88',str(r.ROOT/'.local/rpf-old/forbidden'),'--output',str(r.ROOT/'docs/reviews/forbidden')]),2)
    def test_fake_hosted_env_cannot_enable_assessment(self):
        before = r.git('rev-parse', '--verify', 'HEAD')
        with hosted_environment(GITHUB_RUN_ID='1', GITHUB_SHA='a'*40), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(r.main(['assess','--synthetic']),2)
        self.assertEqual(r.git('rev-parse', '--verify', 'HEAD'), before)
    def test_json_duplicate_and_nonfinite(self):
        for raw in [b'{"a":1,"a":2}',b'{"a":NaN}',b'',b' '*8388609]:
            with self.assertRaises((r.Invalid,ValueError)):r.strict(raw)
    def test_schema_change_is_not_silently_accepted(self):
        raw=(r.ROOT/'ci/reconcile-rpf86-required-coverage.py').read_bytes()
        bad=raw.replace(b'return dict(native_receipt_sha256=',b'return dict(extra=True,native_receipt_sha256=')
        with self.assertRaises(r.Invalid):r.completion_evidence(bad)
    def test_source_drift_rejects(self):
        with patch.object(r,'git',return_value=b'bad'):
            with self.assertRaises(r.Invalid):r.pinned('ci/reconcile-rpf86-required-coverage.py',r.PINS['ci/reconcile-rpf86-required-coverage.py'])
    def test_runtime_not_imported(self):
        self.assertNotIn('runtime.tests.test_effectwitness_pge_r72',sys.modules)
        self.assertNotIn('runtime.tests.test_effectwitness_pge_dual',sys.modules)
    def test_no_derived_counts_or_release_claim(self):
        v=r.audit();self.assertNotIn('effective_required',v);self.assertFalse(v['release_eligible']);self.assertFalse(v['deployment_authorized'])
    def test_actual_cli_fail_closed(self):
        p=subprocess.run([sys.executable,'-B',str(r.ROOT/'ci/reconcile-rpf88-required-coverage.py'),'assess'],capture_output=True,timeout=10)
        self.assertEqual(p.returncode,2);self.assertIn(b'INVALID_GATE_INPUT',p.stderr);self.assertNotIn(b'unavailable_required=516',p.stdout)

def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True);r.write_exclusive(p,v)
def raw_write(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())

def recount_baseline(report, rows):
    original = r.Counter(row['original_actual'] for row in rows)
    effective = r.Counter(row['effective_actual'] for row in rows)
    dedicated = [row for row in rows if row['route'] == 'DEDICATED_RUNNER']
    report['original_router'] = dict(counts=dict(original), enforce_exit=int(original['UNAVAILABLE'] > 0),
                                     unavailable=original['UNAVAILABLE'],
                                     dedicated_unavailable=sum(row['original_actual'] == 'UNAVAILABLE' for row in dedicated))
    report['effective_required'] = dict(methods=rows, counts=dict(effective), required=len(rows))
    report['unavailable_remaining'] = effective['UNAVAILABLE']
    report['dedicated_unavailable_remaining'] = sum(row['effective_actual'] == 'UNAVAILABLE' for row in dedicated)

def local_baseline(c):
    prov=r.strict((r.ROOT/'spikes/rpf-87/coverage-provenance.json').read_bytes());matrix=r.strict((r.ROOT/'ci/runtime-contract-test-matrix.json').read_bytes())
    mods={Path(x['path']).stem:x for x in matrix['modules']};five={x['router_id'] for x in prov['exact_five_mapping']};unavailable=set(prov['original_unavailable_ids']);skips=set([i for i in prov['required_ids'] if i not in unavailable][:5]);rows=[]
    for tid in prov['required_ids']:
        mod,local=tid.split('.',1);row=mods[mod];route=row['default']
        for rule in row['rules']:
            if local==rule['selector'] or local.startswith(rule['selector']+'.'):route=rule['route']
        before='UNAVAILABLE' if tid in unavailable else 'SKIP' if tid in skips else 'PASS'
        rows.append(dict(id=tid,route=route,required=True,original_actual=before,effective_actual='PASS' if tid in five else before,source_lane='RPF86_DEDICATED' if tid in five else 'ORIGINAL_ROUTER'))
    report = dict(schema='rpf87-required-coverage-reconciliation-v1', run_id=c.run, attempt=c.attempt, commit=c.commit,
                  evidence_kind='LOCAL_SYNTHETIC_CONTROL_ONLY', admitted_dedicated=prov['exact_five_mapping'],
                  release_eligible=False, release_executed=False, deployment_authorized=False)
    recount_baseline(report, rows)
    return report

class CheckpointAdmission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.owner=r.local_owner();cls.root=cls.owner/('controls-'+uuid.uuid4().hex);cls.root.mkdir()
        cls.commit=r.git('rev-parse','HEAD').decode().strip();cls.p=r.load_pinned(r.R88);cls.source=cls.p.identity()
    def context(self,folder=None):
        folder=folder or self.root/uuid.uuid4().hex
        return r.Context('local','1',self.commit,True,folder)
    def fixture(self):
        c=self.context();c.root.mkdir();write(c.r87,local_baseline(c));r.stamp(c,'success')
        latest = time.monotonic_ns()

        def tick():
            # Several synthetic records can share one OS tick on Windows.
            nonlocal latest
            latest = max(time.monotonic_ns(), latest + 1)
            return latest

        # Two real short-lived Python controls emit ONLY protocol metadata.
        # They do not import/run BudgetTests. All candidate evidence is local.
        nrstart=tick();z=subprocess.run([sys.executable,'-B','-c',"import os,json;print(json.dumps({'pid':os.getpid(),'kind':'LOCAL_SYNTHETIC_CONTROL_ONLY'}))"],capture_output=True,timeout=10);self.assertEqual(z.returncode,0);pid=json.loads(z.stdout)['pid']
        root=c.r88;work=root/'native/work';work.mkdir(parents=True);(root/'native/pycache').mkdir()
        started=tick();frames=[];previous=None
        def event(kind,data):
            nonlocal previous
            f=dict(seq=len(frames),previous=previous,pid=pid,time_ns=tick(),source=self.source['harness_lf_sha256'],kind=kind,data=data);b=r.canonical(f)+b'\n';frames.append(b);previous=r.sha(b)
        event('INIT',dict(ids=self.p.IDS))
        for d in ('REPO','RUNTIME','TESTS','PACKAGE','EFFECTWITNESS'):event('LISTING',dict(event='os.listdir',directory_id=d,phase='MODULE_IMPORT',caller_kind='CPYTHON_FILEFINDER',decision='ALLOW'))
        calls=[]
        for idx,i in enumerate(self.p.IDS):
            event('STARTED',dict(id=i))
            if idx in (15,16):
                run='rpf72-'+format(idx,'016x');p=work/'rpf72'/run/'runs'/('run-'+str(idx))/'business/orders.sqlite3';p.parent.mkdir(parents=True)
                begin=tick()
                with closing(sqlite3.connect(p)) as db:
                    db.execute('CREATE TABLE refunds(amount_minor,status)');db.execute("INSERT INTO refunds VALUES(2500,'COMMITTED')")
                    db.execute('CREATE TABLE orders(refunded_minor,status)');db.execute("INSERT INTO orders VALUES(2500,'REFUNDED')")
                    db.execute('CREATE TABLE synthetic_provenance(method_index)');db.execute('INSERT INTO synthetic_provenance VALUES(?)',(idx,));db.commit()
                end=tick()
                for b in (False,True):calls.append(dict(method=i,target=p.relative_to(work).as_posix(),readonly=b,original_forwarded=True,start_ns=begin,end_ns=end))
                first=dict(seq=0,previous=None,event=dict(kind='OWNER',session_id=run,clock=tick(),context_sha256='a'*64));first['sha256']=r.sha(r.canonical(first));raw_write(work/'rpf72'/run/'wal.jsonl',r.canonical(first)+b'\n')
            event('STOP',dict(id=i,actual='PASS'))
        event('TERMINAL',dict(status='PASS'));journal=b''.join(frames);raw_write(root/'native/journal.jsonl',journal)
        rows=self.p.manifest(work);end=tick();guard=dict(denied={},denial_events=[],observed={'read':1,'write':1,'metadata':1},metadata_intercepts=['os.stat','os.lstat','Path.resolve'],native_boundary='SQLITE_CONNECT_TARGET_ADMISSION',arbitrary_native_syscalls='UNAVAILABLE_NOT_KERNEL_SANDBOX')
        n=dict(schema='rpf88-native-v1',status='PASS',ids=self.p.IDS,states=dict.fromkeys(self.p.IDS,'PASS'),tests_run=18,source=self.source,pid=pid,start_ns=started,end_ns=end,guard=guard,sqlite_calls=calls,sqlite_module_alias=True,sqlite_wrapper_restored=True,owner_descriptor_restored=True,original_source_unchanged=True,original_test_assertions_unchanged=True,test_only_owner_scope_substitution=True,physical_workspace_fresh=True,source_level='SYNTHETIC_OFFLINE_TEST',logical_owner='rpf-72',workspace_contract_bytes_historically_identical=False,physical_owner=work.relative_to(r.ROOT).as_posix(),manifest=rows,cache_empty=True,error=None,resources=self.p.RESOURCES)
        write(root/'native/child-result.json',n);raw_write(root/'native/output.log',z.stdout)
        nr=dict(mode='native',pid=pid,exit=0,timeout=False,truncated=False,child_exited=True,drain_joined=True,start_ns=nrstart,end_ns=tick(),stdout_sha256=r.sha(z.stdout),report_sha256=r.sha((root/'native/child-result.json').read_bytes()));write(root/'native/launch-receipt.json',nr)
        vrstart=tick();z2=subprocess.run([sys.executable,'-B','-c',"import os,json;print(json.dumps({'pid':os.getpid(),'kind':'LOCAL_SYNTHETIC_CONTROL_ONLY'}))"],capture_output=True,timeout=10);self.assertEqual(z2.returncode,0);vpid=json.loads(z2.stdout)['pid']
        vstart=tick();checked=self.p.validate_native(n,nr,self.source,work,journal)
        v=checked|dict(schema='rpf88-independent-v1',pid=vpid,native_pid=pid,start_ns=vstart,end_ns=tick(),source=self.source,native_report_sha256=nr['report_sha256'],resources=self.p.RESOURCES,original_tests_rerun=False)
        write(root/'verify/verification.json',v);raw_write(root/'verify/output.log',z2.stdout)
        vr=dict(mode='verify',pid=vpid,exit=0,timeout=False,truncated=False,child_exited=True,drain_joined=True,start_ns=vrstart,end_ns=tick(),stdout_sha256=r.sha(z2.stdout),report_sha256=r.sha((root/'verify/verification.json').read_bytes()));write(root/'verify/launch-receipt.json',vr)
        result=dict(schema='rpf88-result-v1',status='PASS',error=None,source=self.source,native_receipt=nr,verify_receipt=vr,states=n['states'],source_unchanged=True,guard_denied_count=0,native_report_sha256=nr['report_sha256'],verification_sha256=vr['report_sha256'],resources=self.p.RESOURCES)
        write(root/'result.json',result);write(root/'public-result.json',self.p.public_projection(result));write(c.root/'fixture-marker.json',dict(kind='LOCAL_SYNTHETIC_CONTROL_ONLY',original_methods_executed=False))
        return self.context(c.root),n,nr,v,vr
    def test_synthetic_full_positive_and_no_release(self):
        c,*_=self.fixture();v=r.assess_value(c);self.assertEqual(len(v['new_admitted']),18,v.get('not_admitted'));self.assertEqual(v['effective_required']['counts'],{'PASS':711,'SKIP':5,'UNAVAILABLE':516});self.assertEqual(v['dedicated_unavailable_remaining'],394);self.assertFalse(v['release_eligible']);self.assertEqual(v['evidence_kind'],'LOCAL_SYNTHETIC_CONTROL_ONLY')
        old=local_baseline(c)['effective_required']['methods'];new=v['effective_required']['methods'];self.assertEqual(sum(a!=b for a,b in zip(old,new)),18)
    def test_checkpoint_rejects_wrong_identity_source_time_and_pid(self):
        c,n,nr,v,vr=self.fixture();reader=r.Reader();base,_=r.legacy_revalidate(c,reader);stamp=r.strict(c.stamp.read_bytes());r.check_stamp(stamp,c,reader,nr,vr)
        for key,value in [('run_id','other'),('run_attempt','2'),('commit','a'*40),('github_job','OTHER'),('schema','wrong'),('rpf87_result_sha256','0'*64),('rpf89_stamp_source_lf_sha256','0'*64),('legacy_enforce_exit',0),('legacy_enforce_exit',2),('legacy_enforce_exit',True),('legacy_enforce_stdout_sha256','0'*64),('legacy_verified',True),('scope','INDEPENDENT_ISSUER'),('rpf87_step_outcome','failure'),('synthetic',False),('postcheck_monotonic_ns',nr['start_ns']),('postcheck_monotonic_ns',True),('postcheck_pid',nr['pid']),('postcheck_pid',vr['pid']),('extra',1)]:
            with self.subTest(key=key,value=value),self.assertRaises(r.Invalid):r.check_stamp(stamp|{key:value},c,reader,nr,vr)
    def test_stamp_outcome_and_existing_file_fail_before_revalidation(self):
        c=self.context();c.root.mkdir()
        with patch.object(r,'legacy_revalidate',side_effect=AssertionError('NO_LEGACY')),self.assertRaises(r.Invalid):r.stamp(c,'failure')
        write(c.stamp,{'occupied':True})
        with patch.object(r,'legacy_revalidate',side_effect=AssertionError('NO_LEGACY')),self.assertRaises(r.Invalid):r.stamp(c,'success')
    def test_stamp_legacy_invalid_does_not_create_receipt(self):
        c=self.context();c.root.mkdir()
        with patch.object(r,'legacy_revalidate',side_effect=r.Invalid('LEGACY_ENFORCE_EXIT')),self.assertRaises(r.Invalid):r.stamp(c,'success')
        self.assertFalse(c.stamp.exists())
        reader=r.Reader();reader.anchors['r87']='a'*64
        for code in (-1,2,True):
            with self.assertRaises(r.Invalid):r.checkpoint_value(c,reader,dict(exit=code,stdout_sha256='a'*64),'success')
    def test_18_atomic_mapping_negative_controls(self):
        c=self.context();base=local_baseline(c);ids=self.p.IDS
        for wrong in (ids[:-1],ids+[ids[0]],ids[:-1]+['runtime.tests.test_effectwitness_pge_r72.BudgetTests.'+self.p.EXCLUDED[-1]]):
            with self.assertRaises(r.Invalid):r.derive(base,wrong,{},c)
        for k,value in [('route','PORTABLE'),('effective_actual','SKIP'),('required',False),('source_lane','RPF86_DEDICATED')]:
            b=copy.deepcopy(base);next(x for x in b['effective_required']['methods'] if x['id']==ids[0].removeprefix('runtime.tests.'))[k]=value
            with self.assertRaises(r.Invalid):r.derive(b,ids,{},c)
        fallback=r.derive(base,ids,{},c,'DENIED');self.assertFalse(fallback['new_admitted']);self.assertEqual(fallback['unavailable_remaining'],534)
    def test_baseline_invalid_is_not_fallback_success(self):
        c=self.context();base=local_baseline(c)
        for k,value in [('run_id','wrong'),('commit','b'*40),('evidence_kind','HOSTED_SAME_RUN_PROCESS_RECEIPTS')]:
            with self.assertRaises(r.Invalid):r.validate_baseline(base|{k:value},c)
        b=copy.deepcopy(base);b['effective_required']['methods'].pop()
        with self.assertRaises(r.Invalid):r.validate_baseline(b,c)
        c.root.mkdir();write(c.r87,base|{'run_id':'wrong'})
        with self.assertRaises(r.Invalid):r.assess_value(c)
    def test_missing_private_evidence_atomically_keeps_534(self):
        c=self.context();c.root.mkdir();write(c.r87,local_baseline(c));r.stamp(c,'success')
        v=r.assess_value(c);self.assertEqual(v['unavailable_remaining'],534);self.assertFalse(v['new_admitted']);self.assertTrue(v['not_admitted'])
    def test_source_and_public_and_database_tampering(self):
        # Each counterexample is a distinct fresh fixture; never overwrite a
        # real receipt/Run. Pure report mutations use original pinned validator.
        c,n,nr,v,vr=self.fixture();work=c.r88/'native/work';journal=(c.r88/'native/journal.jsonl').read_bytes()
        changes=[lambda x:x['guard']['denied'].update(TEST=1),lambda x:x['states'].pop(self.p.IDS[0]),lambda x:x['ids'].append(self.p.IDS[0]),lambda x:x.update(workspace_contract_bytes_historically_identical=True),lambda x:x.update(source_level='INDEPENDENT_ISSUER'),lambda x:x['resources'].update(provider=1),lambda x:x.update(source={}),lambda x:x.update(tests_run=True),lambda x:x['manifest'][0].update(sha256='0'*64)]
        for change in changes:
            report=copy.deepcopy(n);change(report)
            with self.assertRaises((r.Invalid,self.p.Invalid)):self.p.validate_native(report,nr,self.source,work,journal)
        for key,value in [('pid',True),('exit',1),('timeout',True),('truncated',True),('drain_joined',False),('end_ns',1)]:
            with self.assertRaises(self.p.Invalid):self.p.validate_native(n,nr|{key:value},self.source,work,journal)
        for bad in [journal[:-1],b'\n'.join(journal.splitlines()[:-1])+b'\n',journal.replace(b'"PASS"',b'"SKIP"',1)]:
            with self.assertRaises(self.p.Invalid):self.p.read_journal(bad,self.source['harness_lf_sha256'],nr['pid'])
    def test_reader_escapes_reparse_and_oversize_rejected(self):
        reader=r.Reader();owner=self.root
        with self.assertRaises(r.Invalid):reader.read(r.ROOT/'.local/rpf-old/forbidden',owner,'old')
        target=owner/('target-'+uuid.uuid4().hex);target.mkdir();link=owner/('link-'+uuid.uuid4().hex)
        if os.name=='nt':
            import _winapi
            _winapi.CreateJunction(str(target),str(link))
        else:os.symlink(target,link,target_is_directory=True)
        with self.assertRaises(r.Invalid):reader.read(link/'file',owner,'reparse')
        p=owner/('large-'+uuid.uuid4().hex);raw_write(p,b'1234')
        with self.assertRaises(r.Invalid):reader.read(p,owner,'size',limit=3)
    def test_cli_synthetic_assess_enforce_and_overwrite(self):
        c,*_=self.fixture();args=['--run-id',c.run,'--attempt',c.attempt,'--commit',c.commit,'--synthetic','--fixture-root',str(c.root)]
        observed=[]
        for command in ('assess','enforce','assess'):
            p=subprocess.run([sys.executable,'-B',str(r.SELF),command,*args],capture_output=True,timeout=60);observed.append(p.returncode)
        self.assertEqual(observed,[0,1,2]);v=r.strict(c.output.read_bytes());self.assertEqual(v['unavailable_remaining'],516);self.assertEqual(v['evidence_kind'],'LOCAL_SYNTHETIC_CONTROL_ONLY')
        index=Path(os.environ['RPF89_CONTROL_RECEIPT_INDEX']) if os.environ.get('RPF89_CONTROL_RECEIPT_INDEX') else self.root/'cli-case-index.json'
        self.assertTrue(index.is_relative_to(self.owner));write(index,dict(case=c.root.relative_to(self.owner).as_posix(),source_sha256=r.sha(r.SELF.read_bytes()),test_source_sha256=r.sha(Path(__file__).read_bytes()),observed_exits=observed))
    def test_context_identity_and_old_path_rejected(self):
        for commit in ('bad','0'*40):
            with self.assertRaises(r.Invalid):r.Context('local','1',commit,True,self.root/'case')
        with hosted_environment(), self.assertRaises(r.Invalid):
            r.Context('1','1',self.commit,True,self.root/'case')
        with self.assertRaises(r.Invalid):r.Context('local','1',self.commit,True,r.ROOT/'.local/rpf-old/forbidden')
    def cloned_control(self,source,mutate):
        # Clone only this task's synthetic protocol fixture, never a real Run.
        c=self.context();files={}
        for folder,dirs,names in os.walk(source.root):
            for n in names:
                p=Path(folder)/n;files[p.relative_to(source.root).as_posix()]=p.read_bytes()
        objects={n:r.strict(b) for n,b in files.items() if n.endswith('.json')}
        objects['r88/native/child-result.json']['physical_owner']=(c.r88/'native/work').relative_to(r.ROOT).as_posix()
        mutate(objects,files)
        nr=objects['r88/native/launch-receipt.json'];n=objects['r88/native/child-result.json'];v=objects['r88/verify/verification.json'];vr=objects['r88/verify/launch-receipt.json'];result=objects['r88/result.json']
        nr['report_sha256']=r.sha(r.canonical(n)+b'\n');v['native_report_sha256']=nr['report_sha256'];vr['report_sha256']=r.sha(r.canonical(v)+b'\n')
        result.update(native_receipt=nr,verify_receipt=vr,native_report_sha256=nr['report_sha256'],verification_sha256=vr['report_sha256'])
        objects['r88/public-result.json'].update(native_report_sha256=nr['report_sha256'],verification_sha256=vr['report_sha256'])
        for name,obj in objects.items():files[name]=r.canonical(obj)+b'\n'
        for name,b in files.items():raw_write(c.root/name,b)
        (c.r88/'native/pycache').mkdir(parents=True,exist_ok=True)
        return self.context(c.root)
    def test_integrated_public_verifier_and_reanchored_listing_reject(self):
        original,*_=self.fixture()
        def badpublic(objects,files):objects['r88/public-result.json']['status']='FORGED_PASS'
        def badverify(objects,files):objects['r88/verify/verification.json']['original_tests_rerun']=True
        def badlisting(objects,files):
            name='r88/native/journal.jsonl';frames=[r.strict(x) for x in files[name].splitlines()];frames[1]['data']['phase']='METHODS';prev=None;raw=[]
            for f in frames:
                f['previous']=prev;b=r.canonical(f)+b'\n';prev=r.sha(b);raw.append(b)
            files[name]=b''.join(raw)
        for change in (badpublic,badverify,badlisting):
            c=self.cloned_control(original,change);v=r.assess_value(c);self.assertEqual(v['unavailable_remaining'],534);self.assertFalse(v['new_admitted']);self.assertTrue(v['not_admitted'])
    def test_physical_database_copy_and_corruption_reject(self):
        original,*_=self.fixture()
        def copydb(objects,files):
            n=objects['r88/native/child-result.json'];dbs=[x for x in n['manifest'] if x['path'].endswith('/orders.sqlite3')];first='r88/native/work/'+dbs[0]['path'];second='r88/native/work/'+dbs[1]['path'];files[second]=files[first];dbs[1]['sha256']=r.sha(files[second]);dbs[1]['bytes']=len(files[second])
            v=objects['r88/verify/verification.json'];v['manifest_sha256']=r.sha(r.canonical(n['manifest']));v['databases'][1]['sha256']=dbs[1]['sha256']
        def corruptdb(objects,files):
            name=next(n for n in files if n.endswith('orders.sqlite3'));files[name]=b'NOT_SQLITE'
        for change in (copydb,corruptdb):
            c=self.cloned_control(original,change);v=r.assess_value(c);self.assertEqual(v['unavailable_remaining'],534);self.assertFalse(v['new_admitted'])
    def test_missing_checkpoint_and_missing_native_reject(self):
        c=self.context();c.root.mkdir();write(c.r87,local_baseline(c));v=r.assess_value(c);self.assertFalse(v['new_admitted']);self.assertEqual(v['unavailable_remaining'],534)
        r.stamp(c,'success');write(c.r88/'public-result.json',{'status':'PASS'});v=r.assess_value(c);self.assertFalse(v['new_admitted']);self.assertEqual(v['unavailable_remaining'],534)
    def test_reanchored_unknown_wal_write_and_external_manifest_reject(self):
        c=self.context();root=c.root/'work';run='rpf72-'+'a'*16;p=root/'rpf72'/run/'wal.jsonl';events=[dict(kind='OWNER',context_sha256='a'*64),dict(kind='RESULT',ticket='sqlite_refund-1',status='UNKNOWN'),dict(kind='RESERVE',resource='sqlite_refund',ticket='sqlite_refund-2')];raw=[];prev=None
        for i,e in enumerate(events):
            f=dict(seq=i,previous=prev,event=e|dict(session_id=run,clock=100+i));f['sha256']=r.sha(r.canonical(f));prev=r.sha(r.canonical(f));raw.append(r.canonical(f)+b'\n')
        b=b''.join(raw);raw_write(p,b);row=dict(path=p.relative_to(root).as_posix(),bytes=len(b),sha256=r.sha(b))
        with self.assertRaises(r.Invalid):r.manifest_read(r.Reader(),root,[row],c.root)
        with self.assertRaises(r.Invalid):r.manifest_read(r.Reader(),root,[row|{'path':'../outside'}],c.root)
    def test_output_noncanonical_extra_fields_and_exclusive(self):
        c=self.context();c.root.mkdir();p=c.output;r.write_exclusive(p,{'a':1})
        with self.assertRaises(FileExistsError):r.write_exclusive(p,{'a':2})
        with self.assertRaises(r.Invalid):r.fields({'a':1,'extra':2},{'a'})
    def test_pinned_neighbor_strict_functions_without_runtime(self):
        for module in (r.load_pinned(r.R87),self.p):
            with self.assertRaises(ValueError):module.strict(b'{"a":1,"a":2}')
        self.assertNotIn('runtime.tests.test_effectwitness_pge_r72',sys.modules)
    def test_legacy_host_dispatch_checks_actual_exit_not_pass_text(self):
        c=self.context();c.root.mkdir();base=local_baseline(c);base['evidence_kind']='HOSTED_SAME_RUN_PROCESS_RECEIPTS';write(c.r87,base);c.synthetic=False
        calls=[]
        def main(args):
            calls.append(args);print('RELEASE_BLOCKED_BY_REQUIRED_COVERAGE; unavailable_required=534; admitted_dedicated=5; NO_RELEASE/NO_DEPLOY');return 1
        # Explicit dispatch model only: no hosted claim or fake actual run.
        fake=type('DispatchControl',(),{'Reader':type('UnusedReader',(),{}),'main':staticmethod(main)})
        with patch.object(r,'load_pinned',return_value=fake):
            got,receipt=r.legacy_revalidate(c,r.Reader());self.assertEqual(receipt['exit'],1);self.assertEqual(calls[0][0],'enforce');self.assertIn('--ledger',calls[0]);self.assertIn(str(c.r87),calls[0])
        for code in (0,2):
            fake.main=staticmethod(lambda args,k=code:k)
            with patch.object(r,'load_pinned',return_value=fake),self.assertRaises(r.Invalid):r.legacy_revalidate(c,r.Reader())
    def test_manifest_extra_file_and_journal_false_start_reanchored(self):
        c,n,nr,v,vr=self.fixture();work=c.r88/'native/work';raw_write(work/'unlisted-file',b'controlled-extra')
        with self.assertRaises(r.Invalid):r.manifest_read(r.Reader(),work,n['manifest'],c.r88)
        frames=[r.strict(line) for line in (c.r88/'native/journal.jsonl').read_bytes().splitlines()];frames[6]['data']['id']=self.p.IDS[1];previous=None;raw=[]
        for f in frames:
            f['previous']=previous;b=r.canonical(f)+b'\n';previous=r.sha(b);raw.append(b)
        with self.assertRaises(self.p.Invalid):self.p.read_journal(b''.join(raw),self.source['harness_lf_sha256'],nr['pid'])
    def test_readonly_sqlite_uri_admission_precedes_native_connect(self):
        allowed={self.root/'owned.sqlite3'};uri=next(iter(allowed)).as_uri()+'?mode=ro'
        bad=[(':memory:',{'uri':True}),('relative.sqlite3',{}),(uri.replace('mode=ro','mode=rw'),{'uri':True}),(uri+'&mode=ro',{'uri':True}),(uri,{'uri':False}),(uri,{'uri':1}),(uri,{'uri':True,'timeout':1}),((r.ROOT/'.local/rpf-old/forbidden.sqlite3').as_uri()+'?mode=ro',{'uri':True})]
        with patch.object(r.sqlite3,'connect',side_effect=AssertionError('NO_NATIVE_SQLITE')):
            for target,kw in bad:
                with self.assertRaises(r.Invalid):r.readonly_connect(allowed,target,**kw)
        marker=object()
        with patch.object(r.sqlite3,'connect',return_value=marker) as original:
            self.assertIs(r.readonly_connect(allowed,uri,uri=True),marker);original.assert_called_once_with(uri,uri=True)
    def test_actual_enforce_rejects_noncanonical_and_extra_derived_fields(self):
        original,*_=self.fixture()
        for bad in ('noncanonical','extra','false-count'):
            c=self.cloned_control(original,lambda objects,files:None);value=r.assess_value(c);self.assertEqual(value['unavailable_remaining'],516)
            if bad=='extra':value['extra']=True
            if bad=='false-count':value['unavailable_remaining']=0
            raw=(json.dumps(value,indent=2).encode()+b'\n') if bad=='noncanonical' else r.canonical(value)+b'\n';raw_write(c.output,raw)
            args=['enforce','--run-id',c.run,'--attempt',c.attempt,'--commit',c.commit,'--synthetic','--fixture-root',str(c.root)]
            p=subprocess.run([sys.executable,'-B',str(r.SELF),*args],capture_output=True,timeout=60);self.assertEqual(p.returncode,2)
    def test_hardlink_is_rejected_without_external_target_probe(self):
        folder=self.root/uuid.uuid4().hex;folder.mkdir();p=folder/'owned-file';raw_write(p,b'controlled');link=folder/'hardlink';os.link(p,link)
        with self.assertRaises(r.Invalid):r.Reader().read(link,folder,'link')
    def test_batch_source_equivalence_and_drift_no_cross_call_cache(self):
        pins={path:pin['blob'] for path,pin in self.p.PINS.items()}
        with patch.object(r,'git',wraps=r.git) as observed:
            r.pinned_many(pins)
            self.assertEqual(observed.call_count,1)
        # A previous success must never hide a later changed HEAD or file.
        with patch.object(r,'git',return_value=b'bad'),self.assertRaises(r.Invalid):r.pinned_many(pins)
        real=Path.read_bytes
        first=next(iter(pins))
        def changed(p):return b'changed source' if p==r.ROOT/first else real(p)
        with patch.object(Path,'read_bytes',changed),self.assertRaises(r.Invalid):r.pinned_many(pins)
        with self.assertRaises(r.Invalid):r.pinned_many({'../outside':'a'*40})
    def test_batch_protocol_rejects_truncated_and_extra_bytes(self):
        path=r.R88;pin=r.PINS[path]
        for raw in (b'',b'bad header\n',(pin+' blob 2\n').encode()+b'x',
                    (pin+' blob 0\n\nEXTRA').encode()):
            fake=type('Receipt',(),{'returncode':0,'stdout':raw})
            with patch.object(r,'git',return_value=(pin+'\n').encode()),patch.object(r.subprocess,'run',return_value=fake),self.assertRaises(r.Invalid):r.pinned_many({path:pin})
    def test_workflow_head_identity_never_bypassed_by_synthetic(self):
        real=r.git
        def changed(*args):
            return b'changed workflow' if args==('cat-file','blob','HEAD:.github/workflows/release-gate.yml') else real(*args)
        with patch.object(r,'git',side_effect=changed),self.assertRaises(r.Invalid):r.pinned('.github/workflows/release-gate.yml',r.PINS['.github/workflows/release-gate.yml'])

if __name__=='__main__':unittest.main(verbosity=2)
