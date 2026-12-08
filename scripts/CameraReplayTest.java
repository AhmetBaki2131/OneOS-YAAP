import java.io.*;import java.nio.file.*;import java.util.*;
public class CameraReplayTest {
 public static void main(String[] a)throws Exception{
  Path delta=Path.of(a[1]);Path work=Path.of(a[2]);Files.createDirectories(work);
  var wanted=new TreeSet<>(Files.readAllLines(delta.resolve("camera.classes.txt")));
  var output=work.resolve("framework.jar").toFile();
  OneOSA05PolicyReplay.replay(new File(a[0]),delta.resolve("camera.base.dex").toFile(),delta.resolve("camera.patch.dex").toFile(),wanted,output,work);
  OriginOsGuardAudit.verify(new File(a[0]),output,wanted);
 }
}
