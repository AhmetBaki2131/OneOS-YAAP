import java.io.*;import java.util.*;
import com.android.tools.smali.dexlib2.*;import com.android.tools.smali.dexlib2.iface.*;import com.android.tools.smali.dexlib2.iface.reference.*;import com.android.tools.smali.dexlib2.iface.instruction.*;
public class OneOSAudit {
 static Map<String,ClassDef> read(File f)throws Exception{var map=new HashMap<String,ClassDef>();var x=DexFileFactory.loadDexContainer(f,Opcodes.forApi(35));for(var e:x.getDexEntryNames())for(var c:x.getEntry(e).getDexFile().getClasses())if(map.put(c.getType(),c)!=null)throw new Exception("Duplicate "+c);return map;}
 static String key(MethodReference x){return x.getName()+"("+String.join("",x.getParameterTypes())+")"+x.getReturnType();}
 static Set<String> members(ClassDef c){var out=new HashSet<String>();for(var x:c.getMethods())out.add(key(x));for(var f:c.getFields())out.add(f.getName()+":"+f.getType());return out;}
 static boolean find(Map<String,ClassDef> all,String t,Reference ref,Set<String> seen){
  if(!seen.add(t))return false;var c=all.get(t);if(c==null)return false;
  if(ref instanceof MethodReference){for(var m:c.getMethods())if(key(m).equals(key((MethodReference)ref)))return true;}
  if(ref instanceof FieldReference){var x=(FieldReference)ref;for(var f:c.getFields())if(f.getName().equals(x.getName())&&f.getType().equals(x.getType()))return true;}
  if(c.getSuperclass()!=null&&find(all,c.getSuperclass(),ref,seen))return true;for(String it:c.getInterfaces())if(find(all,it,ref,seen))return true;return false;
 }
 public static void main(String[] a)throws Exception{
  var old=new HashMap<String,ClassDef>();var patched=new HashMap<String,ClassDef>();
  for(String n:List.of("framework.jar","services.jar")){old.putAll(read(new File(a[0],n)));patched.putAll(read(new File(a[1],n)));}
  int total=0;for(var e:old.entrySet()){var d=patched.get(e.getKey());if(d==null)throw new Exception("Lost class "+e.getKey());var m=members(e.getValue());m.removeAll(members(d));if(!m.isEmpty())throw new Exception("Lost members "+e.getKey()+": "+m);total++;}
  System.out.println("Preserved "+total+" original class definitions and all original member signatures.");
  var missing=new TreeSet<String>();var changed=new TreeSet<String>();
  for(var e:patched.entrySet()){
    String t=e.getKey();if(!(t.startsWith("Landroid/net/NetworkPolicyManager")||t.startsWith("Landroid/net/INetworkPolicy")||t.equals("Lcom/android/server/net/NetworkPolicyManagerService;")))continue;
    for(var m:e.getValue().getMethods()){
      var impl=m.getImplementation();if(impl==null)continue;
      for(var ins:impl.getInstructions()){
       if(!(ins instanceof ReferenceInstruction))continue;var r=((ReferenceInstruction)ins).getReference();String c=null;if(r instanceof MethodReference)c=((MethodReference)r).getDefiningClass();if(r instanceof FieldReference)c=((FieldReference)r).getDefiningClass();
       if(c!=null&&patched.containsKey(c)&&!find(patched,c,r,new HashSet<>())){if(!old.containsKey(c)||find(old,c,r,new HashSet<>()))missing.add(t+" "+key(m)+" -> "+r);}
      }
    }
    if(!old.containsKey(t))changed.add(t);
  }
  System.out.println("New classes: "+changed);System.out.println("Newly unresolved internal method/field references: "+missing);if(!missing.isEmpty())throw new Exception("Reference audit failed");
 }
}
