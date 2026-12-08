import java.io.*;import java.util.*;import com.android.tools.smali.dexlib2.iface.*;import com.android.tools.smali.dexlib2.iface.instruction.*;import com.android.tools.smali.dexlib2.iface.reference.*;
public final class OneUi95AbiCheck {
 public static void main(String[] a)throws Exception{
  var before=new HashMap<String,ClassDef>();var after=new HashMap<String,ClassDef>();
  for(String type:List.of("framework","services")){
   before.putAll(OriginOsNetworkPolicyBridge.classes(new File(a[0],type+".jar")));
   after.putAll(OriginOsNetworkPolicyBridge.classes(new File(a[1],type+".jar")));
  }
  for(String type:List.of("Landroid/net/INetworkPolicyManager$Stub;","Landroid/net/INetworkPolicyListener$Stub;")){
   var old=A05RomAbiAudit.slots(before.get(type));var now=A05RomAbiAudit.slots(after.get(type));
   for(var e:old.entrySet())if(!Objects.equals(e.getValue(),now.get(e.getKey())))throw new IllegalStateException("Changed existing Binder slot "+e);
   System.out.println("PRESERVED "+type+" : "+old.size()+"; new="+(now.size()-old.size()));
  }
  // The exact service guard uses the live host table, not baked host-specific slots.
  final String proxy="Lcom/android/server/pm/OneOSInstalldProxy;", codes="Lcom/android/server/pm/OneOSInstalldCodes;";
  for (var map:List.of(before,after)) {
    if(!map.containsKey(proxy)||!map.containsKey(codes))throw new IllegalStateException("One UI 9.5 services not runtime-coded");
    var dynamic=new HashSet<String>();
    for(var m:map.get(proxy).getMethods()) {
      if(m.getImplementation()==null)continue;
      for(var i:m.getImplementation().getInstructions())
        if(i instanceof ReferenceInstruction ri && ri.getReference() instanceof MethodReference mr
            && mr.getDefiningClass().equals(codes) && mr.getName().equals("code"))
          dynamic.add(m.getName());
    }
    if(!dynamic.containsAll(Set.of("createFsveritySetupAuthToken","enableFsverity")))
      throw new IllegalStateException("Required YAAP fsverity slots are not runtime-coded: "+dynamic);
    System.out.println("One UI 9.5 runtime IInstalld table verified ("+dynamic.size()+" methods)");
  }
  var classes=new TreeSet<>(OneOSA05PolicyReplay.FRAMEWORK);classes.addAll(OneUi95PolicyReplay.SERVICE);
  var issues=new TreeSet<String>();
  for(String c:classes){
    for(var m:after.get(c).getMethods()){
      var impl=m.getImplementation();if(impl==null)continue;
      for(var i:impl.getInstructions()){
        if(!(i instanceof ReferenceInstruction ri))continue;
        var ref=ri.getReference();String t=null;
        if(ref instanceof MethodReference mr)t=mr.getDefiningClass();
        if(ref instanceof FieldReference fr)t=fr.getDefiningClass();
        if(t!=null&&after.containsKey(t)&&!OneOSAudit.find(after,t,ref,new HashSet<>())&&
           (!before.containsKey(t)||OneOSAudit.find(before,t,ref,new HashSet<>())))issues.add(c+" "+m.getName()+" -> "+ref);
      }
    }
  }
  if(!issues.isEmpty())throw new IllegalStateException("Unresolved new reference: "+issues);
  System.out.println("PASS: all changed classes have no newly unresolved internal references.");
 }
}
