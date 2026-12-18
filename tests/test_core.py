import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
import zipfile
from datetime import datetime, timezone
from agkit import cli, context, install, models, runner, schedule, utilities
from agkit.core import Project, project_lock, redact, safe_path

class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.project = Project(self.root)
    def tearDown(self):
        self.tmp.cleanup()
    def workflow(self, code='print("ok")', **kwargs):
        return {'steps': [{'id': 'a', 'command': [sys.executable, '-c', code], **kwargs}]}
    def execute(self, spec, **kwargs):
        return runner.run(self.project, runner.submit(self.project, spec), apply=True, **kwargs)

class CoreTests(Workspace):
    def test_traversal(self):
        with self.assertRaises(ValueError): safe_path(self.root, '../escape')
    def test_absolute(self):
        with self.assertRaises(ValueError): safe_path(self.root, str(self.root/'a'))
    def test_symlink(self):
        try: (self.root/'link').symlink_to(self.root, target_is_directory=True)
        except OSError: self.skipTest('Symlinks unavailable')
        with self.assertRaises(ValueError): safe_path(self.root, 'link/a')
    def test_redaction(self):
        self.assertNotIn('superprivate', redact('token=superprivate'))
    def test_private_key(self):
        self.assertNotIn('abcdef', redact('-----BEGIN RSA PRIVATE KEY-----\nabcdef\n-----END RSA PRIVATE KEY-----'))
    def test_lock(self):
        with project_lock(self.project):
            with self.assertRaises(ValueError):
                with project_lock(self.project): pass
    def test_project_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            context.remember(self.project, 'unique architecture')
            self.assertEqual(context.recall(Project(d), 'unique'), [])
    def test_cli_json(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code=cli.main(['--project',str(self.root),'status'])
        self.assertEqual(code,0)
        self.assertIn('tasks',json.loads(output.getvalue()))
    def test_cli_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(['--project',str(self.root),'task','resume','missing']),2)

class RunnerTests(Workspace):
    def test_success(self): self.assertEqual(self.execute(self.workflow())['status'],'completed')
    def test_failure(self): self.assertEqual(self.execute(self.workflow('raise SystemExit(3)'))['status'],'failed')
    def test_timeout(self):
        r=self.execute(self.workflow('import time; time.sleep(5)',timeout=.1))
        self.assertIn('timeout',r['steps'][0]['evidence'])
    def test_missing_executable(self):
        self.assertEqual(self.execute({'steps':[{'id':'a','command':['agkit-nonexistent-9182']}]})['status'],'failed')
    def test_dag_order(self):
        spec={'steps':[{'id':'b','command':[sys.executable,'-c','from pathlib import Path; assert Path("a").exists()'],'depends_on':['a']},
                       {'id':'a','command':[sys.executable,'-c','from pathlib import Path; Path("a").touch()'],'outputs':['a']}]}
        self.assertEqual(self.execute(spec)['status'],'completed')
    def test_cycle(self):
        s=self.workflow(); s['steps'][0]['depends_on']=['a']
        with self.assertRaises(ValueError): runner.validate(s)
    def test_missing_dependency(self):
        s=self.workflow(); s['steps'][0]['depends_on']=['absent']
        with self.assertRaises(ValueError): runner.validate(s)
    def test_duplicate_step(self):
        s=self.workflow(); s['steps']*=2
        with self.assertRaises(ValueError): runner.validate(s)
    def test_shell_string_rejected(self):
        with self.assertRaises(ValueError): runner.validate({'steps':[{'id':'a','command':'echo hello'}]})
    def test_nonidempotent_retry_rejected(self):
        with self.assertRaises(ValueError): runner.validate(self.workflow(retries=1))
    def test_missing_output(self):
        self.assertIn('validation_failure',self.execute(self.workflow(outputs=['missing']))['steps'][0]['evidence'])
    def test_replay_dedup(self):
        spec=self.workflow('from pathlib import Path; p=Path("count"); p.write_text(p.read_text()+"x" if p.exists() else "x")',outputs=['count'])
        self.execute(spec); self.execute(spec)
        self.assertEqual((self.root/'count').read_text(),'x')
    def test_changed_output(self):
        spec=self.workflow('from pathlib import Path; Path("out").write_text("original")',outputs=['out'])
        self.execute(spec); (self.root/'out').write_text('edited')
        with self.assertRaises(ValueError): self.execute(spec)
    def test_preview(self):
        key=runner.submit(self.project,self.workflow('from pathlib import Path; Path("out").touch()'))
        runner.run(self.project,key)
        self.assertFalse((self.root/'out').exists())
    def test_key_conflict(self):
        runner.submit(self.project,self.workflow(),key='same')
        with self.assertRaises(ValueError): runner.submit(self.project,self.workflow('print(2)'),key='same')
    def test_interrupted_nonidempotent(self):
        key=runner.submit(self.project,self.workflow())
        with self.project.db() as db: db.execute("UPDATE steps SET status='running'")
        self.assertEqual(runner.run(self.project,key,True,True)['status'],'blocked')
    def test_interrupted_idempotent(self):
        key=runner.submit(self.project,self.workflow(idempotent=True))
        with self.project.db() as db: db.execute("UPDATE steps SET status='running'")
        self.assertEqual(runner.run(self.project,key,True,True)['status'],'completed')
    def test_pause(self):
        key=runner.submit(self.project,self.workflow()); runner.pause(self.project,key)
        self.assertEqual(runner.run(self.project,key,True)['status'],'paused')
        runner.pause(self.project,key,False)
        self.assertEqual(runner.run(self.project,key,True)['status'],'completed')
    def test_partial(self):
        s=self.workflow(); s['steps'].append({'id':'b','command':[sys.executable,'-c','raise SystemExit(1)'],'depends_on':['a']})
        self.assertEqual(self.execute(s)['status'],'partial')
    def test_secret_environment_not_inherited(self):
        os.environ['AGKIT_TEST_SECRET']='hidden'
        try: self.assertEqual(self.execute(self.workflow('import os; assert "AGKIT_TEST_SECRET" not in os.environ'))['status'],'completed')
        finally: del os.environ['AGKIT_TEST_SECRET']
    def test_env_allow(self):
        os.environ['AGKIT_TEST_VALUE']='yes'
        try: self.assertEqual(self.execute(self.workflow('import os; assert os.environ["AGKIT_TEST_VALUE"]=="yes"',env_allow=['AGKIT_TEST_VALUE']))['status'],'completed')
        finally: del os.environ['AGKIT_TEST_VALUE']
    def test_argv_not_shell(self):
        self.assertEqual(self.execute({'steps':[{'id':'a','command':[sys.executable,'-c','import sys; assert sys.argv[1]=="$(touch BAD)"','$(touch BAD)']}]})['status'],'completed')
        self.assertFalse((self.root/'BAD').exists())
    def test_retry(self):
        code='from pathlib import Path; p=Path("retry"); old=p.exists(); p.touch(); raise SystemExit(0 if old else 1)'
        r=self.execute(self.workflow(code,idempotent=True,retries=1))
        self.assertEqual(r['status'],'completed'); self.assertEqual(r['steps'][0]['attempts'],2)

class ContextTests(Workspace):
    def test_budget(self):
        (self.root/'app.py').write_text('authentication '*1000)
        self.assertLessEqual(context.select(self.project,'authentication',128)['characters'],128)
    def test_cache(self):
        (self.root/'x.py').write_text('login')
        context.select(self.project,'login')
        self.assertEqual(context.select(self.project,'login')['cache_hits'],1)
    def test_cache_invalidation(self):
        p=self.root/'x.py'; p.write_text('login'); context.select(self.project,'login'); p.write_text('logout')
        r=context.select(self.project,'logout'); self.assertEqual(r['cache_hits'],0); self.assertIn('logout',r['context'])
    def test_cache_deleted(self):
        p=self.root/'x'; p.write_text('login'); context.select(self.project,'login'); p.unlink(); context.select(self.project,'login')
        with self.project.db() as db: self.assertEqual(db.execute('SELECT count(*) FROM cache').fetchone()[0],0)
    def test_secret_exclusion(self):
        (self.root/'.env').write_text('password=xyz'); (self.root/'normal.py').write_text('password=xyz')
        self.assertNotIn('xyz',context.select(self.project,'password')['context'])
    def test_dedup(self):
        for x in ['a','b']: (self.root/x).write_text('unique content')
        self.assertEqual(context.select(self.project,'unique')['context'].count('unique content'),1)
    def test_memory_stale(self):
        context.remember(self.project,'architecture')
        self.assertFalse(context.recall(self.project,'architecture')[0]['stale'])
        (self.root/'x').write_text('new'); self.assertTrue(context.recall(self.project,'architecture')[0]['stale'])
    def test_memory_expiry(self):
        context.remember(self.project,'architecture')
        with self.project.db() as db: db.execute('UPDATE notes SET expires=0')
        self.assertEqual(context.recall(self.project,'architecture'),[])
    def test_memory_dedup(self):
        context.remember(self.project,'same'); context.remember(self.project,'same')
        self.assertEqual(len(context.recall(self.project,'same')),1)
    def test_benchmark_no_tokens(self): self.assertIsNone(context.benchmark(self.project,'x')['measured_token_savings'])

class InstallTests(Workspace):
    def test_metadata(self): self.assertTrue(install.validate_assets()['ok'])
    def test_preview(self):
        install.install(self.project); self.assertFalse((self.root/'.agents').exists())
    def test_idempotence(self):
        install.install(self.project,apply=True)
        self.assertEqual(install.install(self.project,apply=True)['changed'],[])
    def test_unmanaged_collision(self):
        p=self.root/'.agents/skills/repo-audit/SKILL.md'; p.parent.mkdir(parents=True); p.write_text('user content')
        with self.assertRaises(ValueError): install.install(self.project,apply=True)
        self.assertEqual(p.read_text(),'user content')
    def test_uninstall_preserves_edits(self):
        install.install(self.project,apply=True)
        p=self.root/'.agents/skills/repo-audit/SKILL.md'; p.write_text('edit')
        r=install.uninstall(self.project,True)
        self.assertTrue(r['preserved_user_edits']); self.assertEqual(p.read_text(),'edit')
    def test_uninstall_owned(self):
        install.install(self.project,apply=True); install.uninstall(self.project,True)
        self.assertFalse((self.root/'.agents/skills/repo-audit/SKILL.md').exists())
    def test_bad_custom_skill(self):
        with self.assertRaises(ValueError): install.install(self.project,'custom',['../bad'])

class ScheduleTests(Workspace):
    def spec(self,**kwargs):
        return {'id':'daily','timezone':'Asia/Kolkata','kind':'daily','times':['02:00'],'workflow':self.workflow(),**kwargs}
    def test_india(self):
        self.assertEqual(schedule.due_slots(self.spec(),datetime.fromisoformat('2026-12-17T20:35:00+00:00')),['2026-12-17T20:30:00+00:00'])
    def test_missed(self):
        self.assertEqual(schedule.due_slots(self.spec(),datetime.fromisoformat('2026-12-18T04:01:00+05:30')),[])
    def test_weekly(self):
        s=self.spec(kind='weekly',weekdays=[4]); schedule.validate_schedule(s)
        self.assertTrue(schedule.due_slots(s,datetime.fromisoformat('2026-12-18T02:01:00+05:30')))
    def test_monthly(self):
        s=self.spec(kind='monthly',days=[18]); schedule.validate_schedule(s)
        self.assertTrue(schedule.due_slots(s,datetime.fromisoformat('2026-12-18T02:01:00+05:30')))
    def test_once(self):
        s=self.spec(kind='once',at='2026-12-18T02:00:00+05:30'); schedule.validate_schedule(s)
        self.assertEqual(len(schedule.due_slots(s,datetime.fromisoformat('2026-12-18T02:01:00+05:30'))),1)
    def test_invalid_zone(self):
        with self.assertRaises(ValueError): schedule.validate_schedule(self.spec(timezone='wrong/zone'))
    def test_invalid_time(self):
        with self.assertRaises(ValueError): schedule.validate_schedule(self.spec(times=['25:00']))
    def test_dst_gap(self):
        s=self.spec(timezone='America/New_York',times=['02:30'],grace_minutes=60)
        self.assertEqual(schedule.due_slots(s,datetime.fromisoformat('2026-03-08T07:45:00+00:00')),[])
    def test_dst_fold(self):
        s=self.spec(timezone='America/New_York',times=['01:30'],grace_minutes=120)
        self.assertEqual(schedule.due_slots(s,datetime.fromisoformat('2026-11-01T06:45:00+00:00')),['2026-11-01T05:30:00+00:00'])
    def test_tick_dedup(self):
        s=self.spec(); schedule.create(self.project,s,True)
        with self.project.db() as db: db.execute('UPDATE schedules SET created=0')
        now=datetime.fromisoformat('2026-12-18T02:01:00+05:30')
        schedule.tick(self.project,True,now); schedule.tick(self.project,True,now)
        with self.project.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM slots').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT attempts FROM steps').fetchone()[0],1)

class UtilityTests(Workspace):
    def test_backup_restore(self):
        p=self.root/'file'; p.write_text('data'); r=utilities.backup(self.project,apply=True); p.unlink()
        utilities.restore(self.project,r['archive'],True); self.assertEqual(p.read_text(),'data')
    def test_restore_conflict(self):
        p=self.root/'file'; p.write_text('data'); r=utilities.backup(self.project,apply=True); p.write_text('edit')
        with self.assertRaises(ValueError): utilities.restore(self.project,r['archive'],True)
    def test_zip_traversal(self):
        z=self.root/'bad.zip'
        with zipfile.ZipFile(z,'w') as out: out.writestr('../escape','bad')
        with self.assertRaises(ValueError): utilities.restore(self.project,z,True)
    def test_state_injection(self):
        z=self.root/'bad.zip'
        with zipfile.ZipFile(z,'w') as out: out.writestr('.agkit/state.sqlite3','bad')
        with self.assertRaises(ValueError): utilities.restore(self.project,z,True)
    def test_dashboard_escapes(self):
        self.project.event('test','<script>evil()</script>'); r=utilities.dashboard(self.project)
        self.assertNotIn('<script>',Path(r['path']).read_text())
    def test_disabled_models(self): self.assertEqual(models.route({'models':[]})['status'],'blocked')
    def test_model_routing(self):
        m={'name':'local','enabled':True,'max_context_chars':100,'tasks':['simple']}
        self.assertEqual(models.route({'models':[m]},context_chars=10)['model']['name'],'local')
    def test_model_preview(self):
        self.assertFalse(models.generate({'provider':'ollama','name':'test','max_context_chars':10},'hi')['executed'])
    def test_model_size(self):
        with self.assertRaises(ValueError): models.generate({'provider':'ollama','name':'test','max_context_chars':1},'hi')


class AdditionalSafetyTests(Workspace):
    def test_windows_path_rejected(self):
        with self.assertRaises(ValueError): safe_path(self.root, 'C:\\escape')
    def test_backslash_traversal(self):
        with self.assertRaises(ValueError): safe_path(self.root, '..\\escape')
    def test_git_restore_rejected(self):
        z=self.root/'bad.zip'
        with zipfile.ZipFile(z,'w') as out: out.writestr('.git/config','bad')
        with self.assertRaises(ValueError): utilities.restore(self.project,z,True)
    def test_rollback_install(self):
        install.install(self.project,apply=True); install.rollback(self.project,True)
        self.assertFalse((self.root/'.agents/skills/repo-audit/SKILL.md').exists())
    def test_rollback_preserves_edits(self):
        install.install(self.project,apply=True)
        p=self.root/'.agents/skills/repo-audit/SKILL.md'; p.write_text('edited')
        with self.assertRaises(ValueError): install.rollback(self.project,True)
        self.assertEqual(p.read_text(),'edited')
    def test_mcp_transport_conflict(self):
        from agkit.integrations import validate
        with self.assertRaises(ValueError): validate({'mcpServers':{'x':{'command':'x','url':'https://example.com'}}})
    def test_mcp_local(self):
        from agkit.integrations import validate
        r=validate({'mcpServers':{'x':{'command':sys.executable,'disabled':True}}})
        self.assertTrue(r['profiles'][0]['executable_found'])
    def test_mcp_http_rejected(self):
        from agkit.integrations import validate
        with self.assertRaises(ValueError): validate({'mcpServers':{'x':{'url':'http://example.com'}}})

if __name__ == '__main__': unittest.main()
