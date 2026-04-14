from ina219 import INA219, DeviceRangeError
from time import sleep
import time
import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

# ─────────────────────────────────────────
#  CONFIGURATION — edit these values only
# ─────────────────────────────────────────

SHUNT_OHMS       = 0.1
MAX_EXPECTED_AMPS = 5.0
POLL_INTERVAL    = 1       # seconds between readings
LOG_FILE         = "/home/pi/voltage_log.txt"

# 24V battery thresholds
BATTERY_THRESHOLDS = {
    "FULL"    : 25.2,   # 100% charged
    "GOOD"    : 24.8,   # healthy
    "OK"      : 24.0,   # acceptable
    "LOW"     : 23.5,   # needs charging soon
    # below LOW = CRITICAL
}

# Email configuration
EMAIL_ENABLED    = True
SMTP_SERVER      = "smtp.gmail.com"
SMTP_PORT        = 587
EMAIL_SENDER     = "your_gmail@gmail.com"     # ← change this
EMAIL_PASSWORD   = "your_app_password"         # ← change this (use App Password)
EMAIL_RECIPIENT  = "Gmail_recipient.com"
EMAIL_COOLDOWN   = 300     # seconds between alert emails (avoid spam)

#Set up Gmail App Password
#Gmail blocks direct password login. You need an App Password:

#Go to myaccount.google.com
#Security → 2-Step Verification → enable it
#Security → App Passwords → create one named raspberry pi
#Copy the 16-character password into EMAIL_PASSWORD in the script

# ─────────────────────────────────────────
#  LOGGING SETUP
# ─────────────────────────────────────────

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

# ─────────────────────────────────────────
#  INA219 SETUP
# ─────────────────────────────────────────

ina = INA219(SHUNT_OHMS, MAX_EXPECTED_AMPS)
ina.configure(ina.RANGE_32V, ina.GAIN_AUTO)

# ─────────────────────────────────────────
#  STATE
# ─────────────────────────────────────────

last_email_time  = 0
last_status      = None
alert_count      = 0

# ─────────────────────────────────────────
#  FUNCTIONS
# ─────────────────────────────────────────

def display_header():
    print("=" * 70)
    print(f"{'24V Solar Battery Monitor':^70}")
    print(f"{'Raspberry Pi Zero W2 + INA219':^70}")
    print("=" * 70)
    print(f"{'Time':<12}{'Voltage (V)':>12}{'Current (mA)':>14}"
          f"{'Power (mW)':>12}{'Status':>12}{'Alert':>10}")
    print("-" * 70)


def get_battery_status(voltage):
    if voltage >= BATTERY_THRESHOLDS["FULL"]:
        return "FULL"
    elif voltage >= BATTERY_THRESHOLDS["GOOD"]:
        return "GOOD"
    elif voltage >= BATTERY_THRESHOLDS["OK"]:
        return "OK"
    elif voltage >= BATTERY_THRESHOLDS["LOW"]:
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
        logging.warning(f"Device range error: {e}")
        return None, None, None


def send_email_alert(voltage, current, power, alert_num):
    if not EMAIL_ENABLED:
        return False

    now = time.time()
    global last_email_time

    if (now - last_email_time) < EMAIL_COOLDOWN:
        remaining = int(EMAIL_COOLDOWN - (now - last_email_time))
        print(f"  [EMAIL] Cooldown active — next alert in {remaining}s")
        return False

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    subject = f"[CRITICAL ALERT #{alert_num}] 24V Battery Low — {voltage:.2f}V"

    body = f"""
SOLAR BATTERY CRITICAL ALERT
===============================
Device    : Raspberry Pi Zero W2
Location  : Solar Battery Monitor
Timestamp : {timestamp}
Alert #   : {alert_num}

BATTERY READINGS
────────────────
Voltage   : {voltage:.3f} V  ← CRITICAL (below {BATTERY_THRESHOLDS['LOW']}V)
Current   : {current:.2f} mA
Power     : {power:.2f} mW

STATUS    : CRITICAL — Immediate charging required!

THRESHOLD REFERENCE
────────────────────
Full      : ≥ {BATTERY_THRESHOLDS['FULL']}V
Good      : ≥ {BATTERY_THRESHOLDS['GOOD']}V
OK        : ≥ {BATTERY_THRESHOLDS['OK']}V
Low       : ≥ {BATTERY_THRESHOLDS['LOW']}V
Critical  : < {BATTERY_THRESHOLDS['LOW']}V  ← YOU ARE HERE

─────────────────────────────────────
This is an automated alert from your
IoT Solar Battery Monitoring System.
─────────────────────────────────────
"""

    try:
        msg = MIMEMultipart()
        msg["From"]    = EMAIL_SENDER
        msg["To"]      = EMAIL_RECIPIENT
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.ehlo()
            server.starttls()
            server.login(EMAIL_SENDER, EMAIL_PASSWORD)
            server.sendmail(EMAIL_SENDER, EMAIL_RECIPIENT, msg.as_string())

        last_email_time = time.time()
        logging.info(f"Alert email #{alert_num} sent to {EMAIL_RECIPIENT} — voltage: {voltage:.3f}V")
        return True

    except smtplib.SMTPAuthenticationError:
        print("  [EMAIL ERROR] Authentication failed — check EMAIL_SENDER and EMAIL_PASSWORD")
        logging.error("SMTP authentication failed")
        return False
    except smtplib.SMTPException as e:
        print(f"  [EMAIL ERROR] SMTP error: {e}")
        logging.error(f"SMTP error: {e}")
        return False
    except Exception as e:
        print(f"  [EMAIL ERROR] Unexpected error: {e}")
        logging.error(f"Email unexpected error: {e}")
        return False


# ─────────────────────────────────────────
#  MAIN LOOP
# ─────────────────────────────────────────

display_header()
logging.info("Solar battery monitor started")

try:
    while True:
        voltage, current, power = read_sensor()
        timestamp = time.strftime("%H:%M:%S")

        if voltage is None:
            print(f"{timestamp:<12}  [!] Sensor read error — check wiring")
            sleep(POLL_INTERVAL)
            continue

        status     = get_battery_status(voltage)
        alert_sent = ""

        # Log every reading to file
        logging.info(f"V={voltage:.3f} I={current:.2f}mA P={power:.2f}mW status={status}")

        # Send email on CRITICAL
        if status == "CRITICAL":
            alert_count += 1
            sent = send_email_alert(voltage, current, power, alert_count)
            alert_sent = "EMAIL SENT" if sent else "COOLDOWN"

        # Print to console
        print(f"{timestamp:<12}{voltage:>12.3f}{current:>14.2f}"
              f"{power:>12.2f}{status:>12}{alert_sent:>10}")

        # Extra console warnings
        if status == "CRITICAL":
            print(f"  [!!!] CRITICAL: Battery at {voltage:.2f}V — charge immediately!")
        elif status == "LOW":
            print(f"  [!]  WARNING: Battery low at {voltage:.2f}V")

        # Detect status change and log it
        if status != last_status:
            logging.warning(f"Status changed: {last_status} → {status} at {voltage:.3f}V")
            last_status = status

        sleep(POLL_INTERVAL)

except KeyboardInterrupt:
    print("\n" + "=" * 70)
    print("Monitoring stopped.")
    logging.info("Monitor stopped by user")
