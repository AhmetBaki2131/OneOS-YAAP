/** Read-only replay for Samsung's DEX 041 container, using dexlib 3.0.10. */
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
public final class OneUi95PolicyReplay {
 static final Opcodes OPS=Opcodes.forDexVersion(39);
 static final String FW="06f7334e2c1e6cfe8ce2c215a4233656be4adace008c0b13b081f1ad519ea95e";
 static final String SV="5aa6f0b1ba34db2cffb8f2b6df824ac97d46ec07496eb06c0fd564b89ad94e7a";
 static final Set<String> SERVICE=Set.of("Lcom/android/server/net/NetworkPolicyManagerService;",
  "Lcom/android/server/net/OneOSA05SamsungPolicy;","Lcom/android/server/net/OneOSA05SamsungPolicy$Event;");
 static void need(boolean b,String m){if(!b)throw new IllegalStateException(m);}
 static void replayFramework(File original,File base,File patch,File output,Path work)throws Exception{
  need(OneOSA05PolicyReplay.sha(original).equals(FW),"unexpected stock One UI 9.5 framework");
  var wanted=OneOSA05PolicyReplay.FRAMEWORK;
  var replacement=OneOSA05PolicyReplay.definitions(patch);need(replacement.keySet().equals(wanted),"unexpected patch classes");
  var dex=DexFileFactory.loadDexContainer(original,OPS);var names=dex.getDexEntryNames();
  need(names.size()==7,"unexpected class container layout");
  var seen=new HashSet<String>();var prior=new ArrayList<ClassDef>();
  for(int i=0;i<names.size();i++){
   var name=names.get(i);need(name.equals("classes.dex/"+i),"not the audited DEX 041 layout");
   for(var c:dex.getEntry(name).getDexFile().getClasses()){
    need(seen.add(c.getType()),"duplicate input class");
    if(wanted.contains(c.getType()))prior.add(c);
   }
  }
  var baseClasses=OneOSA05PolicyReplay.definitions(base);
  var found=new TreeSet<String>();for(var c:prior)found.add(c.getType());
  need(found.equals(baseClasses.keySet()),"wrong preimage classes");
  Path pre=work.resolve("preimage.dex");
  OneOSA05PolicyReplay.canonical(prior,OPS,pre);
  need(OneOSA05PolicyReplay.sha(pre.toFile()).equals(OneOSA05PolicyReplay.sha(base)),"stock class preimage mismatch");
  Files.delete(pre);
  int count=0;
  try(var input=new ZipFile(original);var raw=Files.newOutputStream(output.toPath(),StandardOpenOption.CREATE_NEW);
      var pos=new OneOSA05PolicyReplay.Count(new BufferedOutputStream(raw));var zip=new ZipOutputStream(pos)){
    for(var e:Collections.list(input.entries())){
     String name=e.getName();if(name.equals("classes.dex"))continue;
     need(!name.matches("classes([0-9]+)?\\.dex")&&!name.matches("META-INF/.*\\.(SF|RSA|DSA|EC)"),"unexpected input entry");
     try(var in=input.getInputStream(e)){OneOSA05PolicyReplay.put(zip,pos,name,in,e.getSize(),e.getCrc());}count++;
    }
    for(int j=0;j<names.size();j++){
     var keep=new ArrayList<ClassDef>();
     for(var c:dex.getEntry(names.get(j)).getDexFile().getClasses())if(!wanted.contains(c.getType()))keep.add(c);
     Path tmp=work.resolve("rebuilt.dex");OneOSA05PolicyReplay.canonical(keep,OPS,tmp);
     OneOSA05PolicyReplay.putFile(zip,pos,j==0?"classes.dex":"classes"+(j+1)+".dex",tmp.toFile());Files.delete(tmp);count++;
    }
    OneOSA05PolicyReplay.putFile(zip,pos,"classes8.dex",patch);count++;
  }
  OneOSA05PolicyReplay.checkAligned(output,count);
  var actual=new HashSet<String>();var result=DexFileFactory.loadDexContainer(output,OPS);
  for(var n:result.getDexEntryNames())for(var c:result.getEntry(n).getDexFile().getClasses())need(actual.add(c.getType()),"duplicate output class");
  seen.addAll(wanted);need(seen.equals(actual),"class set changed");
  System.out.println("One UI 9.5 bridge: framework verified "+OneOSA05PolicyReplay.sha(output));
 }
 public static void main(String[] a)throws Exception{
  need(a.length==4||a.length==5,"usage: bundle.jar stock-framework.jar-or-system.raw guarded-services.jar output [image-framework-only]");
  var fw=new File(a[1]);var sv=new File(a[2]);Path out=Path.of(a[3]);
  need(Files.isDirectory(out)&&!Files.isSymbolicLink(out),"unsafe output dir");
  boolean image=a.length==5; boolean prebuilt=image&&a[4].equals("image-prebuilt");
  // The signed stage on YAAP can contain a host-specific installd rewrite.
  // Only the class preimage is pinned in that case: do not replace the transformed guard.
  if(!prebuilt)need(OneOSA05PolicyReplay.sha(sv).equals(SV),"guarded service mismatch");
  if(image){need(prebuilt||a[4].equals("image-framework-only"),"invalid mode");Path stock=out.resolve("stock-framework.jar");
    Files.writeString(out.resolve("replay.step"),"image-read\n");
    try(var r=new OneOSExt4Framework(fw)){r.extract(stock);}fw=stock.toFile();}
  need(OneOSA05PolicyReplay.sha(fw).equals(FW),"stock framework mismatch");
  Files.writeString(out.resolve("stock.sha"),FW+"\n",StandardOpenOption.CREATE_NEW);
  if(prebuilt){
    need(Files.isRegularFile(out.resolve("framework.jar")),"missing prebuilt framework");
    Files.delete(fw.toPath());
    Files.writeString(out.resolve("replay.step"),"runner\n");
    // Signed stage/guards verified by caller. The preimage check in replay()
    // verifies every network-policy body. All other stage-specific methods,
    // particularly com.android.server.pm.OneOSInstalldProxy, are preserved.
    try(var zip=new ZipFile(a[0])){
      var b=out.resolve("services.base.dex");var p=out.resolve("services.patch.dex");
      OneOSA05PolicyReplay.copyBundle(zip,"oneui95/services.base.dex",b);
      OneOSA05PolicyReplay.copyBundle(zip,"oneui95/services.patch.dex",p);
      OneOSA05PolicyReplay.replay(sv,b.toFile(),p.toFile(),SERVICE,out.resolve("services.jar").toFile(),out);
      Files.delete(b);Files.delete(p);
    }
    System.out.println("PASS: exact stock image and stage-specific guarded services replay; no image writes.");
    return;
  }
  Files.writeString(out.resolve("replay.step"),"runner\n");
  try(var zip=new ZipFile(a[0])){
    for(String type:image?List.of("framework"):List.of("framework","services")){
     var b=out.resolve(type+".base.dex");var p=out.resolve(type+".patch.dex");
     OneOSA05PolicyReplay.copyBundle(zip,"oneui95/"+type+".base.dex",b);
     OneOSA05PolicyReplay.copyBundle(zip,"oneui95/"+type+".patch.dex",p);
     if(type.equals("framework"))replayFramework(fw,b.toFile(),p.toFile(),out.resolve("framework.jar").toFile(),out);
     else OneOSA05PolicyReplay.replay(sv,b.toFile(),p.toFile(),SERVICE,out.resolve("services.jar").toFile(),out);
     Files.delete(b);Files.delete(p);
    }
  }
  if(image)Files.delete(fw.toPath());
  System.out.println("PASS: exact input and aligned replay. Device ART not tested.");
 }
}
