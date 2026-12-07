/*
 * Rebuild only the audited network-policy classes in a ROM's OWN stock
 * framework.jar. This intentionally does not carry One UI camera changes
 * from a published OneOS guarded framework into an AOSP-host session.
 * The services counterpart must still use the published guarded services.
 * Offline only. The actual stock bytes must be collected and reviewed first.
 */
import java.io.*;
import java.nio.file.*;
import java.util.*;
public final class A05StockFrameworkReplay {
 public static void main(String[] a)throws Exception {
  if(a.length!=6)throw new IllegalArgumentException(
      "stock-framework.jar framework.base.dex framework.patch.dex framework.classes.txt new-framework.jar zipalign");
  var stock=new File(a[0]);var base=new File(a[1]);var patch=new File(a[2]);
  var wanted=ReplayOriginOsBridge.lines(a[3]);var output=new File(a[4]);
  var original=OriginOsNetworkPolicyBridge.classes(stock);
  var before=ReplayOriginOsBridge.dexClasses(base);
  var changes=ReplayOriginOsBridge.dexClasses(patch);
  ReplayOriginOsBridge.need(wanted.equals(changes.keySet()),"patch class list differs");
  ReplayOriginOsBridge.need(wanted.stream().allMatch(n->n.startsWith("Landroid/net/NetworkPolicyManager")||
     n.startsWith("Landroid/net/INetworkPolicyManager")||n.startsWith("Landroid/net/INetworkPolicyListener")),
     "not a network-policy-only framework patch");
  var matches=new TreeSet<>(wanted);matches.retainAll(original.keySet());
  ReplayOriginOsBridge.need(matches.equals(before.keySet()),"stock guest and reviewed preimage have different class sets");
  // Check canonical bodies (not just names/signatures); refuse a different
  // donor revision or different OEM implementations.
  var actual=matches.stream().map(original::get).toList();
  ReplayOriginOsBridge.need(Arrays.equals(ReplayOriginOsBridge.dexBytes(actual,ReplayOriginOsBridge.OPS),
       Files.readAllBytes(base.toPath())),"stock network-policy classes diverge from reviewed preimage");
  HyperOsNetworkPolicyBridge.audit(original,changes);
  ReplayOriginOsBridge.replay(stock,patch,output,wanted,Set.of(),a[5]);
  OriginOsGuardAudit.verify(stock,output,wanted);
  System.out.println("PASS: reviewed stock network classes replaced; every unrelated stock class and resource, including camera, unchanged. ART/device test still needed.");
 }
}
