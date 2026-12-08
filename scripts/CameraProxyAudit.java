import java.io.*;import java.util.*;import com.android.tools.smali.dexlib2.iface.*;import com.android.tools.smali.dexlib2.iface.reference.*;import com.android.tools.smali.dexlib2.iface.instruction.*;
public final class CameraProxyAudit {
 static final List<String> TYPES=List.of("Landroid/hardware/ICameraService","Landroid/hardware/ICameraServiceListener","Landroid/hardware/camera2/ICameraDeviceUser","Landroid/hardware/camera2/ICameraDeviceCallbacks");
 static Integer tx(Method m){
  if(m.getImplementation()==null)return null;
  Map<Integer,Integer> vals=new HashMap<>();Integer result=null;
  for(var i:m.getImplementation().getInstructions()){
   if(i.getOpcode().name.startsWith("const") && i instanceof OneRegisterInstruction r && i instanceof NarrowLiteralInstruction v)vals.put(r.getRegisterA(),v.getNarrowLiteral());
   if(i instanceof ReferenceInstruction ri && ri.getReference() instanceof MethodReference r && r.getDefiningClass().equals("Landroid/os/IBinder;")&&r.getName().equals("transact")){
    int reg=i instanceof FiveRegisterInstruction f?f.getRegisterD():((RegisterRangeInstruction)i).getStartRegister()+1;
    if(result!=null)throw new IllegalStateException("multiple transact "+m);
    result=vals.get(reg);
    if(result==null)throw new IllegalStateException("no transact literal "+m);
   }
  }return result;
 }
 public static void main(String[] a)throws Exception{
  var h=OriginOsNetworkPolicyBridge.classes(new File(a[0]));var g=OriginOsNetworkPolicyBridge.classes(new File(a[1]));
  for(String n:TYPES){
   var hs=A05RomAbiAudit.slots(h.get(n+"$Stub;"));var hm=OriginOsNetworkPolicyBridge.methods(h.get(n+";"));var gp=OriginOsNetworkPolicyBridge.methods(g.get(n+"$Stub$Proxy;"));
   int same=0,shift=0,unsupported=0,guarded=0;
   for(var v:gp.values()){
    Integer t=tx(v);if(t==null){if(!hm.containsKey(OriginOsNetworkPolicyBridge.key(v))&&hs.containsKey(v.getName())==false&&v.getName().matches("^(?!asBinder|getInterfaceDescriptor|<init>).*"))guarded++;continue;}
    Integer want=hs.get(v.getName());
    if(want==null||!hm.containsKey(OriginOsNetworkPolicyBridge.key(v))){unsupported++;System.out.println(n+" unsupported "+OriginOsNetworkPolicyBridge.key(v)+" active="+t);}
    else if(!want.equals(t)){shift++;System.out.println(n+" MISMATCH "+v.getName()+" guest="+t+" host="+want);}
    else same++;
   }
   System.out.println(n+" correct="+same+" mismatched="+shift+" active-unsupported="+unsupported+" already-guarded="+guarded);
  }
 }
}
