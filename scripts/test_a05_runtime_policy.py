import importlib.util
from pathlib import Path
import subprocess
import shutil
import struct
import tempfile
import os
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("runtime", ROOT/"oneos_repo_patches"/"apply_a05_runtime_policy.py")
runtime=importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)

class RuntimePolicyTests(unittest.TestCase):
    def test_preflight_read_only(self):
        b=runtime.BLOCK
        for x in ["a05-f|a05-m","x9u-in-1105-sultra nothing-a pixelos","= 37",runtime.HOST_F,runtime.HOST_S,runtime.HOST_C,
                  'image-framework-only','"$stage/system.raw"','-Xmx512m','timeout -s TERM 180']:
            self.assertIn(x,b)
        for forbidden in ("losetup -r", "unshare -m", "mount -t", "setenforce", "mknod"):
            self.assertNotIn(forbidden,b)
        self.assertNotIn('imsservice.apk', b)
        self.assertNotIn('chcon', b)
        self.assertIn('ready/$set_id/services.jar', b)
        self.assertIn('sha256sum -c services.sha256', b)
        self.assertLess(b.index('chmod 444 "$work/runner.dex"'), b.index('CLASSPATH="$work/runner.dex"'))
        self.assertIn('framework-only', b)
        self.assertIn('app_process64', b)
        self.assertIn('"$a05_step" = complete', b)
        for step in ['extract','runtime-start','outputs','complete']:
            self.assertIn('checkpoint '+step, b)
        reader=(ROOT/"scripts"/"OneOSExt4Framework.java").read_text()
        replay=(ROOT/"scripts"/"OneOSA05PolicyReplay.java").read_text()
        self.assertIn('new RandomAccessFile(src,"r")',reader)
        self.assertIn('StandardOpenOption.CREATE_NEW',reader)
        self.assertIn('image.extract(stock)',replay)
        self.assertIn('image-read',replay)
        self.assertIn('stock.sha',replay)
        self.assertIn('Files.delete(stock)',replay)
        self.assertLess(b.index('a05_rc=$?'),b.index('A05_RUNTIME_POLICY_READY=1'))
        self.assertIn('host Android remains running',b)
        subprocess.run(["bash","-n"],input=b,text=True,check=True)
    def test_ci_expected_rejections_are_not_error_annotations(self):
        source=(ROOT/"scripts"/"build_a05_runtime_policy.sh").read_text()
        helper=source[source.index("expect_rejection() {"):source.index('mkdir "$WORK/rejected-services"')]
        reason="guarded service hash mismatch"
        expected='Exception in thread "main" java.lang.IllegalStateException: '+reason
        with tempfile.TemporaryDirectory() as d:
            log=str(Path(d)/"negative.log")
            for msg,code,ok in [(expected,1,True),(expected,0,False),(expected,137,False),
                                ("unexpected failure",1,False)]:
                with self.subTest(msg=msg,code=code):
                    command = r"""expect_rejection "$1" "$2" bash -c 'printf "%s\n" "$1" >&2; exit "$2"' mock "$3" "$4" """
                    result=subprocess.run(["bash","-c",helper+"\n"+command,
                                           "test",reason,log,msg,str(code)],capture_output=True,text=True)
                    self.assertEqual(result.returncode==0,ok,result.stdout+result.stderr)
                    if ok:
                        self.assertIn("PASS: expected rejection",result.stdout)
                        self.assertEqual(result.stderr,"")
                        self.assertNotIn("Exception in thread",result.stdout)
                    else:
                        self.assertIn("ERROR: negative test",result.stderr)

    def test_mount_requires_output_identity(self):
        for x in ["A05_RUNTIME_STOCK_SHA","A05_RUNTIME_FRAMEWORK_SHA","A05_RUNTIME_SERVICES_SHA","0:700","0:444"]:
            self.assertIn(x,runtime.SERVICE)
        self.assertLess(runtime.SERVICE.index("A05_RUNTIME_SERVICES_SHA"),runtime.SERVICE.index('guarded_services="$A05_RUNTIME_POLICY_DIR/services.jar"'))
        self.assertIn('stat -c %d:%i',runtime.FRAMEWORK)
        self.assertIn('APPLIED',runtime.FRAMEWORK)
        self.assertIn('chcon',runtime.SERVICE)
    def test_only_three_reviewed_sets(self):
        pins=ROOT/"scripts"/"a05-runtime-policy-delta"/"pins.txt"
        rows=[line.split() for line in pins.read_text().splitlines()]
        self.assertEqual({(r[0],r[1]) for r in rows},{(s,t) for s in ("x9u-in-1105-sultra","nothing-a","pixelos") for t in ("framework","services")})
        for r in rows:
            self.assertEqual(len(r),7)
            for h in r[2:6]: self.assertRegex(h,r"^[0-9a-f]{64}$")
            self.assertEqual(r[6],"sets-2" if r[0] in ("x9u-in-1105-sultra","pixelos") and r[1]=="services" else "sets-1")
class Ext4ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.java=shutil.which("java")
        cls.javac=shutil.which("javac")
        if not cls.java or not cls.javac:
            raise unittest.SkipTest("JDK missing")
        cls.tmp=tempfile.TemporaryDirectory()
        cls.classes=Path(cls.tmp.name)
        subprocess.run([cls.javac,"--release","11","-d",str(cls.classes),
                        str(ROOT/"scripts"/"OneOSExt4Framework.java")],check=True)
    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
    def fixture(self, block=4096, mode=0x81a4, sparse=False, bad_feature=False):
        img=bytearray(block*64)
        def put(off,fmt,*v):struct.pack_into("<"+fmt,img,off,*v)
        first=int(block==1024)
        s=1024
        put(s,"II",64,64)
        put(s+20,"II",first,block.bit_length()-11)
        put(s+32,"I",64)
        put(s+40,"I",64)
        put(s+56,"H",0xef53)
        put(s+88,"H",256)
        put(s+96,"I",0x2c2|(0x10 if bad_feature else 0))
        put(s+254,"H",64)
        put((first+1)*block+8,"I",4)
        # Inode table starts at block 4, all inodes fit within the image.
        def node(ino,typ,size,phys,depth=0):
            o=4*block+(ino-1)*256
            put(o,"H",typ);put(o+4,"I",size);put(o+26,"H",1)
            put(o+32,"I",0x80000)
            put(o+40,"HHHHI",0xf30a,1,4,depth,0)
            if depth:put(o+52,"IIHH",0,phys,0,0)
            else:put(o+52,"IHHI",0,1,0,phys)
        def directory(b,entries):
            p=b*block
            for idx,(ino,name) in enumerate(entries):
                name=name.encode()
                rec=block-(p-b*block) if idx==len(entries)-1 else ((8+len(name)+3)//4)*4
                put(p,"IHBB",ino,rec,len(name),2)
                img[p+8:p+8+len(name)]=name;p+=rec
        node(2,0x41ed,block,24);node(3,0x41ed,block,25);node(4,0x41ed,block,26)
        directory(24,[(2,"."),(2,".."),(3,"system")])
        directory(25,[(3,"."),(2,".."),(4,"framework")])
        directory(26,[(4,"."),(3,".."),(5,"framework.jar")])
        want=bytes((i%251 for i in range(block+123)))
        node(5,mode,len(want),27,1)
        put(27*block,"HHHHI",0xf30a,2,(block-12)//12,0,0)
        put(27*block+12,"IHHI",0,1,0,29)
        put(27*block+24,"IHHI",2 if sparse else 1,1,0,31)
        img[29*block:30*block]=want[:block]
        img[31*block:31*block+123]=want[block:]
        return bytes(img),want
    def run_reader(self,image,expected=None):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"system.raw";dst=Path(d)/"stock.jar"
            src.write_bytes(image)
            r=subprocess.run([self.java,"-cp",str(self.classes),"OneOSExt4Framework",str(src),str(dst)],
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            self.assertEqual(src.read_bytes(),image,"raw image changed")
            if expected is None:
                self.assertNotEqual(r.returncode,0,r.stderr)
                self.assertFalse(dst.exists(),"invalid image emitted output")
            else:
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertEqual(dst.read_bytes(),expected)
    def test_fragmented_extent_tree(self):
        for size in (1024,4096,16384):
            with self.subTest(block=size):
                self.run_reader(*self.fixture(block=size))
    def test_reject_invalid_image(self):
        self.run_reader(b"not ext4")
        for opts in ({"mode":0xa1ff},{"sparse":True},{"bad_feature":True}):
            self.run_reader(self.fixture(**opts)[0])
    def test_real_ext4(self):
        mk=shutil.which("mke2fs")
        if not mk:self.skipTest("mke2fs missing locally; CI exercises real ext4")
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);root=d/"root";fw=root/"system"/"framework"
            fw.mkdir(parents=True)
            want=os.urandom(150000);(fw/"framework.jar").write_bytes(want)
            for size in (1024,4096):
                src=d/"system.raw"
                with src.open("wb") as f:f.truncate(16*1024*1024)
                subprocess.run([mk,"-q","-F","-t","ext4","-b",str(size),"-d",str(root),str(src)],check=True)
                self.run_reader(src.read_bytes(),want)
if __name__=="__main__":unittest.main()

