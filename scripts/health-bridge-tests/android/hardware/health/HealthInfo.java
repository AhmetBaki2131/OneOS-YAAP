package android.hardware.health;
public class HealthInfo {
    public int batteryLevel, batteryVoltageMillivolts, batteryTemperatureTenthsCelsius, batteryCurrentMicroamps, batteryStatus, batteryHealth, batteryChargeCounterUah, batteryCapacityLevel;
    public int batteryCurrentAverageMicroamps, batteryCycleCount, batteryFullChargeUah, batteryFullChargeDesignCapacityUah, maxChargingCurrentMicroamps, maxChargingVoltageMicrovolts, chargingState, chargingPolicy;
    public DiskStats[] diskStats;
    public StorageInfo[] storageInfos;
    public BatteryHealthData batteryHealthData;
    public HingeInfo[] hingeInfos;
    public long batteryChargeTimeToFullNowSeconds;
    public String batteryTechnology;
    public boolean batteryPresent, chargerAcOnline, chargerUsbOnline, chargerWirelessOnline, chargerDockOnline;
}
