/*
 * Read-only audit of ROM overlays against the exact host framework and retained
 * Tethering module. Missing declarations are evidence, not automatic patches.
 * Any guest's uncollected stock/vendor classes or native HAL remain unverified.
 */
import java.io.*;
import java.util.*;
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;
import com.android.tools.smali.dexlib2.iface.value.IntEncodedValue;

public final class A05RomAbiAudit {
 static Map<String,ClassDef> readDir(File d)throws Exception {
   var m=new HashMap<String,ClassDef>();var fs=d.listFiles();
   if(fs==null)throw new IOException("Missing "+d);
   Arrays.sort(fs,Comparator.comparing(File::getName));
   for(var f:fs)if(f.isFile()&&f.getName().endsWith(".jar"))m.putAll(OriginOsNetworkPolicyBridge.classes(f));
   return m;
 }
 static String element(String type) {
   while(type.startsWith("["))type=type.substring(1);
   return type;
 }
 static void type(String t,Map<String,ClassDef> host,Map<String,ClassDef> guest,Set<String> problems) {
   if(t==null)return; t=element(t);
   if(host.containsKey(t)&&!guest.containsKey(t))problems.add("TYPE\t"+t);
 }
 static void reference(Reference r,Map<String,ClassDef> host,Map<String,ClassDef> guest,Set<String> problems){
   if(r instanceof TypeReference tr)type(tr.getType(),host,guest,problems);
   if(r instanceof MethodReference m){
     type(m.getDefiningClass(),host,guest,problems);type(m.getReturnType(),host,guest,problems);
     for(var t:m.getParameterTypes())type(t.toString(),host,guest,problems);
     if(host.containsKey(m.getDefiningClass())&&OneOSAudit.find(host,m.getDefiningClass(),m,new HashSet<>())&&
        !OneOSAudit.find(guest,m.getDefiningClass(),m,new HashSet<>()))problems.add("METHOD\t"+m);
   }
   if(r instanceof FieldReference f){
     type(f.getDefiningClass(),host,guest,problems);type(f.getType(),host,guest,problems);
     if(host.containsKey(f.getDefiningClass())&&OneOSAudit.find(host,f.getDefiningClass(),f,new HashSet<>())&&
        !OneOSAudit.find(guest,f.getDefiningClass(),f,new HashSet<>()))problems.add("FIELD\t"+f);
   }
 }
 static Set<String> moduleReferences(Map<String,ClassDef> host,Map<String,ClassDef> module,Map<String,ClassDef> guest){
   var effective=new HashMap<>(module);effective.putAll(guest);
   var problems=new TreeSet<String>();
   for(var c:module.values()){
     type(c.getSuperclass(),host,effective,problems);
     for(var t:c.getInterfaces())type(t,host,effective,problems);
     for(var f:c.getFields())type(f.getType(),host,effective,problems);
     for(var m:c.getMethods()){
       type(m.getReturnType(),host,effective,problems);
       for(var t:m.getParameterTypes())type(t.toString(),host,effective,problems);
       var impl=m.getImplementation();if(impl==null)continue;
       for(var i:impl.getInstructions())if(i instanceof ReferenceInstruction ri)reference(ri.getReference(),host,effective,problems);
     }
   }
   return problems;
 }
 static Map<String,Integer> slots(ClassDef c) {
   var map=new TreeMap<String,Integer>();
   if(c!=null)for(var f:c.getFields())if(f.getName().startsWith("TRANSACTION_")&&f.getInitialValue() instanceof IntEncodedValue n)map.put(f.getName().substring(12),n.getValue());
   return map;
 }
 static void binder(String name,Map<String,ClassDef> h,Map<String,ClassDef> g) {
   var a=slots(h.get(name));var b=slots(g.get(name));
   if(a.isEmpty()||b.isEmpty()){System.out.println("BINDER_UNAVAILABLE\t"+name);return;}
   int n=0;for(var e:a.entrySet())if(b.containsKey(e.getKey())&&!b.get(e.getKey()).equals(e.getValue()))n++;
   var absent=new TreeSet<>(a.keySet());absent.removeAll(b.keySet());
   System.out.println("BINDER\t"+name+"\tshifted="+n+"\thost_only="+String.join(",",absent));
 }
 public static void main(String[] args)throws Exception {
   if(args.length<3)throw new IllegalArgumentException("host/framework host/javalib guestDir...");
   var host=readDir(new File(args[0]));var module=readDir(new File(args[1]));
   for(int i=2;i<args.length;i++){
     var dir=new File(args[i]);System.out.println("ROM\t"+dir.getName());
     if(!new File(dir,"framework.jar").isFile()||!new File(dir,"services.jar").isFile()){
       System.out.println("INCOMPLETE\tmissing framework.jar or services.jar");continue;
     }
     var guest=readDir(dir);
     var bad=moduleReferences(host,module,guest);
     System.out.println("REFERENCES\t"+bad.size());bad.forEach(System.out::println);
     for(var n:List.of("Landroid/net/INetworkPolicyManager$Stub;","Landroid/net/INetworkPolicyListener$Stub;",
        "Landroid/hardware/ICameraService$Stub;","Landroid/hardware/ICameraServiceListener$Stub;",
        "Landroid/os/IInstalld$Stub;","Landroid/os/IVold$Stub;"))binder(n,host,guest);
   }
 }
}
