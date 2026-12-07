/*
 * Offline experimental API backport for the exact A05 Project Infinity-X 4.2
 * and OriginOS 7 binaries. No kernel/BPF changes, no in-place modification.
 * Input jars are supplied by their owner; no framework bytes in this source.
 * Build with Google's smali-dexlib2 3.0.3, Guava, and Java 17.
 */
import java.io.*;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import java.util.zip.*;
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;
import com.android.tools.smali.dexlib2.builder.*;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.reference.*;
import com.android.tools.smali.dexlib2.immutable.value.*;

public class OriginOsNetworkPolicyBridge {
 static final String N="Landroid/net/NetworkPolicyManager", L="Landroid/net/INetworkPolicyListener", I="Landroid/net/INetworkPolicyManager", S="Lcom/android/server/net/NetworkPolicyManagerService;";
 static final String A=N+";";
 static final String Q=I+"$Stub;";
 static final String POLICY="notifyDenylistChanged([I[I)V";
 static final String OLD_TRANS="onTransact(ILandroid/os/Parcel;Landroid/os/Parcel;I)Z";
 static final Opcodes OPS=Opcodes.forApi(35);
 static void need(boolean v,String s){if(!v)throw new IllegalStateException(s);}
 static <T> List<T> list(Iterable<? extends T> xs){var r=new ArrayList<T>();xs.forEach(r::add);return r;}
 static String key(MethodReference x){return x.getName()+"("+String.join("",x.getParameterTypes())+")"+x.getReturnType();}
 static Map<String,Method> methods(ClassDef x){var out=new LinkedHashMap<String,Method>();for(var m:x.getMethods())out.put(key(m),m);return out;}
 static Map<String,Field> fields(ClassDef x){var out=new LinkedHashMap<String,Field>();for(var f:x.getFields())out.put(f.getName(),f);return out;}
 static ClassDef require(Map<String,ClassDef> x,String t){var c=x.get(t);need(c!=null,"Missing class "+t);return c;}
 static Method find(ClassDef c,String k){var m=methods(c).get(k);need(m!=null,"Missing method "+c.getType()+" "+k);return m;}
 static void addMethod(Map<String,Method> m,Method x){need(m.putIfAbsent(key(x),x)==null,"Method already exists: "+x);}
 static void addField(Map<String,Field> f,Field x){need(x!=null&&f.putIfAbsent(x.getName(),x)==null,"Field absent in donor or already exists");}
 static ImmutableClassDef merge(ClassDef c,Map<String,Field> f,Map<String,Method> m){
  return new ImmutableClassDef(c.getType(),c.getAccessFlags(),c.getSuperclass(),c.getInterfaces(),c.getSourceFile(),c.getAnnotations(),f.values(),m.values());
 }
 static Method rebuild(Method m,MethodImplementation impl){return new ImmutableMethod(m.getDefiningClass(),m.getName(),m.getParameters(),m.getReturnType(),m.getAccessFlags(),m.getAnnotations(),m.getHiddenApiRestrictions(),impl);}
 static Method rename(Method m,String n){return new ImmutableMethod(m.getDefiningClass(),n,m.getParameters(),m.getReturnType(),m.getAccessFlags(),m.getAnnotations(),m.getHiddenApiRestrictions(),m.getImplementation());}
 static ImmutableMethodReference ref(String c,String m,String r,String...params){return new ImmutableMethodReference(c,m,List.of(params),r);}
 static ImmutableFieldReference field(String c,String n,String t){return new ImmutableFieldReference(c,n,t);}
 static BuilderInstruction35c call(Opcode o,MethodReference r,int...v){need(v.length<=5,"register count");int[] a=Arrays.copyOf(v,5);return new BuilderInstruction35c(o,v.length,a[0],a[1],a[2],a[3],a[4],r);}
 static void append(MethodImplementationBuilder b,BuilderInstruction...ins){for(var i:ins)b.addInstruction(i);}
 static BuilderInstruction21c type(Opcode op,int r,String t){return new BuilderInstruction21c(op,r,new ImmutableTypeReference(t));}
 static BuilderInstruction21c str(int r,String t){return new BuilderInstruction21c(Opcode.CONST_STRING,r,new ImmutableStringReference(t));}
 static BuilderInstruction11x reg(Opcode op,int r){return new BuilderInstruction11x(op,r);}
 static BuilderInstruction11n small(int r,int v){return new BuilderInstruction11n(Opcode.CONST_4,r,v);}
 static BuilderInstruction22c fld(Opcode op,int a,int b,String c,String n,String t){return new BuilderInstruction22c(op,a,b,field(c,n,t));}
 static Map<String,ClassDef> classes(File jar)throws Exception{var map=new HashMap<String,ClassDef>();var z=DexFileFactory.loadDexContainer(jar,OPS);for(var en:z.getDexEntryNames())for(var c:z.getEntry(en).getDexFile().getClasses())need(map.put(c.getType(),c)==null,"Duplicate class in "+jar);return map;}
 static Map<String,ClassDef> framework(Map<String,ClassDef> g,Map<String,ClassDef> h){
  var out=new LinkedHashMap<String,ClassDef>();
  // Host class adds real callback registration. Preserve every guest method
  // except the constructor and the synthetic lambda dispatch (same behavior).
  var base=require(g,A);var donor=require(h,A);var f=fields(base);var m=methods(base);
  addField(f,fields(donor).get("mAllowedTransportsCallbackMap"));
  for(var e:methods(donor).entrySet())
   if(e.getKey().contains("AllowedTransports")||e.getKey().equals(POLICY))addMethod(m,e.getValue());
  for(String k:List.of("<init>(Landroid/content/Context;Landroid/net/INetworkPolicyManager;)V",
       "dispatchOnUidBlockedReasonChanged(Ljava/util/concurrent/Executor;Landroid/net/NetworkPolicyManager$NetworkPolicyCallback;II)V"))
   m.put(k,find(donor,k));
  out.put(A,merge(base,f,m));
  // Numbered lambda names differ; update the dispatcher and both lambdas together.
  for(String suffix:List.of("$AllowedTransportsCallback;","$AllowedTransportsCallbackProxy;","$$ExternalSyntheticLambda0;","$$ExternalSyntheticLambda1;"))
   out.put(N+suffix,require(h,N+suffix));
  // Callback transaction 8 is appended to the seven unchanged OriginOS transactions.
  for(String suffix:List.of(";","$Default;","$Stub;","$Stub$Proxy;")){
   var t=L+suffix;out.put(t,require(h,t));
  }
  var legacy=N+"$Listener;";out.put(legacy,require(h,legacy));
  // Add default callback on Stub for legacy Vivo listeners that extend it directly.
  // The real host callback proxy overrides it and receives actual service events.
  var listenerStub=out.get(L+"$Stub;");var lm=methods(listenerStub);
  var noOp=new MethodImplementationBuilder(3);append(noOp,new BuilderInstruction10x(Opcode.RETURN_VOID));
  var callback=find(require(h,L+"$Default;"),"onAllowedTransportsChanged([I[J)V");
  addMethod(lm,new ImmutableMethod(listenerStub.getType(),callback.getName(),callback.getParameters(),"V",AccessFlags.PUBLIC.getValue(),callback.getAnnotations(),Set.of(),noOp.getMethodImplementation()));
  out.put(listenerStub.getType(),merge(listenerStub,fields(listenerStub),lm));
  // Do NOT replace the manager Binder family wholesale: Vivo has its own
  // transaction 27 and 28. Add only the free host transaction 29.
  for(String suffix:List.of(";","$Default;","$Stub$Proxy;")){
   String t=I+suffix;var c=require(g,t);var mm=methods(c);addMethod(mm,find(require(h,t),POLICY));out.put(t,merge(c,fields(c),mm));
  }
  var stub=require(g,Q);var sf=fields(stub);var sm=methods(stub);
  addField(sf,fields(require(h,Q)).get("TRANSACTION_notifyDenylistChanged"));
  var old=find(stub,OLD_TRANS);sm.put("oneosLegacyOnTransact(ILandroid/os/Parcel;Landroid/os/Parcel;I)Z",rename(old,"oneosLegacyOnTransact"));
  var b=new MethodImplementationBuilder(9); // v4..v8 = this, code, data, reply, flags
  append(b,new BuilderInstruction21s(Opcode.CONST_16,0,29),
     new BuilderInstruction22t(Opcode.IF_NE,5,0,b.getLabel("legacy")),
     str(0,"android.net.INetworkPolicyManager"),
     call(Opcode.INVOKE_VIRTUAL,ref("Landroid/os/Parcel;","enforceInterface","V","Ljava/lang/String;"),6,0),
     call(Opcode.INVOKE_VIRTUAL,ref("Landroid/os/Parcel;","createIntArray","[I"),6),reg(Opcode.MOVE_RESULT_OBJECT,0),
     call(Opcode.INVOKE_VIRTUAL,ref("Landroid/os/Parcel;","createIntArray","[I"),6),reg(Opcode.MOVE_RESULT_OBJECT,1),
     call(Opcode.INVOKE_VIRTUAL,ref("Landroid/os/Parcel;","enforceNoDataAvail","V"),6),
     call(Opcode.INVOKE_VIRTUAL,ref(Q,"notifyDenylistChanged","V","[I","[I"),4,0,1),
     call(Opcode.INVOKE_VIRTUAL,ref("Landroid/os/Parcel;","writeNoException","V"),7),
     small(0,1),reg(Opcode.RETURN,0));
  b.addLabel("legacy");
  append(b,call(Opcode.INVOKE_VIRTUAL,ref(Q,"oneosLegacyOnTransact","Z","I","Landroid/os/Parcel;","Landroid/os/Parcel;","I"),4,5,6,7,8),reg(Opcode.MOVE_RESULT,0),reg(Opcode.RETURN,0));
  sm.put(OLD_TRANS,rebuild(old,b.getMethodImplementation()));out.put(Q,merge(stub,sf,sm));
  return out;
 }
 static Method adaptPrivateInvokes(Method donor,Map<String,Method> guest,Method shape){
  var b=new MutableMethodImplementation(donor.getImplementation());var ins=b.getInstructions();
  for(int i=0;i<ins.size();i++){
   var x=ins.get(i);if(!(x instanceof ReferenceInstruction)||!( ((ReferenceInstruction)x).getReference() instanceof MethodReference))continue;
   var r=(MethodReference)((ReferenceInstruction)x).getReference();if(!r.getDefiningClass().equals(S))continue;
   var target=guest.get(key(r));if(target==null||(target.getAccessFlags()&AccessFlags.PRIVATE.getValue())==0)continue;
   if(x.getOpcode()==Opcode.INVOKE_VIRTUAL&&x instanceof FiveRegisterInstruction){
     var y=(FiveRegisterInstruction)x;b.replaceInstruction(i,new BuilderInstruction35c(Opcode.INVOKE_DIRECT,y.getRegisterCount(),y.getRegisterC(),y.getRegisterD(),y.getRegisterE(),y.getRegisterF(),y.getRegisterG(),r));
   }else if(x.getOpcode()==Opcode.INVOKE_VIRTUAL_RANGE&&x instanceof RegisterRangeInstruction){
     var y=(RegisterRangeInstruction)x;b.replaceInstruction(i,new BuilderInstruction3rc(Opcode.INVOKE_DIRECT_RANGE,y.getStartRegister(),y.getRegisterCount(),r));
   }
  }
  return rebuild(shape==null?donor:shape,b);
 }
 static Method insertAfter(Method method,String target,java.util.function.IntFunction<List<BuilderInstruction>> code){
  var impl=new MutableMethodImplementation(method.getImplementation());int pos=-1,reg=-1;
  for(int i=0;i<impl.getInstructions().size();i++){
   var x=impl.getInstructions().get(i);if(x instanceof ReferenceInstruction&&((ReferenceInstruction)x).getReference().toString().equals(target)){
    need(pos<0,"Nonunique instruction "+target);pos=i;
    need(x instanceof FiveRegisterInstruction,"Unexpected invoke form");reg=((FiveRegisterInstruction)x).getRegisterC();
   }
  }
  need(pos>=0,"Anchor not found "+target);for(var x:code.apply(reg))impl.addInstruction(++pos,x);return rebuild(method,impl);
 }
 static Method guardRejectAll(Method method){
  // This guest has no Lineage REJECT_ALL policy implementation. Reject it
  // explicitly BEFORE mutating state, not by silently treating it as allowed.
  // Per-transport and VPN-lockdown policies use the authentic host routines.
  var impl=new MutableMethodImplementation(method.getImplementation());
  int count=impl.getRegisterCount();int params=method.getParameterTypes().size()+1;
  int policy=(count-params)+2;need(count-params>=1&&policy<16,"Unexpected setter registers");
  // A compact guest can have one local. The policy parameter is safe to
  // reuse only on the unconditional throw branch; the original path never
  // sees a modified argument. Existing two-local candidates are unchanged.
  int message=count-params>=2?1:policy;
  var go=impl.newLabelForIndex(0);
  var seq=List.<BuilderInstruction>of(new BuilderInstruction31i(Opcode.CONST,0,0x40000),
      new BuilderInstruction23x(Opcode.AND_INT,0,policy,0),new BuilderInstruction21t(Opcode.IF_EQZ,0,go),
      type(Opcode.NEW_INSTANCE,0,"Ljava/lang/UnsupportedOperationException;"),str(message,"OriginOS: POLICY_REJECT_ALL is not implemented by the guest"),
      call(Opcode.INVOKE_DIRECT,ref("Ljava/lang/UnsupportedOperationException;","<init>","V","Ljava/lang/String;"),0,message),reg(Opcode.THROW,0));
  for(int i=0;i<seq.size();i++)impl.addInstruction(i,seq.get(i));
  return rebuild(method,impl);
 }
 static Map<String,ClassDef> services(Map<String,ClassDef> g,Map<String,ClassDef> h){
  return services(g,h,1);
 }
 // Only exact audited callers may provide a different saved this register.
 static Map<String,ClassDef> services(Map<String,ClassDef> g,Map<String,ClassDef> h,int vpnSelf){
  var c=require(g,S);var d=require(h,S);var f=fields(c);var m=methods(c);
  var all=fields(d).get("ALL_VALID_TRANSPORTS");
  addField(f,new ImmutableField(S,all.getName(),all.getType(),all.getAccessFlags(),new ImmutableIntEncodedValue(0x1ff),all.getAnnotations(),all.getHiddenApiRestrictions()));
  addField(f,fields(d).get("mDisallowedUidsDenylist"));
  for(String k:List.of("getAllowedTransportsPackedForUidPolicy(I)I","isLockdownPolicy(I)Z","getUidsWithLockdownPolicy()Ljava/util/List;",
   "dispatchUidsAllowedTransportsChanged(Landroid/net/INetworkPolicyListener;[I[J)V","dispatchUidsAllowedTransportsUL([I[J)V","sendUidsAllowedTransportsUL()V"))
    addMethod(m,find(d,k));
  var ctor=m.values().stream().filter(x->x.getName().equals("<init>")&&x.getParameterTypes().size()==8).findFirst().orElseThrow();
  m.put(key(ctor),insertAfter(ctor,Q+"-><init>()V",self->List.of(type(Opcode.NEW_INSTANCE,0,"Landroid/util/ArraySet;"),
    call(Opcode.INVOKE_DIRECT,ref("Landroid/util/ArraySet;","<init>","V"),0),fld(Opcode.IPUT_OBJECT,0,self,S,"mDisallowedUidsDenylist","Ljava/util/Set;"))));
  // Real denylist tracking. Require system UID to prevent third-party callers
  // manipulating the reported denied UID set; connectivity runs in system_server.
  var notify=find(d,POLICY);var nb=new MutableMethodImplementation(notify.getImplementation());
  var go=nb.newLabelForIndex(0);
  var pre=List.<BuilderInstruction>of(call(Opcode.INVOKE_STATIC,ref("Landroid/os/Binder;","getCallingUid","I")),reg(Opcode.MOVE_RESULT,0),
    new BuilderInstruction21s(Opcode.CONST_16,1,1000),new BuilderInstruction22t(Opcode.IF_EQ,0,1,go),
    type(Opcode.NEW_INSTANCE,0,"Ljava/lang/SecurityException;"),str(1,"System UID required for denylist reporting"),
    call(Opcode.INVOKE_DIRECT,ref("Ljava/lang/SecurityException;","<init>","V","Ljava/lang/String;"),0,1),reg(Opcode.THROW,0));
  for(int j=0;j<pre.size();j++)nb.addInstruction(j,pre.get(j));
  addMethod(m,rebuild(notify,nb));
  // Same guest blocked-reason checks plus the actual host denial reporting.
  String blocked="isUidNetworkingBlocked(IZ)Z";m.put(blocked,adaptPrivateInvokes(find(d,blocked),m,find(c,blocked)));
  String setter="setUidPolicyUncheckedUL(IIIZ)V";
  m.put(setter,adaptPrivateInvokes(find(d,setter),m,find(c,setter)));
  // The original guest low-level setter is retained (including OEM handling).
  // Reject POLICY_REJECT_ALL before writes until the guest's distinct
  // restricted-networking mode has a reviewed implementation.
  String low="setUidPolicyUncheckedUL(IIZ)V";
  m.put(low,guardRejectAll(find(c,low)));
  // Start-up snapshot and persistent VPN restrictions. The exact guest
  // initialization call is under the UID rules lock.
  String init="initService(Ljava/util/concurrent/CountDownLatch;)V";
  var initMet=find(c,init);
  m.put(init,insertAfter(initMet,S+"->updateRulesForAppIdleParoleUL()V",self->List.of(call(Opcode.INVOKE_VIRTUAL,ref(S,"sendUidsAllowedTransportsUL","V"),self))));
  // No fake successful lockdown setup: initialize host's real VPN enforcement
  // through ConnectivityManager, failing guest initialization on error.
  var v=new MethodImplementationBuilder(4); // p0=v3
  append(v,call(Opcode.INVOKE_VIRTUAL,ref(S,"getUidsWithLockdownPolicy","Ljava/util/List;"),3),reg(Opcode.MOVE_RESULT_OBJECT,0),
    fld(Opcode.IGET_OBJECT,1,3,S,"mConnManager","Landroid/net/ConnectivityManager;"),small(2,1),
    call(Opcode.INVOKE_VIRTUAL,ref("Landroid/net/ConnectivityManager;","setRequireVpnForUids","V","Z","Ljava/util/Collection;"),1,2,0),
    new BuilderInstruction10x(Opcode.RETURN_VOID));
  var vmethod=new ImmutableMethod(S,"oneosRestoreVpnLockdown",List.of(),"V",AccessFlags.PRIVATE.getValue(),Set.of(),Set.of(),v.getMethodImplementation());
  addMethod(m,vmethod);
  // registerNetworkCallback's receiver is not this, so use the known guest
  // initService's v1 (saved 'this') verified by the exact input hash.
  var im=new MutableMethodImplementation(m.get(init).getImplementation());int anchor=-1;
  for(int i=0;i<im.getInstructions().size();i++){var x=im.getInstructions().get(i);
   if(x instanceof ReferenceInstruction&&((ReferenceInstruction)x).getReference().toString().equals("Lcom/android/server/usage/AppStandbyInternal;->addListener(Lcom/android/server/usage/AppStandbyInternal$AppIdleStateChangeListener;)V")){
    need(anchor<0,"Multiple app standby anchors");anchor=i;
   }}
  need(anchor>=0,"No app standby anchor");
  need(vpnSelf>=0&&vpnSelf<16,"Unexpected initService receiver");
  im.addInstruction(anchor+1,call(Opcode.INVOKE_DIRECT,ref(S,"oneosRestoreVpnLockdown","V"),vpnSelf));
  m.put(init,rebuild(m.get(init),im));
  return Map.of(S,merge(c,f,m));
 }
 static String sha(File f)throws Exception{var md=MessageDigest.getInstance("SHA-256");try(var in=new FileInputStream(f)){byte[] buf=new byte[1<<20];int n;while((n=in.read(buf))!=-1)md.update(buf,0,n);}return HexFormat.of().formatHex(md.digest());}
 static void checked(File f,String expected)throws Exception{need(sha(f).equals(expected),"Unsupported input "+f);}
 static String classHash(ClassDef c)throws Exception{
  var tmp=Files.createTempFile("oneos-class",".dex");
  try{DexFileFactory.writeDexFile(tmp.toString(),new ImmutableDexFile(OPS,List.of(c)));return sha(tmp.toFile());}
  finally{Files.deleteIfExists(tmp);}
 }
 static void putZip(ZipOutputStream out,String name,long time,int method,byte[] data)throws IOException{
  var e=new ZipEntry(name);if(time>=0)e.setTime(time);e.setMethod(method);
  if(method==ZipEntry.STORED){var crc=new CRC32();crc.update(data);e.setSize(data.length);e.setCompressedSize(data.length);e.setCrc(crc.getValue());}
  out.putNextEntry(e);out.write(data);out.closeEntry();
 }
 static void writeJar(File original,File output,Map<String,ClassDef> replacements)throws Exception {
  var z=DexFileFactory.loadDexContainer(original,OPS);var used=new HashSet<String>();var dexNames=z.getDexEntryNames();var newDex=new TreeMap<String,byte[]>();
  // Repack changed entries only; move patched classes to a new final dex to
  // avoid overflowing almost full framework method-index tables.
  var added=new ArrayList<ClassDef>();
  for(String e:dexNames){
   var old=z.getEntry(e).getDexFile();var keep=new ArrayList<ClassDef>();boolean changed=false;
   for(var c:old.getClasses())if(replacements.containsKey(c.getType())){added.add(replacements.get(c.getType()));used.add(c.getType());changed=true;}else keep.add(c);
   if(changed){var tmp=Files.createTempFile("oneos-dex",".dex");
    try{DexFileFactory.writeDexFile(tmp.toString(),new ImmutableDexFile(old.getOpcodes(),keep));newDex.put(e,Files.readAllBytes(tmp));}finally{Files.deleteIfExists(tmp);}}
  }
  for(var r:replacements.entrySet())if(!used.contains(r.getKey()))added.add(r.getValue());
  var tmp=Files.createTempFile("oneos-add",".dex");
  try{DexFileFactory.writeDexFile(tmp.toString(),new ImmutableDexFile(OPS,added));newDex.put("classes"+(dexNames.size()+1)+".dex",Files.readAllBytes(tmp));}finally{Files.deleteIfExists(tmp);}
  try(var in=new ZipFile(original);var out=new ZipOutputStream(new FileOutputStream(output))){
   for(var e:Collections.list(in.entries())){
    // No signed guest jar should be used without the project re-signing package.
    String n=e.getName();if(n.matches("META-INF/.*\\.(SF|RSA|DSA|EC)"))throw new IOException("Signed input JAR unsupported: "+n);
    byte[] data;if(newDex.containsKey(n))data=newDex.remove(n);else try(var is=in.getInputStream(e)){data=is.readAllBytes();}
    putZip(out,n,e.getTime(),n.endsWith(".dex")?ZipEntry.STORED:e.getMethod(),data);
   }
   for(var e:newDex.entrySet())putZip(out,e.getKey(),1230768000000L,ZipEntry.STORED,e.getValue());
  }
  var verified=classes(output);for(var e:replacements.entrySet())need(verified.containsKey(e.getKey()),"Missing output "+e.getKey());
  System.out.println(output+" SHA-256 "+sha(output));
 }
 public static void main(String[] args)throws Exception{
  need(args.length==3||args.length==4,"Usage: OriginOsNetworkPolicyBridge <extracted ABI directory> <new output directory> <zipalign executable> [original OneOS guarded services_patched.jar]");
  var in=Path.of(args[0]);var out=Path.of(args[1]);need(!Files.exists(out),"Output directory already exists");
  var gf=in.resolve("guest/framework/framework.jar").toFile();var gs=in.resolve("guest/framework/services.jar").toFile();var hf=in.resolve("host/framework/framework.jar").toFile();var hs=in.resolve("host/framework/services.jar").toFile();
  checked(gf,"ed41413d7ec4b8e43bfc9424a451dfc6d8922e4b5a4e35745129224ae600c29a");checked(gs,"92b124462bc0a177dda7e87ebcb400d2d87f64688b4a0efeb1ca1f48f05cf57a");
  checked(hf,"01309279063858e060192b0fa1a5441a8a0bb0b6b7f5aca19e96ad7c0d367304");checked(hs,"7b7ce38bb402238953ee12f9315092db9e9b966d2145cac8543a4486d2fa112e");
  checked(in.resolve("host/javalib/service-connectivity.jar").toFile(),"69507b486a1e6db77b1a3b4810db5c43753f3a9fe6219638a0d58c3067ce8c70");
  var stock=classes(gs);
  var f=framework(classes(gf),classes(hf));var s=services(stock,classes(hs));Files.createDirectories(out);
  File serviceBase=gs;
  if(args.length==4){
    serviceBase=new File(args[3]);
    checked(serviceBase,"f1f8eaf66dbfe6702b320612c7157fec6b5da3d5e74d1b5df05b95270827a6ea");
    // OneOS guards are mandatory. Never replace the complete guarded services
    // with a stock image. If the target class was independently patched, stop.
    need(classHash(require(stock,S)).equals(classHash(require(classes(serviceBase),S))),
        "Guarded services modifies NetworkPolicyManagerService; manual merge required");
    System.out.println("Guarded source SHA-256 "+sha(serviceBase));
  }else System.out.println("WARNING: original stock services, offline test ONLY; it lacks OneOS data-isolation guards");
  var zipalign=new File(args[2]);need(zipalign.canExecute(),"zipalign unavailable");
  for(String name:List.of("framework.jar","services.jar")){
    var raw=out.resolve(name+".unaligned");var fin=out.resolve(name);
    writeJar(name.equals("framework.jar")?gf:serviceBase,raw.toFile(),name.equals("framework.jar")?f:s);
    need(new ProcessBuilder(zipalign.getAbsolutePath(),"-f","4",raw.toString(),fin.toString()).inheritIO().start().waitFor()==0,"zipalign failed");
    need(new ProcessBuilder(zipalign.getAbsolutePath(),"-c","4",fin.toString()).inheritIO().start().waitFor()==0,"alignment verification failed");
    Files.delete(raw);
    classes(fin.toFile());System.out.println(fin+" SHA-256 "+sha(fin.toFile()));
  }
  System.out.println("Offline candidate only. Do NOT install or publish without ART/device testing and signed OneOS package integration.");
 }
}

