import java.io.*;import java.nio.file.*;import java.util.*;
public class CameraReplayTest {
 public static void main(String[] a)throws Exception{
  if(a.length!=4)throw new IllegalArgumentException("framework.jar delta-directory output-directory camera-classes.txt");
  Path delta=Path.of(a[1]);Path work=Path.of(a[2]);
  // The class manifest is a checked-in input; only reconstructed DEX files live in delta.
  var wanted=new TreeSet<>(Files.readAllLines(Path.of(a[3])));
  if(wanted.size()!=2)throw new IllegalArgumentException("unexpected camera class manifest");
  Files.createDirectories(work);
  var output=work.resolve("framework.jar").toFile();
  OneOSA05PolicyReplay.replay(new File(a[0]),delta.resolve("camera.base.dex").toFile(),delta.resolve("camera.patch.dex").toFile(),wanted,output,work);
  OriginOsGuardAudit.verify(new File(a[0]),output,wanted);
 }
}
