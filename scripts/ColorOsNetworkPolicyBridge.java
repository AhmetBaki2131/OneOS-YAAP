/*
 * Offline candidate for ColorOS 17 x9u-in-1105-sultra on the audited A05
 * Infinity-X host. Never substitute a Xiaomi services JAR. This produces
 * class-only patches for review, NOT a deployable camera/installd/vold overlay.
 */
import java.io.*;
import java.nio.file.*;
import java.util.*;
import com.android.tools.smali.dexlib2.iface.*;

public final class ColorOsNetworkPolicyBridge extends OriginOsNetworkPolicyBridge {
 public static void main(String[] a)throws Exception {
   need(a.length==4,"Usage: ColorOsNetworkPolicyBridge <host ABI dir> <guarded framework> <guarded services> <new output dir>");
   var host=Path.of(a[0]);var fw=new File(a[1]);var sv=new File(a[2]);var out=Path.of(a[3]);need(!Files.exists(out),"output exists");
   var hf=host.resolve("framework/framework.jar").toFile();var hs=host.resolve("framework/services.jar").toFile();
   checked(hf,HyperOsNetworkPolicyBridge.HOST_F);checked(hs,HyperOsNetworkPolicyBridge.HOST_S);
   checked(host.resolve("javalib/service-connectivity.jar").toFile(),HyperOsNetworkPolicyBridge.HOST_C);
   checked(fw,"5d77770303ce3ec78bf5c035abc83222ca9b57a3471a298eacd79f9baa1d49c9");
   checked(sv,"f025a06d1c99809129ea56643825e3a002d159e7cc149843563b03908ee594ae");
   var gf=classes(fw);var gs=classes(sv);
   need(classHash(require(gs,S)).equals("21265297590e60bb2fdb5221a253372c7263cd3ae2421e27e513f36575f70efa"),"unexpected ColorOS NetworkPolicyManagerService");
   // The network manager family and relevant helper classes match Xiaomi's
   // audited framework exactly. ColorOS has a distinct service with the same
   // reviewed initialization registers and low-level policy interfaces.
   var f=HyperOsNetworkPolicyBridge.hyperFramework(gf,classes(hf));var s=services(gs,classes(hs));
   var all=new HashMap<>(gf);all.putAll(gs);var changes=new HashMap<>(f);changes.putAll(s);
   HyperOsNetworkPolicyBridge.audit(all,changes);
   Files.createDirectories(out);
   for(var en:Map.of("framework",f,"services",s).entrySet()){
     var name=en.getKey();var patch=en.getValue();var names=new TreeSet<>(patch.keySet());
     Files.write(out.resolve(name+".classes.txt"),names);
     Files.write(out.resolve(name+".patch.dex"),ReplayOriginOsBridge.dexBytes(patch.values(),OPS));
     ReplayOriginOsBridge.extract(name.equals("framework")?fw:sv,names,out.resolve(name+".base.dex").toFile());
     System.out.println(name+": "+names.size()+" target classes; original signatures retained, no newly unresolved internal refs");
   }
 }
}
