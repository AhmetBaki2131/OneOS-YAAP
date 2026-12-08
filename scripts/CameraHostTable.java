import java.io.*;import java.util.*;
public class CameraHostTable {
 public static void main(String[] a)throws Exception{
  var h=OriginOsNetworkPolicyBridge.classes(new File(a[0]));
  for(String t:CameraProxyAudit.TYPES){
   var c=h.get(t+";");var slot=A05RomAbiAudit.slots(h.get(t+"$Stub;"));
   for(var m:c.getMethods())if(slot.containsKey(m.getName()))System.out.println(t.substring(1).replace('/','.')+" "+m.getName()+" "+slot.get(m.getName())+" "+OriginOsNetworkPolicyBridge.key(m));
  }
 }
}
