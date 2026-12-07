/*
 * HyperOS 4 Global hk r2 / Infinity-X Android 17 A05 experiment.
 * Build a narrow class-level patch from the exact guarded input JARs and the
 * previously audited A055F host ABI. Do not use the Vivo candidate JARs.
 * The host framework/APEX and all unrelated Xiaomi/OneOS guards are retained.
 */
import java.io.*;
import java.nio.file.*;
import java.util.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;

public final class HyperOsNetworkPolicyBridge extends OriginOsNetworkPolicyBridge {
 static final String HOST_F="01309279063858e060192b0fa1a5441a8a0bb0b6b7f5aca19e96ad7c0d367304";
 static final String HOST_S="7b7ce38bb402238953ee12f9315092db9e9b966d2145cac8543a4486d2fa112e";
 static final String HOST_C="69507b486a1e6db77b1a3b4810db5c43753f3a9fe6219638a0d58c3067ce8c70";
 static final String GUEST_F="b97cd4d84be630d80a7ea4ad10a4cf0d8b4b9b99ba0e697f0799c5dab769ca91";
 static final String GUEST_S="ca212255fcba050baef50249cafd996882630e5889b5b6c13f7d96ea0909a8c1";
 static void verifyBinderSlots(ClassDef guest,ClassDef host,int oldMax) {
   var gf=fields(guest);var hf=fields(host);
   int count=0;
   for(var e:gf.entrySet())if(e.getKey().startsWith("TRANSACTION_")){
     var donor=hf.get(e.getKey());
     need(donor!=null&&Objects.equals(donor.getInitialValue(),e.getValue().getInitialValue()),"Changed existing Binder slot "+e.getKey());
     count++;
   }
   need(count==oldMax,"unexpected Binder transaction count "+count);
 }
 static Map<String,ClassDef> hyperFramework(Map<String,ClassDef> g,Map<String,ClassDef> h) {
   // Xiaomi's common slots 1..26 and listener slots 1..7 are identical to
   // the audited host. Slot 29 is free; 27/28 (backup/restore) are not used
   // by the host ConnectivityService and are deliberately not implemented.
   verifyBinderSlots(require(g,Q),require(h,Q),26);
   verifyBinderSlots(require(g,L+"$Stub;"),require(h,L+"$Stub;"),7);
   need(!g.containsKey(N+"$AllowedTransportsCallback;"),"callback already present");
   var out=framework(g,h);
   // Keep Xiaomi's Listener implementation, adding only the optional
   // callback used by compatible subscribers. The new proxy gets real events.
   String t=N+"$Listener;";
   var c=require(g,t);var m=methods(c);
   addMethod(m,find(require(h,t),"onAllowedTransportsChanged([I[J)V"));
   out.put(t,merge(c,fields(c),m));
   return out;
 }
 static void audit(Map<String,ClassDef> all,Map<String,ClassDef> changes) {
   // Same method/field signatures must survive. Any reference to an available
   // class that was resolvable before must still resolve after the merge.
   var merged=new HashMap<>(all);merged.putAll(changes);
   for(var e:changes.entrySet()){
     var before=all.get(e.getKey());var after=e.getValue();
     if(before!=null){
       var members=OneOSAudit.members(before);members.removeAll(OneOSAudit.members(after));need(members.isEmpty(),"lost members "+e.getKey()+": "+members);
     }
     for(var method:after.getMethods()){
       if(method.getImplementation()==null)continue;
       var oldRefs=new HashSet<String>();
       var prior=before==null?null:methods(before).get(key(method));
       if(prior!=null&&prior.getImplementation()!=null)for(var ins:prior.getImplementation().getInstructions())
         if(ins instanceof ReferenceInstruction ri)oldRefs.add(ri.getReference().toString());
       for(var ins:method.getImplementation().getInstructions())if(ins instanceof ReferenceInstruction ri){
         var ref=ri.getReference();String target=null;
         if(ref instanceof MethodReference mr)target=mr.getDefiningClass();
         if(ref instanceof FieldReference fr)target=fr.getDefiningClass();
         if(target!=null&&merged.containsKey(target)&&!OneOSAudit.find(merged,target,ref,new HashSet<>()))
           need(oldRefs.contains(ref.toString())&&all.containsKey(target)&&!OneOSAudit.find(all,target,ref,new HashSet<>()),"new unresolved reference "+after.getType()+" "+key(method)+" "+ref);
       }
     }
   }
 }
 public static void main(String[] a)throws Exception {
   need(a.length==4||(a.length==5&&a[4].equals("--china")),"Usage: HyperOsNetworkPolicyBridge <host ABI dir> <guarded framework> <guarded services> <new output dir> [--china]");
   boolean china=a.length==5;
   var host=Path.of(a[0]);var fw=new File(a[1]);var sv=new File(a[2]);var out=Path.of(a[3]);need(!Files.exists(out),"output exists");
   var hf=host.resolve("framework/framework.jar").toFile();var hs=host.resolve("framework/services.jar").toFile();
   checked(hf,HOST_F);checked(hs,HOST_S);checked(host.resolve("javalib/service-connectivity.jar").toFile(),HOST_C);checked(fw,china?"039050a9c018cc98dd515c82e8d7f2a8731d0fc4b8c96a19d3f7c893036aeef9":GUEST_F);
   checked(sv,china?"c268cf92195bfca7792cbe4562217eaf99beba5c2b24fe1a77bed04005b3ccb8":GUEST_S);
   var gf=classes(fw);var gs=classes(sv);
   // The exact hk service has the same initialization anchors and policy
   // fields as the prior bridge, but a different DEX class body. Merge its
   // own original service, not the OriginOS service. Keep its low-level
   // policy storage and permissions; reject unsupported REJECT_ALL explicitly.
   need(classHash(require(gs,S)).equals(china?"2a17ae864068888fea2216de47696871999776853a4367b6d9805104121cd396":"d079f524e70bb9c5339f0dc03d737f23759eed7a116a1a49051de7b48c8bcfa8"),"unexpected Xiaomi NetworkPolicyManagerService");
   var f=hyperFramework(gf,classes(hf));var s=services(gs,classes(hs));
   var all=new HashMap<>(gf);all.putAll(gs);var changes=new HashMap<>(f);changes.putAll(s);audit(all,changes);
   Files.createDirectories(out);
   for(var en:Map.of("framework",f,"services",s).entrySet()){
     var name=en.getKey();var patch=en.getValue();var names=new TreeSet<>(patch.keySet());
     Files.write(out.resolve(name+".classes.txt"),names);
     Files.write(out.resolve(name+".patch.dex"),ReplayOriginOsBridge.dexBytes(patch.values(),OPS));
     ReplayOriginOsBridge.extract(name.equals("framework")?fw:sv,names,out.resolve(name+".base.dex").toFile());
     System.out.println(name+": target classes "+names.size()+", original signatures retained, no newly unresolved internal refs.");
   }
 }
}
