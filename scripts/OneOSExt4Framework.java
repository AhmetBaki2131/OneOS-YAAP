/*
 * Read exactly /system/framework/framework.jar from a verified raw ext4 image.
 * No mount, loop device, write to the image, symlink or guest code execution.
 * Only the ext4 extent layout used by Android system images is supported;
 * unsupported layouts fail closed before the host is stopped.
 */
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

public final class OneOSExt4Framework implements Closeable {
    private final RandomAccessFile image;
    private final long imageSize, blocks, inodes, blocksPerGroup, inodesPerGroup, firstData;
    private final int blockSize, inodeSize, descSize;
    private static final long MAX_JAR=256L*1024*1024, MAX_DIR=64L*1024*1024;
    private static void require(boolean ok,String why)throws IOException {
        if(!ok)throw new IOException("ext4 framework: "+why);
    }
    private static int u16(byte[] b,int p){return (b[p]&255)|((b[p+1]&255)<<8);}
    private static long u32(byte[] b,int p){return (long)u16(b,p)|((long)u16(b,p+2)<<16);}
    private static long u48(long lo,int hi){return lo|((long)hi<<32);}
    private byte[] read(long off,int n)throws IOException {
        require(off>=0 && n>=0 && off<=imageSize-n,"read outside image");
        byte[] b=new byte[n];image.seek(off);image.readFully(b);return b;
    }
    private long blockOffset(long block)throws IOException {
        require(block>=firstData && block<blocks,"invalid physical block");
        return block*blockSize;
    }
    OneOSExt4Framework(File src)throws IOException {
        image=new RandomAccessFile(src,"r");
        try {
            imageSize=image.length();
            byte[] s=read(1024,1024);
            require(u16(s,56)==0xef53,"not a raw ext4 filesystem");
            long log=u32(s,24);
            require(log<=6,"unsupported block size");
            blockSize=1024<<(int)log;
            firstData=u32(s,20);
            require(firstData==(blockSize==1024?1:0),"unexpected first data block");
            long incompat=u32(s,96), ro=u32(s,100);
            // FILETYPE, RECOVER, EXTENTS, 64BIT, FLEX_BG, CSUM_SEED, LARGEDIR.
            require((incompat & ~0x62c6L)==0 && (incompat&0x42)==0x42,"unsupported ext4 features");
            require((ro&0x200)==0,"bigalloc is unsupported");
            boolean bit64=(incompat&0x80)!=0;
            blocks=u32(s,4)|(bit64?u32(s,336)<<32:0);
            inodes=u32(s,0); blocksPerGroup=u32(s,32);inodesPerGroup=u32(s,40);
            inodeSize=u16(s,88);descSize=bit64?u16(s,254):32;
            require(blocks>firstData && blocks<=imageSize/blockSize && inodes>=2 &&
                blocksPerGroup>0 && inodesPerGroup>0 && inodeSize>=128 && inodeSize<=blockSize &&
                (inodeSize&(inodeSize-1))==0 && descSize>=32 && descSize<=blockSize &&
                (!bit64 || descSize>=64) && blockSize%descSize==0,"invalid geometry");
        } catch(IOException|RuntimeException e){image.close();throw e;}
    }
    private byte[] inode(long ino)throws IOException {
        require(ino>=1 && ino<=inodes,"invalid inode");
        long group=(ino-1)/inodesPerGroup;
        require(group<1+(blocks-firstData-1)/blocksPerGroup,"invalid inode group");
        long desc=(firstData+1)*blockSize+group*descSize;
        byte[] g=read(desc,descSize);
        long table=u32(g,8)|(descSize>=64?u32(g,40)<<32:0);
        long off=blockOffset(table)+((ino-1)%inodesPerGroup)*inodeSize;
        byte[] b=read(off,inodeSize);
        require(u16(b,26)>0 && (u32(b,32)&0x80000)!=0 &&
            (u32(b,32)&0x10000800L)==0,"unsupported inode or inline/encrypted data");
        return b;
    }
    private long size(byte[] inode)throws IOException {
        long n=u32(inode,4)|(u32(inode,108)<<32);
        require(n>0 && n<=MAX_JAR,"file size outside supported range");
        return n;
    }
    private static final class Extent {
        final long logical, physical, count;
        Extent(long l,long p,long c){logical=l;physical=p;count=c;}
    }
    private void extents(byte[] b,int off,int len,int expected,TreeMap<Long,Extent> map,Set<Long> visited)throws IOException {
        require(len>=12 && u16(b,off)==0xf30a,"missing extent header");
        int n=u16(b,off+2),max=u16(b,off+4),depth=u16(b,off+6);
        require(n<=max && max<=(len-12)/12 && depth<=5 && (expected<0||depth==expected),"invalid extent tree");
        long prev=-1;
        for(int i=0;i<n;i++){
            int p=off+12+i*12;long logical=u32(b,p);
            require(logical>prev,"unordered extents");prev=logical;
            if(depth==0){
                int count=u16(b,p+4);
                long phys=u48(u32(b,p+8),u16(b,p+6));
                require(count>0 && count<=32768 && phys>=firstData && phys<blocks && count<=blocks-phys,"unwritten or invalid extent");
                require(map.size()<65536 && map.put(logical,new Extent(logical,phys,count))==null,"duplicate or excessive extents");
            }else{
                long child=u48(u32(b,p+4),u16(b,p+8));
                require(visited.size()<65536 && visited.add(child),"cyclic or excessive extent tree");
                extents(read(blockOffset(child),blockSize),0,blockSize,depth-1,map,visited);
            }
        }
    }
    private TreeMap<Long,Extent> map(byte[] b,long size)throws IOException {
        TreeMap<Long,Extent> m=new TreeMap<>();
        extents(b,40,60,-1,m,new HashSet<>());
        long next=0;
        for(Extent e:m.values()){
            require(e.logical==next,"sparse or overlapping file");
            next+=e.count;
        }
        require(next>=(size+blockSize-1)/blockSize,"incomplete file extents");
        return m;
    }
    private byte[] logical(TreeMap<Long,Extent> m,long b)throws IOException {
        Map.Entry<Long,Extent> entry=m.floorEntry(b);
        require(entry!=null,"missing logical block");
        Extent e=entry.getValue();
        require(b-e.logical<e.count,"missing extent");
        return read(blockOffset(e.physical+b-e.logical),blockSize);
    }
    private long find(long parent,String name)throws IOException {
        byte[] dir=inode(parent);
        require((u16(dir,0)&0xf000)==0x4000,"path component is not a directory");
        long bytes=size(dir);
        require(bytes<=MAX_DIR && bytes%blockSize==0,"invalid directory size");
        TreeMap<Long,Extent> m=map(dir,bytes);
        byte[] wanted=name.getBytes(StandardCharsets.US_ASCII);long found=0;
        for(long i=0;i<bytes/blockSize;i++){
            byte[] b=logical(m,i);
            for(int p=0;p<blockSize;){
                require(blockSize-p>=8,"truncated directory entry");
                long child=u32(b,p);int rec=u16(b,p+4),len=b[p+6]&255;
                if(blockSize==65536 && (rec==0||rec==65535))rec=65536;
                require(rec>=8 && rec%4==0 && rec<=blockSize-p && len<=rec-8,"invalid directory entry");
                if(child!=0 && len==wanted.length){
                    boolean same=true;
                    for(int j=0;j<len;j++)if(b[p+8+j]!=wanted[j]){same=false;break;}
                    if(same){require(found==0,"duplicate path component");found=child;}
                }
                p+=rec;
            }
        }
        require(found>0,"missing path component "+name);return found;
    }
    void extract(Path output)throws IOException {
        long ino=find(find(find(2,"system"),"framework"),"framework.jar");
        byte[] b=inode(ino);
        require((u16(b,0)&0xf000)==0x8000,"framework is not a regular file");
        long bytes=size(b);TreeMap<Long,Extent> m=map(b,bytes);
        // Write only a new file in the already private root-owned work dir.
        try(OutputStream out=new BufferedOutputStream(Files.newOutputStream(output,StandardOpenOption.CREATE_NEW))){
            for(long i=0;i<(bytes+blockSize-1)/blockSize;i++)
                out.write(logical(m,i),0,(int)Math.min(blockSize,bytes-i*blockSize));
        }
    }
    @Override public void close()throws IOException{image.close();}
    public static void main(String[] a)throws IOException{
        require(a.length==2,"expected raw image and new output");
        try(OneOSExt4Framework r=new OneOSExt4Framework(new File(a[0]))){r.extract(Path.of(a[1]));}
    }
}
