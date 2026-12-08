/* A05 Infinity-X/One UI 9.5 beta 2, exact-input offline bridge. */
import java.io.*;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import java.util.zip.*;
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;
import com.android.tools.smali.dexlib2.iface.value.IntEncodedValue;
import com.android.tools.smali.dexlib2.builder.*;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.reference.*;
import com.android.tools.smali.dexlib2.immutable.value.*;


public final class OneUi95NetworkBridge extends OriginOsNetworkPolicyBridge {
 static final int TX=34;
 static final String H="Lcom/android/server/net/OneOSA05SamsungPolicy;";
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
  // Do NOT replace the manager Binder family wholesale: Samsung uses all 1..33, including Wi-Fi firewall at 29.
  // Add the first free guest slot, 34; host callers link to the guest Proxy.
  for(String suffix:List.of(";","$Default;","$Stub$Proxy;")){
   String t=I+suffix;var c=require(g,t);var mm=methods(c);var added=find(require(h,t),POLICY);
   if(suffix.equals("$Stub$Proxy;")){
    var impl=new MutableMethodImplementation(added.getImplementation());int count=0;
    for(int j=0;j<impl.getInstructions().size();j++){
     var x=impl.getInstructions().get(j);
     if(x.getOpcode()==Opcode.CONST_16 && x instanceof NarrowLiteralInstruction lit && lit.getNarrowLiteral()==29){
      impl.replaceInstruction(j,new BuilderInstruction21s(Opcode.CONST_16,((OneRegisterInstruction)x).getRegisterA(),TX));count++;
     }
    }
    need(count==1,"Host proxy transaction literal changed");added=rebuild(added,impl);
   }
   addMethod(mm,added);out.put(t,merge(c,fields(c),mm));
  }
  var stub=require(g,Q);var sf=fields(stub);var sm=methods(stub);
  need(((IntEncodedValue)sf.get("TRANSACTION_setFirewallRuleWifi").getInitialValue()).getValue()==29,"Samsung Wi-Fi slot changed");
  var slots=new TreeSet<Integer>();for(var f0:sf.values())if(f0.getName().startsWith("TRANSACTION_"))slots.add(((IntEncodedValue)f0.getInitialValue()).getValue());
  need(slots.size()==33 && slots.first()==1 && slots.last()==33,"Samsung manager transactions changed");
  var trans=fields(require(h,Q)).get("TRANSACTION_notifyDenylistChanged");
  addField(sf,new ImmutableField(Q,trans.getName(),trans.getType(),trans.getAccessFlags(),new ImmutableIntEncodedValue(TX),trans.getAnnotations(),trans.getHiddenApiRestrictions()));
  var old=find(stub,OLD_TRANS);sm.put("oneosLegacyOnTransact(ILandroid/os/Parcel;Landroid/os/Parcel;I)Z",rename(old,"oneosLegacyOnTransact"));
  var b=new MethodImplementationBuilder(9); // v4..v8 = this, code, data, reply, flags
  append(b,new BuilderInstruction21s(Opcode.CONST_16,0,TX),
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
  sm.put(OLD_TRANS,rebuild(old,b.getMethodImplementation()));
  String nameKey="getDefaultTransactionName(I)Ljava/lang/String;";
  var oldName=find(stub,nameKey);
  addMethod(sm,rename(oldName,"oneosLegacyTransactionName"));
  var names=new MethodImplementationBuilder(2);
  append(names,new BuilderInstruction21s(Opcode.CONST_16,0,TX),new BuilderInstruction22t(Opcode.IF_NE,1,0,names.getLabel("legacy")),
    str(0,"notifyDenylistChanged"),reg(Opcode.RETURN_OBJECT,0));
  names.addLabel("legacy");append(names,call(Opcode.INVOKE_STATIC,ref(Q,"oneosLegacyTransactionName","Ljava/lang/String;","I"),1),
    reg(Opcode.MOVE_RESULT_OBJECT,0),reg(Opcode.RETURN_OBJECT,0));
  sm.put(nameKey,rebuild(oldName,names.getMethodImplementation()));
  if(sm.containsKey("getMaxTransactionId()I")){
   var oldMax=sm.get("getMaxTransactionId()I");var max=new MethodImplementationBuilder(2);
   append(max,new BuilderInstruction21s(Opcode.CONST_16,0,TX-1),reg(Opcode.RETURN,0));
   sm.put("getMaxTransactionId()I",rebuild(oldMax,max.getMethodImplementation()));
  }
  out.put(Q,merge(stub,sf,sm));
  return out;
 }

 static Map<String,ClassDef> services(Map<String,ClassDef> g,Map<String,ClassDef> h,Map<String,ClassDef> helper){
  var c=require(g,S);var d=require(h,S);var f=fields(c);var m=methods(c);
  addField(f,fields(d).get("mDisallowedUidsDenylist"));
  var ctor=m.values().stream().filter(x->x.getName().equals("<init>")&&x.getParameterTypes().size()==8).findFirst().orElseThrow();
  m.put(key(ctor),insertAfter(ctor,Q+"-><init>()V",self->List.of(type(Opcode.NEW_INSTANCE,0,"Landroid/util/ArraySet;"),
    call(Opcode.INVOKE_DIRECT,ref("Landroid/util/ArraySet;","<init>","V"),0),fld(Opcode.IPUT_OBJECT,0,self,S,"mDisallowedUidsDenylist","Ljava/util/Set;"))));
  // Retain the exact host denylist implementation; restrict mutation to UID 1000.
  var notify=find(d,POLICY);var nb=new MutableMethodImplementation(notify.getImplementation());
  var go=nb.newLabelForIndex(0);
  var pre=List.<BuilderInstruction>of(call(Opcode.INVOKE_STATIC,ref("Landroid/os/Binder;","getCallingUid","I")),reg(Opcode.MOVE_RESULT,0),
    new BuilderInstruction21s(Opcode.CONST_16,1,1000),new BuilderInstruction22t(Opcode.IF_EQ,0,1,go),
    type(Opcode.NEW_INSTANCE,0,"Ljava/lang/SecurityException;"),str(1,"System UID required for denylist reporting"),
    call(Opcode.INVOKE_DIRECT,ref("Ljava/lang/SecurityException;","<init>","V","Ljava/lang/String;"),0,1),reg(Opcode.THROW,0));
  for(int j=0;j<pre.size();j++)nb.addInstruction(j,pre.get(j));
  addMethod(m,rebuild(notify,nb));
  // Keep Samsung's firewall and permission checks byte-for-byte in renamed methods.
  String blocked="isUidNetworkingBlocked(IZ)Z";var old=find(c,blocked);
  addMethod(m,rename(old,"oneosLegacyIsUidNetworkingBlocked"));
  var b=new MethodImplementationBuilder(4); // p0=v1,p1=v2,p2=v3
  append(b,call(Opcode.INVOKE_VIRTUAL,ref(S,"oneosLegacyIsUidNetworkingBlocked","Z","I","Z"),1,2,3),reg(Opcode.MOVE_RESULT,0),
    new BuilderInstruction21t(Opcode.IF_NEZ,0,b.getLabel("answer")),
    call(Opcode.INVOKE_STATIC,ref(H,"blocked","Z",S,"I"),1,2),reg(Opcode.MOVE_RESULT,0));
  b.addLabel("answer");append(b,reg(Opcode.RETURN,0));m.put(blocked,rebuild(old,b.getMethodImplementation()));
  String register="registerListener(Landroid/net/INetworkPolicyListener;)V";var regOld=find(c,register);
  addMethod(m,rename(regOld,"oneosLegacyRegisterListener"));
  var r=new MethodImplementationBuilder(2);append(r,
    call(Opcode.INVOKE_VIRTUAL,ref(S,"oneosLegacyRegisterListener","V","Landroid/net/INetworkPolicyListener;"),0,1),
    call(Opcode.INVOKE_STATIC,ref(H,"registered","V",S,"Landroid/net/INetworkPolicyListener;"),0,1),
    new BuilderInstruction10x(Opcode.RETURN_VOID));m.put(register,rebuild(regOld,r.getMethodImplementation()));
  String setter="setFirewallPolicyNL(IIZ)V";var setOld=find(c,setter);
  addMethod(m,rename(setOld,"oneosLegacySetFirewallPolicyNL"));
  var s=new MethodImplementationBuilder(4);append(s,
    call(Opcode.INVOKE_VIRTUAL,ref(S,"oneosLegacySetFirewallPolicyNL","V","I","I","Z"),0,1,2,3),
    call(Opcode.INVOKE_STATIC,ref(H,"changed","V",S,"I","I"),0,1,2),new BuilderInstruction10x(Opcode.RETURN_VOID));
  m.put(setter,rebuild(setOld,s.getMethodImplementation()));
  var out=new TreeMap<String,ClassDef>();out.put(S,merge(c,f,m));out.putAll(helper);
  need(out.keySet().equals(Set.of(S,H,H.replace(";","$Event;"))),"Unexpected helper classes");
  return out;
 }
 static void writeClasses(Collection<? extends ClassDef> cs,Path p)throws Exception{
  var a=new ArrayList<ClassDef>(cs);a.sort(Comparator.comparing(ClassDef::getType));
  DexFileFactory.writeDexFile(p.toString(),new ImmutableDexFile(OPS,a));
 }
 static void emit(Map<String,ClassDef> orig,Map<String,ClassDef> patch,Path dir,String name)throws Exception{
  var prior=new ArrayList<ClassDef>();for(var key:patch.keySet())if(orig.containsKey(key))prior.add(orig.get(key));
  writeClasses(prior,dir.resolve(name+".base.dex"));writeClasses(patch.values(),dir.resolve(name+".patch.dex"));
  Files.write(dir.resolve(name+".classes.txt"),new TreeSet<>(patch.keySet()));
 }
 public static void main(String[] args)throws Exception{
  need(args.length==7,"usage: guest-stock-framework guest-stock-services guest-guarded-services host-framework host-services helper.dex new-output");
  File gf=new File(args[0]),gs=new File(args[1]),gg=new File(args[2]),hf=new File(args[3]),hs=new File(args[4]);Path out=Path.of(args[6]);Files.createDirectory(out);
  checked(gf,"06f7334e2c1e6cfe8ce2c215a4233656be4adace008c0b13b081f1ad519ea95e");checked(gs,"e6b60abf482d3981f22ff68380294bbf1bd3a5c23fe1c72a023e17d1f4a7c90d");
  checked(gg,"5aa6f0b1ba34db2cffb8f2b6df824ac97d46ec07496eb06c0fd564b89ad94e7a");
  checked(hf,"01309279063858e060192b0fa1a5441a8a0bb0b6b7f5aca19e96ad7c0d367304");checked(hs,"7b7ce38bb402238953ee12f9315092db9e9b966d2145cac8543a4486d2fa112e");
  var fbase=classes(gf);var sbase=classes(gg);var stock=classes(gs);
  need(classHash(require(stock,S)).equals(classHash(require(sbase,S))),"Guarded Samsung network service independently modified");
  var helper=new TreeMap<String,ClassDef>();for(var c:DexFileFactory.loadDexFile(new File(args[5]),OPS).getClasses())helper.put(c.getType(),c);
  emit(fbase,framework(fbase,classes(hf)),out,"framework");emit(sbase,services(sbase,classes(hs),helper),out,"services");
  System.out.println("PASS: exact inputs, Samsung Binder slots retained, adapter generated.");
 }
}

