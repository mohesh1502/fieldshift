from pathlib import Path
import json, os, subprocess, sys, tempfile, unittest
import fieldshift as f

ROOT=Path(__file__).resolve().parent
class Compare(unittest.TestCase):
    def test_sample(self):
        rows=f.compare(f.load(ROOT/'before.json'),f.load(ROOT/'after.json'))
        self.assertEqual(sorted(r['changes'][0] for r in rows),['absent','added','partial','types','types'])
    def test_bool_number(self):
        self.assertEqual(f.compare(True,1)[0]['changes'],['types'])
    def test_scalar(self):
        self.assertEqual(f.compare({'a':'old'},{'a':'new'}),[])
    def test_order(self):
        self.assertEqual(f.compare([1,{},False],[True,{},2]),[])
    def test_array_parent(self):
        row=f.compare([{'a':None}],[{'a':None},{}])[0]
        self.assertEqual(row['after'],dict(kinds=['null'],present=1,total=2))
    def test_missing_parent(self):
        self.assertEqual(len(f.compare([{'a':1},None],[{'a':1},None,None])),0)
    def test_optional(self):
        self.assertEqual(f.compare([{},dict(x=1)],[dict(x=2)])[0]['changes'],['consistent'])
    def test_joint_change(self):
        self.assertEqual(f.compare([dict(x=1)],[{},dict(x=None)])[0]['changes'],['types','partial'])
    def test_special(self):
        self.assertEqual(len(f.describe({'*':[],'[*]':0,'':1,'a["b"]':2,'a':{'b':1}})),7)
    def test_empty(self):
        self.assertEqual(f.compare([1],[])[0]['path'],'$[*]')
    def test_null(self):
        self.assertEqual(f.compare(None,None),[])
    def test_depth(self):
        x=None
        for _ in range(f.MAX_DEPTH+1):x=[x]
        self.assertRaises(ValueError,f.describe,x)
    def test_nodes(self):
        self.assertRaises(ValueError,f.describe,[1]*f.MAX_NODES)
    def test_paths(self):
        self.assertRaises(ValueError,f.describe,{str(i):0 for i in range(f.MAX_PATHS)})
    def test_length(self):
        self.assertRaises(ValueError,f.describe,{'a'*1100:0})
    def test_private(self):
        self.assertNotIn('hidden-example',f.render(f.compare({'a':'hidden-example'},{})))
    def test_csp(self):
        doc=f.render([])
        for tag in ['style','script']:
            self.assertIn('sha256-'+f.fingerprint(doc.split('<'+tag+'>')[1].split('</'+tag+'>')[0]),doc)
    def test_hostile(self):
        self.assertNotIn('</div><img>',f.render(f.compare({}, {'</div><img>':1})))

class IO(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name)/'input'
    def cli(self,*args):
        return subprocess.run([sys.executable,'-B',ROOT/'fieldshift.py',ROOT/'before.json',self.p,*args],capture_output=True,timeout=6)
    def test_budget(self):
        self.p.write_bytes((ROOT/'after.json').read_bytes())
        self.assertEqual(self.cli().returncode,1)
        self.assertEqual(self.cli('--fail-on','never').returncode,0)
    def test_added(self):
        obj=json.loads((ROOT/'before.json').read_bytes());obj['x']=True
        self.p.write_text(json.dumps(obj))
        self.assertEqual(self.cli().returncode,0)
        self.assertEqual(self.cli('--fail-on','change').returncode,1)
    def test_invalid(self):
        for x in [b'NaN',b'Infinity',b'{"x":1,"x":2}',b'not json',b'\xff',b'0'*2000001,b'"\\ud800"']:
            self.p.write_bytes(x);cp=self.cli()
            self.assertEqual(cp.returncode,2);self.assertNotIn(b'Traceback',cp.stderr)
    def test_numeric(self):
        self.p.write_bytes(b'[0.1,1e3,100]')
        self.assertEqual(f.describe(f.load(self.p))['$[*]']['kinds'],['number'])
    def test_fifo(self):
        os.mkfifo(self.p);self.assertEqual(self.cli().returncode,2)
    def test_link(self):
        self.p.symlink_to(ROOT/'after.json');self.assertEqual(self.cli().returncode,2)
    def test_size(self):
        self.p.write_bytes(b'0'+b' '*(f.MAX_BYTES-1));self.assertEqual(f.load(self.p),0)
    def test_dest(self):
        target=self.p.with_suffix('.HTML');f.write_report(target,[])
        self.assertEqual(target.stat().st_mode&0o777,0o600)
        self.assertRaises(FileExistsError,f.write_report,target,[])
        self.assertRaises(ValueError,f.write_report,self.p,[])
    def test_floats(self):
        self.assertEqual(f.compare({'price':1.5},{'price':2.0}),[])
        self.assertEqual(f.compare(1,1.0),[])
    def test_nonfinite(self):
        for x in [float('nan'),float('inf'),float('-inf'),f.Decimal('NaN'),f.Decimal('-Infinity')]:
            self.assertRaises(ValueError,f.describe,x)
    def test_unsupported(self):
        for x in [object(),(1,),{42:'value'}]:
            self.assertRaises(ValueError,f.describe,x)
    def test_string_dest(self):
        p=self.p.with_suffix('.html');f.write_report(str(p),[])
        self.assertTrue(p.is_file())
    def test_exit_report(self):
        self.p.write_bytes((ROOT/'after.json').read_bytes())
        dest=self.p.with_suffix('.html')
        args=['--html',dest,'--fail-on','review']
        result=self.cli(*args)
        self.assertEqual(result.returncode,1)
        self.assertEqual(json.loads(result.stdout),f.compare(f.load(ROOT/'before.json'),f.load(self.p)))
        self.assertEqual(dest.stat().st_mode&0o777,0o600)
        original=dest.read_bytes()
        self.assertEqual(self.cli(*args).returncode,2)
        self.assertEqual(dest.read_bytes(),original)
    def test_bad_suffix(self):
        self.p.write_text('null')
        dest=self.p.with_suffix('.csv')
        self.assertEqual(self.cli('--html',dest).returncode,2)
        self.assertFalse(dest.exists())
    def test_only_consistent(self):
        prev=ROOT/'after.json';obj=json.loads(prev.read_bytes())
        obj['orders'][1]['paid']=False;obj['orders'][1]['region']='US'
        self.p.write_text(json.dumps(obj))
        cp=subprocess.run([sys.executable,'-B',ROOT/'fieldshift.py',prev,self.p,'--fail-on','review'],capture_output=True)
        self.assertEqual(cp.returncode,0)
        self.assertEqual([r['changes'] for r in json.loads(cp.stdout)],[['consistent']])
