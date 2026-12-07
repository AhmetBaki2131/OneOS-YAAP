/*
 * Offline replay of an audited class-level delta against exact published
 * OneOS overlays. Store all ZIP entries with fixed timestamps for reproducible
 * digests. No device access; no unsigned installation or guard bypass.
 */
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;
import com.android.tools.smali.dexlib2.immutable.*;
public final class ReplayOriginOsBridge {
 static final Opcodes OPS=Opcodes.forApi(35);
 static final long ZIP_EPOCH=1230768000000L;
 static void need(boolean ok,String msg){if(!ok)throw new IllegalStateException(msg);}
 static Set<String> lines(String path)throws Exception{
  var set=new TreeSet<String>();
  for(var n:Files.readAllLines(Path.of(path)))if(!n.isBlank())need(set.add(n),"duplicate descriptor "+n);
  return set;
 }
 static Map<String,ClassDef> dexClasses(File f)throws Exception{
  var m=new TreeMap<String,ClassDef>();
  for(var c:DexFileFactory.loadDexFile(f,OPS).getClasses())need(m.put(c.getType(),c)==null,"duplicate class");
  return m;
 }
 static byte[] dexBytes(Collection<? extends ClassDef> c,Opcodes ops)throws Exception{
  var p=Files.createTempFile("oneos-replay-",".dex");
  try{var sorted=new ArrayList<ClassDef>(c);sorted.sort(Comparator.comparing(ClassDef::getType));DexFileFactory.writeDexFile(p.toString(),new ImmutableDexFile(ops,sorted));return Files.readAllBytes(p);}
  finally{Files.delete(p);}
 }
 static void extract(File orig,Set<String> requested,File output)throws Exception{
  var m=OriginOsNetworkPolicyBridge.classes(orig);
  var list=new ArrayList<ClassDef>();
  for(var n:requested)if(m.containsKey(n))list.add(m.get(n));
  Files.write(output.toPath(),dexBytes(list,OPS),StandardOpenOption.CREATE_NEW);
 }
 static void replay(File original,File delta,File output,Set<String> wanted,Set<String> removed,String zipalign)throws Exception{
  need(!output.exists(),"output already exists");
  var changes=dexClasses(delta);
  need(changes.keySet().equals(wanted),"unexpected replacement classes");
  need(Collections.disjoint(wanted,removed),"conflicting class lists");
  var orig=OriginOsNetworkPolicyBridge.classes(original);
  need(orig.keySet().containsAll(removed),"removal absent");
  var c=DexFileFactory.loadDexContainer(original,OPS);
  var dexNames=c.getDexEntryNames();
  Map<String,byte[]> rebuilt=new HashMap<>();
  for(String e:dexNames){
   var d=c.getEntry(e).getDexFile();
   var keep=new ArrayList<ClassDef>();boolean changed=false;
   for(var cls:d.getClasses())if(changes.containsKey(cls.getType())||removed.contains(cls.getType()))changed=true;else keep.add(cls);
   if(changed)rebuilt.put(e,dexBytes(keep,d.getOpcodes()));
  }
  var raw=Path.of(output+".unaligned");
  try{
   try(var in=new ZipFile(original);var out=new ZipOutputStream(Files.newOutputStream(raw,StandardOpenOption.CREATE_NEW))){
    for(var e:Collections.list(in.entries())){
     String n=e.getName();
     need(!n.matches("META-INF/.*\\.(SF|RSA|DSA|EC)"),"signed input JAR unsupported");
     byte[] data=rebuilt.get(n);if(data==null)try(var stream=in.getInputStream(e)){data=stream.readAllBytes();}
     OriginOsNetworkPolicyBridge.putZip(out,n,ZIP_EPOCH,ZipEntry.STORED,data);
    }
    String last="classes"+(dexNames.size()+1)+".dex";
    need(in.getEntry(last)==null,"unexpected dex entry");
    OriginOsNetworkPolicyBridge.putZip(out,last,ZIP_EPOCH,ZipEntry.STORED,Files.readAllBytes(delta.toPath()));
   }
   need(new ProcessBuilder(zipalign,"-f","4",raw.toString(),output.toString()).inheritIO().start().waitFor()==0,"zipalign");
   need(new ProcessBuilder(zipalign,"-c","4",output.toString()).inheritIO().start().waitFor()==0,"zipalign check");
   var expected=new HashSet<>(orig.keySet());expected.removeAll(removed);expected.addAll(wanted);
   need(OriginOsNetworkPolicyBridge.classes(output).keySet().equals(expected),"unexpected class set");
   System.out.println(output+" SHA-256 "+OriginOsNetworkPolicyBridge.sha(output));
  }finally{Files.deleteIfExists(raw);}
 }
 // The network bridge was originally diffed against the stock guest framework.
 // That also reverted upstream Vivo compatibility code unrelated to AOSP
 // camera/IMS Binder ABI. Preserve these exact published guard classes.
 static final Set<String> VIVO_GUARDS=Set.of(
  "Landroid/util/VivoMwUtils;", "Landroid/util/FtFeature;",
  "Landroid/util/QoSFeature;", "Landroid/util/VivoConfigStoreHelper;",
  "Landroid/util/FtDeviceInfo;", "Landroid/hardware/camera2/vivo_ext/VivoJavaJsonOperate;");
 static final Set<String> VIVO_HELPERS=Set.of(
  "Loneos/vivo/OneOSVivoConfigStore;", "Loneos/vivo/OneOSVivoFeatures;");
 static boolean advancedMultiwindowEnabled(ClassDef c) {
  var clinit=OriginOsNetworkPolicyBridge.find(c,"<clinit>()V");
  Instruction prev=null;
  int hits=0;
  for(var ins:clinit.getImplementation().getInstructions()){
   if(ins.getOpcode()==Opcode.SPUT_BOOLEAN && ins instanceof ReferenceInstruction ri &&
      ri.getReference() instanceof FieldReference f &&
      f.getDefiningClass().equals(c.getType()) &&
      f.getName().equals("IS_SUPPORT_ADVANCED_MULTIWINDOW")){
    if(!(prev instanceof OneRegisterInstruction r && prev instanceof NarrowLiteralInstruction n &&
       prev.getOpcode()==Opcode.CONST_4 && n.getNarrowLiteral()==1 &&
       r.getRegisterA()==((OneRegisterInstruction)ins).getRegisterA()))return false;
    hits++;
   }
   prev=ins;
  }
  return hits==1;
 }
 static void replayVivoGuarded(File original,File delta,File output,Set<String> wanted,Set<String> removed,String zipalign)throws Exception{
  var changes=dexClasses(delta);
  need(changes.keySet().equals(wanted),"unexpected replacement classes");
  var orig=OriginOsNetworkPolicyBridge.classes(original);
  need(wanted.containsAll(VIVO_GUARDS),"expected old replay to contain all Vivo guard replacements");
  need(removed.equals(VIVO_HELPERS),"unexpected helper removal list");
  need(orig.keySet().containsAll(VIVO_GUARDS)&&orig.keySet().containsAll(VIVO_HELPERS),"published Vivo guards missing");
  String mw="Landroid/util/VivoMwUtils;";
  need(advancedMultiwindowEnabled(orig.get(mw)),"published multi-window guard missing");
  need(!advancedMultiwindowEnabled(changes.get(mw)),"old delta did not reproduce missing multi-window guard");
  var retainedChanges=new TreeSet<>(wanted);
  retainedChanges.removeAll(VIVO_GUARDS);
  for(var n:VIVO_GUARDS)changes.remove(n);
  Path filtered=Files.createTempFile("oneos-vivo-guarded-",".dex");
  try {
   Files.write(filtered,dexBytes(changes.values(),OPS));
   replay(original,filtered.toFile(),output,retainedChanges,Set.of(),zipalign);
   // Verify every unrelated class and ZIP resource against the published
   // guarded input, plus every replacement body against the audited old delta.
   OriginOsGuardAudit.verify(original,output,retainedChanges);
   var result=OriginOsNetworkPolicyBridge.classes(output);
   need(advancedMultiwindowEnabled(result.get(mw)),"multi-window guard not retained");
   var patched=new ArrayList<ClassDef>();
   for(var n:retainedChanges)patched.add(result.get(n));
   need(Arrays.equals(dexBytes(changes.values(),OPS),dexBytes(patched,OPS)),"replacement classes changed");
   System.out.println("PASS: 6 published Vivo guard classes and 2 helpers retained; all network and AOSP ABI replacements identical.");
  } finally { Files.deleteIfExists(filtered); }
 }
 public static void main(String[] a)throws Exception{
  if(a.length==3&&a[0].equals("list")){
   Files.write(Path.of(a[2]),dexClasses(new File(a[1])).keySet());return;
  }
  if(a.length==4&&a[0].equals("extract")){
   extract(new File(a[1]),lines(a[2]),new File(a[3]));return;
  }
  if(a.length==7&&a[0].equals("replay-vivo-guarded")){
   replayVivoGuarded(new File(a[1]),new File(a[2]),new File(a[3]),lines(a[4]),lines(a[5]),a[6]);return;
  }
  if(a.length==7&&a[0].equals("replay")){
   replay(new File(a[1]),new File(a[2]),new File(a[3]),lines(a[4]),lines(a[5]),a[6]);return;
  }
  throw new IllegalArgumentException("list <patch dex> <list>; extract <base jar> <class list> <base dex>; replay[-vivo-guarded] <base jar> <patch dex> <output jar> <class list> <remove list> <zipalign>");
 }
}
