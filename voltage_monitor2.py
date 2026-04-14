#This code has no SMTP
#This code will not able to send an Email alert This is for normal/actual monitoring only!
from ina219 import INA219, DeviceRangeError
from time import sleep
import time

SHUNT_OHMS = 0.1
MAX_EXPECTED_AMPS = 2.0

ina = INA219(SHUNT_OHMS, MAX_EXPECTED_AMPS)
ina.configure(ina.RANGE_32V, ina.GAIN_8_320MV)

def display_header():
    print("=" * 65)
    print(f"{'Solar Battery Monitor':^65}")
    print(f"{'Raspberry Pi Zero W2':^65}")
    print("=" * 65)
    print(f"{'Time':<12}{'Voltage (V)':>12}{'Current (mA)':>14}{'Power (mW)':>12}{'Status':>12}")
    print("-" * 65)

def get_battery_status(voltage):
    if voltage >= 12.6:
        return "FULL"
    elif voltage >= 12.4:
        return "GOOD"
    elif voltage >= 12.0:
        return "OK"
    elif voltage >= 11.8:
        return "LOW"
    else:
        return "CRITICAL"

def read_sensor():
    try:
        voltage = ina.voltage()
        current = ina.current()
        power   = ina.power()
        return voltage, current, power
    except DeviceRangeError as e:
        print(f"  [!] Range error: {e} — try adjusting GAIN or SHUNT_OHMS")
        return None, None, None

display_header()

try:
    while True:
        voltage, current, power = read_sensor()
        timestamp = time.strftime("%H:%M:%S")

        if voltage is None:
            sleep(1)
            continue

        status = get_battery_status(voltage)
        print(f"{timestamp:<12}{voltage:>12.3f}{current:>14.2f}{power:>12.2f}{status:>12}")

        if status == "CRITICAL":
            print(f"  [!!!] CRITICAL: Battery at {voltage:.2f}V — charge immediately!")
        elif status == "LOW":
            print(f"  [!]  WARNING: Battery low at {voltage:.2f}V")

        sleep(1)

except KeyboardInterrupt:
    print("\n" + "=" * 65)
    print("Monitoring stopped.")
