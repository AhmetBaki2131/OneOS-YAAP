/*
 * Offline, exact-input network-policy candidates for Nothing OS and PixelOS.
 * These are not deployable A05 overlays: camera/installd/vold and stock
 * framework inputs still need separate verification. Never deploy a guessed
 * Binder table. Samsung's additional policy transactions need another design.
 */
import java.io.*;
import java.nio.file.*;
import java.util.*;
import com.android.tools.smali.dexlib2.iface.*;

public final class RemainingRomNetworkPolicyBridge extends OriginOsNetworkPolicyBridge {
 record Target(String framework,String services,String policyClass,int initReceiver) {}
 static final Map<String,Target> TARGETS=Map.of(
   "nothing-a",new Target("d53f75f1f9e28d8766964d3c6e5625ad94de120ee60dfdf9555d5745cadceffc",
       "0d53329ac46d74abead5644899d3d49dc9f6fc601720a3850ad1b9f5baad89e9",
       "7d125a58b8f316a0e2d3ce7169743620f8dc25aacd155f6545d68bc9f33a332b",1),
   "pixelos",new Target("60490985a8d1ff6cc7f9762613a07dc44e24777f0cd6322b30405cb9c13d65f5",
       "df9b943b9a5d2811fd1ae7486c8ab2c6fd55d2f35fa3ccb531179fd9bbb2bab6",
       "215372d1cbef90f2c10b2465d4990907e52ca51ff0da17e27b06e1726d130884",0)
 );
 public static void main(String[] a)throws Exception {
   need(a.length==5,"Usage: RemainingRomNetworkPolicyBridge <nothing-a|pixelos> <host ABI dir> <guarded fw> <guarded sv> <new output dir>");
   var target=TARGETS.get(a[0]);need(target!=null,"Unsupported ROM; inspect its own policy/Binder ABI");
   var host=Path.of(a[1]);var fw=new File(a[2]);var sv=new File(a[3]);var out=Path.of(a[4]);need(!Files.exists(out),"output exists");
   var hf=host.resolve("framework/framework.jar").toFile();var hs=host.resolve("framework/services.jar").toFile();
   checked(hf,HyperOsNetworkPolicyBridge.HOST_F);checked(hs,HyperOsNetworkPolicyBridge.HOST_S);
   checked(host.resolve("javalib/service-connectivity.jar").toFile(),HyperOsNetworkPolicyBridge.HOST_C);
   checked(fw,target.framework());checked(sv,target.services());
   var gf=classes(fw);var gs=classes(sv);
   need(classHash(require(gs,S)).equals(target.policyClass()),"unexpected guest policy class");
   var f=HyperOsNetworkPolicyBridge.hyperFramework(gf,classes(hf));
   var s=services(gs,classes(hs),target.initReceiver());
   var all=new HashMap<>(gf);all.putAll(gs);var changes=new HashMap<>(f);changes.putAll(s);
   HyperOsNetworkPolicyBridge.audit(all,changes);
   Files.createDirectories(out);
   for(var en:Map.of("framework",f,"services",s).entrySet()){
     var name=en.getKey();var patch=en.getValue();var names=new TreeSet<>(patch.keySet());
     Files.write(out.resolve(name+".classes.txt"),names);
     Files.write(out.resolve(name+".patch.dex"),ReplayOriginOsBridge.dexBytes(patch.values(),OPS));
     ReplayOriginOsBridge.extract(name.equals("framework")?fw:sv,names,out.resolve(name+".base.dex").toFile());
     System.out.println(a[0]+" "+name+": "+names.size()+" target classes; original signatures retained, no newly unresolved internal refs");
   }
 }
}
