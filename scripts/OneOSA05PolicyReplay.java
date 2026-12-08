/*
 * On-device and offline replay of exact, signed OneOS network-policy class
 * deltas. Never edits an input or mounts anything. The caller must verify the
 * stage and host ABI, supply a read-only stock framework and the exact
 * published guarded service jar, and keep outputs in a root-owned directory.
 */
import java.io.*;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import java.util.zip.*;
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.immutable.*;

public final class OneOSA05PolicyReplay {
    static final Opcodes OPS=Opcodes.forApi(35);
    static final String N="Landroid/net/NetworkPolicyManager", L="Landroid/net/INetworkPolicyListener", P="Landroid/net/INetworkPolicyManager";
    static final Set<String> FRAMEWORK=Set.of(N+";",N+"$AllowedTransportsCallback;",N+"$AllowedTransportsCallbackProxy;",
        N+"$$ExternalSyntheticLambda0;",N+"$$ExternalSyntheticLambda1;",N+"$Listener;",
        L+";",L+"$Default;",L+"$Stub;",L+"$Stub$Proxy;",P+";",P+"$Default;",P+"$Stub;",P+"$Stub$Proxy;");
    static final Set<String> SERVICE=Set.of("Lcom/android/server/net/NetworkPolicyManagerService;");
    static final Map<String,String> SERVICE_PINS=Map.of(
        "x9u-in-1105-sultra","f025a06d1c99809129ea56643825e3a002d159e7cc149843563b03908ee594ae",
        "nothing-a","0d53329ac46d74abead5644899d3d49dc9f6fc601720a3850ad1b9f5baad89e9",
        "pixelos","df9b943b9a5d2811fd1ae7486c8ab2c6fd55d2f35fa3ccb531179fd9bbb2bab6");
    static void need(boolean b,String m){if(!b)throw new IllegalStateException(m);}
    static String sha(File f)throws Exception{
        var md=MessageDigest.getInstance("SHA-256");
        try(var in=new FileInputStream(f)){byte[] a=new byte[256*1024];int n;while((n=in.read(a))!=-1)md.update(a,0,n);}
        var s=new StringBuilder();for(byte b:md.digest())s.append(String.format(Locale.ROOT,"%02x",b&255));return s.toString();
    }
    static void canonical(Collection<? extends ClassDef> classes,Opcodes ops,Path file)throws Exception{
        var sorted=new ArrayList<ClassDef>(classes);sorted.sort(Comparator.comparing(ClassDef::getType));
        DexFileFactory.writeDexFile(file.toString(),new ImmutableDexFile(ops,sorted));
    }
    static Map<String,ClassDef> definitions(File dex)throws Exception{
        var m=new TreeMap<String,ClassDef>();
        for(var c:DexFileFactory.loadDexFile(dex,OPS).getClasses())need(m.put(c.getType(),c)==null,"duplicate patch class");
        return m;
    }
    static final class Count extends FilterOutputStream {
        long pos;
        Count(OutputStream out){super(out);}
        public void write(int b)throws IOException{out.write(b);pos++;}
        public void write(byte[] b,int o,int n)throws IOException{out.write(b,o,n);pos+=n;}
    }
    static void put(ZipOutputStream out,Count count,String name,InputStream source,long size,long crc)throws Exception{
        var z=new ZipEntry(name);
        z.setTime(1230768000000L);z.setMethod(ZipEntry.STORED);z.setSize(size);z.setCompressedSize(size);z.setCrc(crc);
        // Match the 4-byte local-header alignment ART needs for direct DEX mmap.
        int pad=(int)((4-((count.pos+30+name.getBytes(java.nio.charset.StandardCharsets.UTF_8).length+4)%4))%4);
        var extra=new byte[4+pad];extra[0]=(byte)0x35;extra[1]=(byte)0xd9;extra[2]=(byte)pad;
        z.setExtra(extra);out.putNextEntry(z);source.transferTo(out);out.closeEntry();
    }
    static void putFile(ZipOutputStream out,Count count,String name,File f)throws Exception{
        var crc=new CRC32();try(var in=new FileInputStream(f)){byte[] b=new byte[256*1024];int n;while((n=in.read(b))!=-1)crc.update(b,0,n);}
        try(var in=new FileInputStream(f)){put(out,count,name,in,f.length(),crc.getValue());}
    }
    // Do not rely on java.util.zip implementations agreeing about extras.
    // Check actual local-header data offsets before returning to the switcher.
    static void checkAligned(File file,int count)throws Exception{
        try(var r=new RandomAccessFile(file,"r")){
            int n=0;
            while(true){
                long pos=r.getFilePointer();
                int sig=Integer.reverseBytes(r.readInt());
                if(sig==0x02014b50)break;
                need(sig==0x04034b50,"invalid local ZIP header");
                r.seek(pos+6);
                int flags=Short.reverseBytes(r.readShort())&65535;
                int method=Short.reverseBytes(r.readShort())&65535;
                need((flags&8)==0&&method==0,"unexpected ZIP representation");
                r.seek(pos+18);
                long size=Integer.toUnsignedLong(Integer.reverseBytes(r.readInt()));
                r.seek(pos+26);
                int name=Short.reverseBytes(r.readShort())&65535;
                int extra=Short.reverseBytes(r.readShort())&65535;
                long data=pos+30+name+extra;
                need(data%4==0&&data+size<=r.length(),"unaligned or truncated ZIP member");
                r.seek(data+size);n++;
            }
            need(n==count,"missing ZIP members");
        }
    }
    static void copyBundle(ZipFile z,String name,Path p)throws Exception{
        var e=z.getEntry(name);need(e!=null&&e.getSize()>0&&e.getSize()<2_000_000,"missing or invalid patch entry "+name);
        try(var in=z.getInputStream(e)){Files.copy(in,p);}
    }
    static void replay(File original,File base,File patch,Set<String> wanted,File output,Path work)throws Exception{
        need(!output.exists()&&original.isFile(),"missing input or output already exists");
        var changes=definitions(patch);need(changes.keySet().equals(wanted),"unexpected replacement family");
        var prior=definitions(base);
        var dex=DexFileFactory.loadDexContainer(original,OPS);
        var entries=dex.getDexEntryNames();
        need(!entries.isEmpty(),"no DEX inputs");
        var seen=new HashSet<String>();var targets=new ArrayList<ClassDef>();
        var touched=new HashSet<String>();
        for(String entry:entries){
            for(var c:dex.getEntry(entry).getDexFile().getClasses()){
                need(seen.add(c.getType()),"duplicate input class "+c.getType());
                if(wanted.contains(c.getType())){targets.add(c);touched.add(entry);}
            }
        }
        var found=new TreeSet<String>();for(var c:targets)found.add(c.getType());
        need(found.equals(prior.keySet()),"stock network-policy class set differs from reviewed input");
        var preimage=work.resolve("preimage.dex");canonical(targets,OPS,preimage);
        need(sha(preimage.toFile()).equals(sha(base)),"stock network-policy bodies differ from reviewed input");
        Files.delete(preimage);
        // Same implementation as offline generator for touched entries, but
        // stream unchanged entries and limit memory to one rewritten DEX.
        var done=new HashSet<String>();var next="classes"+(entries.size()+1)+".dex";
        try(var input=new ZipFile(original);var raw=Files.newOutputStream(output.toPath(),StandardOpenOption.CREATE_NEW);
            var count=new Count(new BufferedOutputStream(raw));var zip=new ZipOutputStream(count)){
            need(input.getEntry(next)==null,"noncontiguous DEX list");
            for(var e:Collections.list(input.entries())){
                String name=e.getName();
                need(done.add(name),"duplicate archive member");
                need(!name.matches("META-INF/.*\\.(SF|RSA|DSA|EC)"),"signed input JAR unsupported");
                if(touched.contains(name)){
                    var oldDex=dex.getEntry(name).getDexFile();var keep=new ArrayList<ClassDef>();
                    for(var c:oldDex.getClasses())if(!wanted.contains(c.getType()))keep.add(c);
                    var tmp=work.resolve("rebuilt.dex");canonical(keep,oldDex.getOpcodes(),tmp);
                    putFile(zip,count,name,tmp.toFile());Files.delete(tmp);
                }else try(var in=input.getInputStream(e)){put(zip,count,name,in,e.getSize(),e.getCrc());}
            }
            putFile(zip,count,next,patch);
        }
        checkAligned(output,done.size()+1);
        var actual=new HashSet<String>();var result=DexFileFactory.loadDexContainer(output,OPS);
        seen.addAll(wanted);
        for(var n:result.getDexEntryNames())for(var c:result.getEntry(n).getDexFile().getClasses())
            need(actual.add(c.getType()),"duplicate output class");
        need(seen.equals(actual),"unexpected output class set");
        System.out.println("A05 policy: "+original.getName()+" -> "+output.getName()+" "+sha(output));
    }
    public static void main(String[] a)throws Exception{
        need(a.length==5 || (a.length==6 && (a[5].equals("framework-only") || a[5].equals("image-framework-only"))),"bundle.jar set stock-framework.jar (or system.raw) guarded-services.jar new-directory [framework-only|image-framework-only]");
        String set=a[1];need(SERVICE_PINS.containsKey(set),"unsupported ROM set");
        var fw=new File(a[2]);var sv=new File(a[3]);var out=Path.of(a[4]);
        need(Files.isDirectory(out)&&!Files.isSymbolicLink(out),"output directory is not private");
        need(sha(sv).equals(SERVICE_PINS.get(set)),"guarded service hash mismatch");
        boolean fromImage=a.length==6 && a[5].equals("image-framework-only");
        Path stock=out.resolve("stock-framework.jar");
        if(fromImage){
            Files.writeString(out.resolve("replay.step"),"image-read\n");
            System.out.println("A05 policy: image-read ("+set+")");
            try(var image=new OneOSExt4Framework(fw)){image.extract(stock);}
            fw=stock.toFile();
            Files.writeString(out.resolve("stock.sha"),sha(fw)+"\n",StandardOpenOption.CREATE_NEW);
            Files.writeString(out.resolve("replay.step"),"runner\n");
            System.out.println("A05 policy: runner ("+set+")");
        }
        try(var bundle=new ZipFile(a[0])){
            for(String type:a.length==6?List.of("framework"):List.of("framework","services")){
                var b=out.resolve(type+".base.dex");var p=out.resolve(type+".patch.dex");
                copyBundle(bundle,"policy/"+set+"/"+type+".base.dex",b);
                copyBundle(bundle,"policy/"+set+"/"+type+".patch.dex",p);
                replay(type.equals("framework")?fw:sv,b.toFile(),p.toFile(),
                       type.equals("framework")?FRAMEWORK:SERVICE,out.resolve(type+".jar").toFile(),out);
                Files.delete(b);Files.delete(p);
            }
        }
        if(fromImage)Files.delete(stock);
        System.out.println("PASS: exact preimages verified; no unrelated class IDs removed. ART boot not tested.");
    }
}

