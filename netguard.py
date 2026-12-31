import ipaddress
import os
import platform
import socket
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

GREEN = "\033[92m"
CYAN = "\033[96m"
YELLOW = "\033[93m"
RED = "\033[91m"
RESET = "\033[0m"

FILE = "history.txt"
history = []
KNOWN = "known.txt"

PORTS = {
    21: ("FTP", True),
    22: ("SSH", False),
    23: ("Telnet", True),
    53: ("DNS", False),
    80: ("HTTP", False),
    443: ("HTTPS", False),
    7547: ("TR-069 (remote management)", True),
}


def load_history():
    if os.path.exists(FILE):
        with open(FILE) as f:
            for line in f:
                try:
                    history.append(float(line.strip()))
                except ValueError:
                    pass
    history[:] = history[-10:]


def save_history():
    with open(FILE, "w") as f:
        for value in history:
            f.write(f"{value}\n")


def title():
    print(CYAN + "\n============================")
    print("       NET GUARD V12")
    print("============================" + RESET)


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def is_home_ip(text):
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return False
    nets = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    return any(ip in ipaddress.ip_network(n) for n in nets)


def device_info():
    print("\n--- DEVICE INFO ---")
    print("System:", platform.system())
    print("Architecture:", platform.machine())
    print("Time:", datetime.now())


def internet_check():
    try:
        socket.gethostbyname("google.com")
        print(GREEN + "Internet DNS: AVAILABLE" + RESET)
    except OSError:
        print(RED + "Internet DNS: UNAVAILABLE" + RESET)


def network_info():
    ip = local_ip()
    if ip:
        print("Local IP:", ip)
    else:
        print(RED + "Network unavailable" + RESET)


def connection_test():
    try:
        ip = socket.gethostbyname("google.com")
        start = time.perf_counter()
        with socket.create_connection((ip, 443), timeout=5):
            ms = round((time.perf_counter() - start) * 1000, 2)
        history.append(ms)
        history[:] = history[-10:]
        save_history()
        print(GREEN + f"Response: {ms} ms" + RESET)
    except OSError:
        print(RED + "Connection failed" + RESET)


def show_history():
    print("\n--- TEST HISTORY ---")
    if not history:
        print("History is empty")
    for i, value in enumerate(history, 1):
        print(f"{i}. {value} ms")


def report():
    print("\n--- NETWORK REPORT ---")
    print("Total tests:", len(history))
    if history:
        print("Average:", round(sum(history) / len(history), 2), "ms")
        print("Fastest:", min(history), "ms")
        print("Slowest:", max(history), "ms")


def clear_history():
    answer = input(YELLOW + "Are you sure? (yes/no): " + RESET)
    if answer.strip().lower() == "yes":
        history.clear()
        save_history()
        print(GREEN + "History cleared!" + RESET)
    else:
        print("History kept.")


def real_ping():
    print("\nPinging 8.8.8.8 ...\n")
    try:
        subprocess.run(["ping", "-c", "5", "8.8.8.8"], timeout=20)
    except FileNotFoundError:
        print(RED + "ping not found. Run: pkg install inetutils" + RESET)
    except subprocess.TimeoutExpired:
        print(RED + "Ping timed out" + RESET)


def ping_host(ip):
    try:
        result = subprocess.run(
            ["ping", "-c", "1", "-W", "1", ip],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
        return ip if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def load_known():
    if not os.path.exists(KNOWN):
        return set()
    with open(KNOWN) as f:
        return {line.strip() for line in f if line.strip()}


def save_known(devices):
    with open(KNOWN, "w") as f:
        for ip in sorted(devices, key=ipaddress.ip_address):
            f.write(ip + "\n")


def check_new(found, me):
    known = load_known()
    new = [ip for ip in found if ip not in known and ip != me]
    if not new:
        print(GREEN + "No new devices." + RESET)
        return
    print(RED + "\nNEW devices: " + ", ".join(new) + RESET)
    answer = input("Are they all yours? Save as known (yes/no): ")
    if answer.strip().lower() == "yes":
        save_known(known | set(new))
        print(GREEN + "Saved." + RESET)


def find_devices():
    me = local_ip()
    if not me or not is_home_ip(me):
        print(RED + "Connect to your home Wi-Fi first (VPN off)." + RESET)
        return
    base = me.rsplit(".", 1)[0]
    print(f"\nScanning {base}.1 - {base}.254 ...")
    targets = [f"{base}.{i}" for i in range(1, 255)]
    with ThreadPoolExecutor(max_workers=10) as pool:
        found = [ip for ip in pool.map(ping_host, targets) if ip]
    for ip in found:
        mark = "  <- this phone" if ip == me else ""
        print(GREEN + ip + RESET + mark)
    print("Devices that answered:", len(found))
    print(YELLOW + "Some devices ignore ping. Check the modem page too." + RESET)
    check_new(found, me)


def check_router():
    me = local_ip()
    if not me or not is_home_ip(me):
        print(RED + "Connect to your home Wi-Fi first (VPN off)." + RESET)
        return
    guess = me.rsplit(".", 1)[0] + ".1"
    router = input(f"Your modem IP [{guess}]: ").strip() or guess
    if not is_home_ip(router):
        print(RED + "Only home network addresses are allowed." + RESET)
        return
    print("\n--- ROUTER PORT CHECK ---")
    open_count = 0
    for port, (name, risky) in PORTS.items():
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(1)
            if s.connect_ex((router, port)) == 0:
                open_count += 1
                color = RED if risky else GREEN
                note = "  WARNING: disable if not needed" if risky else ""
                print(color + f"{port} {name}: OPEN{note}" + RESET)
    if open_count == 0:
        print("No open ports found in this list.")


def is_online():
    for host in ("8.8.8.8", "1.1.1.1"):
        try:
            with socket.create_connection((host, 443), timeout=3):
                return True
        except OSError:
            pass
    return False


def log_outage(text):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {text}"
    print(line)
    with open("outages.txt", "a") as f:
        f.write(line + "\n")


def monitor():
    print("\nMonitoring... press Ctrl+C to stop.\n")
    last = None
    down_since = None
    try:
        while True:
            online = is_online()
            if online != last:
                if not online:
                    down_since = time.monotonic()
                    log_outage("DISCONNECTED")
                elif down_since is not None:
                    seconds = round(time.monotonic() - down_since)
                    log_outage(f"CONNECTED again (down about {seconds}s)")
                    down_since = None
                else:
                    log_outage("CONNECTED")
                last = online
            time.sleep(5)
    except KeyboardInterrupt:
        print("\nMonitor stopped. Log saved in outages.txt")


def speed_test():
    print("\nDownloading about 10 MB...")
    url = "https://speed.cloudflare.com/__down?bytes=10000000"
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        start = time.perf_counter()
        size = 0
        with urllib.request.urlopen(request, timeout=15) as response:
            while chunk := response.read(65536):
                size += len(chunk)
        seconds = time.perf_counter() - start
        mbps = size * 8 / seconds / 1_000_000
        print(GREEN + f"Download speed: {mbps:.2f} Mbps" + RESET)
        save_line(f"Speed: {mbps:.2f} Mbps")
    except OSError as error:
        print(RED + f"Speed test failed: {error}" + RESET)


def save_line(text):
    with open("report.txt", "a") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {text}\n")


def save_report():
    if not history:
        print("Run a connection test first (option 4).")
        return
    average = round(sum(history) / len(history), 2)
    save_line(f"Tests: {len(history)}  Average: {average} ms  "
              f"Fastest: {min(history)} ms  Slowest: {max(history)} ms")
    print(GREEN + "Saved in report.txt" + RESET)


ACTIONS = {
    "1": ("Device Information", device_info),
    "2": ("Internet Status", internet_check),
    "3": ("Local IP", network_info),
    "4": ("Connection Test", connection_test),
    "5": ("Test History", show_history),
    "6": ("Network Report", report),
    "7": ("Clear History", clear_history),
    "8": ("Real Ping", real_ping),
    "9": ("Find Devices", find_devices),
    "10": ("Router Port Check", check_router),
    "11": ("Outage Monitor", monitor),
    "12": ("Speed Test", speed_test),
    "13": ("Save Report", save_report),
}


def main():
    load_history()
    while True:
        title()
        for key, (name, _) in ACTIONS.items():
            print(f"{key}. {name}")
        print("0. Exit")

        choice = input(CYAN + "\nChoose an option: " + RESET).strip()
        if choice == "0":
            print(GREEN + "NET GUARD CLOSED!" + RESET)
            break
        if choice in ACTIONS:
            ACTIONS[choice][1]()
        else:
            print(RED + "Invalid option!" + RESET)
        input("\nPress Enter to continue...")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nBye!")
