import java.io.*;import java.nio.file.*;import java.util.*;
public final class OneUi95Extract {
 public static void main(String[] a)throws Exception {
  var map=OriginOsNetworkPolicyBridge.classes(new File(a[0]));
  var wanted=new TreeSet<>(Files.readAllLines(Path.of(a[1])));var out=new ArrayList<com.android.tools.smali.dexlib2.iface.ClassDef>();
  for(String name:wanted)if(map.containsKey(name))out.add(map.get(name));
  OneOSA05PolicyReplay.canonical(out,com.android.tools.smali.dexlib2.Opcodes.forDexVersion(39),Path.of(a[2]));
 }
}
