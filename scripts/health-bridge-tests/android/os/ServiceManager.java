package android.os;
public class ServiceManager { public static IBinder current; public static IBinder checkService(String name) { if (!name.equals("android.hardware.health.IHealth/default")) throw new AssertionError(name); return current; } }
