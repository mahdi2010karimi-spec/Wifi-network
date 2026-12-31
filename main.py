import os
import re
import subprocess
import time
import urllib.request

import flet as ft

import netguard as ng

os.chdir(os.getenv("FLET_APP_STORAGE_DATA", "."))

BG, CARD, DIM, BLUE = "#0B0424", "#1B1440", "#9A93C4", "#2F5BFF"
CYAN, GREEN, PINK, GOLD, VIOLET = "#22D3EE", "#34F5A1", "#FF4D8D", "#FFC24B", "#A78BFA"
I = ft.Icons


def glow(color, strength=0.25):
    return ft.BoxShadow(blur_radius=18, color=ft.Colors.with_opacity(strength, color))


def main(page: ft.Page):
    page.title = "WiFi Sentry"
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = ft.Theme(color_scheme_seed=CYAN)
    page.bgcolor = BG
    page.padding = 14

    body = ft.Column(expand=True, spacing=14, scroll=ft.ScrollMode.AUTO)
    ui = {"log": None, "monitor": 0}
    new_devices = set()
    router = ft.TextField(label="Router IP (empty = auto)", border_radius=14)

    def out(*args, **kwargs):
        raw = " ".join(str(a) for a in args)
        color = PINK if ng.RED in raw else GOLD if ng.YELLOW in raw else GREEN
        text = re.sub(r"\x1b\[[0-9;]*m", "", raw)
        speed = re.search(r"Download speed: ([\d.]+)", text)
        if speed and ui.get("gauge"):
            ring, number = ui["gauge"]
            number.value = speed.group(1)
            ring.value = min(float(speed.group(1)) / 100, 1)
        if ui["log"] is not None:
            ui["log"].controls.append(ft.Text(text, color=color, size=13,
                                              font_family="monospace", selectable=True))
            page.update()

    ng.print = out
    ng.input = lambda prompt="": (router.value or "") if "modem" in prompt else "no"

    original_check_new = ng.check_new

    def check_new(found, me):
        new_devices.clear()
        new_devices.update(set(found) - ng.load_known() - {me})
        original_check_new(found, me)

    ng.check_new = check_new

    def show_speed(mbps):
        if ui.get("gauge"):
            ring, number = ui["gauge"]
            number.value = f"{mbps:.1f}"
            ring.value = min(mbps / 100, 1)
            page.update()

    def speed_test():
        out("Downloading about 10 MB...")
        request = urllib.request.Request(
            "https://speed.cloudflare.com/__down?bytes=10000000",
            headers={"User-Agent": "Mozilla/5.0"})
        show_speed(0)
        start = last = time.perf_counter()
        size = last_size = 0
        with urllib.request.urlopen(request, timeout=15) as response:
            while chunk := response.read(16384):
                size += len(chunk)
                now = time.perf_counter()
                if now - last >= 0.2:
                    show_speed((size - last_size) * 8 / (now - last) / 1_000_000)
                    last, last_size = now, size
        mbps = size * 8 / (time.perf_counter() - start) / 1_000_000
        show_speed(mbps)
        ui["speed"] = f"{mbps:.0f}"
        out(f"Download speed: {mbps:.2f} Mbps")
        ng.save_line(f"Speed: {mbps:.2f} Mbps")

    def ping():
        out("Pinging 8.8.8.8 ...")
        result = subprocess.run(["ping", "-c", "5", "8.8.8.8"],
                                capture_output=True, text=True, timeout=20)
        out(result.stdout or result.stderr)

    def prop(name):
        try:
            return subprocess.run(["getprop", name], capture_output=True,
                                  text=True, timeout=5).stdout.strip() or "Unknown"
        except (OSError, subprocess.SubprocessError):
            return "Unknown"

    def row(icon, label, value):
        return ft.Container(
            bgcolor="#0B1A14", border_radius=14, padding=12,
            border=ft.Border.all(1, "#16402C"),
            content=ft.Row(spacing=14, controls=[
                ft.Icon(icon, color=DIM, size=22),
                ft.Column(spacing=0, expand=True, controls=[
                    ft.Text(label, size=11, color=DIM),
                    ft.Text(value, size=15, selectable=True)])]))

    def heading(text):
        return ft.Text(text, size=13, weight=ft.FontWeight.BOLD, color=GREEN)

    def show_device_info():
        ui["log"], ui["gauge"] = None, None
        ui["monitor"] += 1
        ip = ng.local_ip()
        internet = ft.Text("Checking...", color=GOLD, size=12)
        status = ft.Container(
            border_radius=18, padding=18, bgcolor="#0B1F17", shadow=glow(GREEN, 0.25),
            border=ft.Border.all(1, GREEN),
            content=ft.Row(spacing=16, controls=[
                ft.Icon(I.WIFI, size=46, color=GREEN),
                ft.Column(spacing=0, controls=[
                    ft.Text("STATUS", size=11, color=DIM),
                    ft.Text("Connected" if ip else "Not connected", size=20,
                            weight=ft.FontWeight.BOLD),
                    ft.Text(ip or "--", color=CYAN, selectable=True),
                    internet])]))
        guess = ip.rsplit(".", 1)[0] + ".1" if ip else "--"
        body.controls = [
            ft.Row([ft.IconButton(I.ARROW_BACK, icon_color=GREEN,
                                  on_click=lambda e: show_home()),
                    ft.Text("Device Info", size=22, color=GREEN,
                            weight=ft.FontWeight.BOLD)]),
            status,
            heading("DEVICE DETAILS"),
            row(I.PHONE_ANDROID, "Model",
                f"{prop('ro.product.manufacturer')} {prop('ro.product.model')}"),
            row(I.ANDROID, "OS Version",
                f"Android {prop('ro.build.version.release')}"),
            row(I.MEMORY, "Processor", prop("ro.product.cpu.abi")),
            heading("NETWORK DETAILS"),
            row(I.LAN, "Local IP", ip or "--"),
            row(I.ROUTER, "Router IP (guess)", guess)]
        page.update()

        def check():
            online = ng.is_online()
            internet.value = "Internet OK" if online else "No internet"
            internet.color = GREEN if online else PINK
            page.update()

        page.run_thread(check)

    def open_section(title, about, icon, color, job, kind):
        if title == "Device Info":
            show_device_info()
            return
        log = ft.ListView(height=330, auto_scroll=True, spacing=3)
        ui["log"] = log
        busy = ft.ProgressBar(visible=False, color=color)
        back = ft.IconButton(I.ARROW_BACK, icon_color=color,
                             on_click=lambda e: show_home())
        start = ft.Button("Run again" if kind == "auto" else "Start", icon=I.PLAY_ARROW,
                          color=BG, bgcolor=color, height=48)
        save = ft.Button("These are all mine - save", icon=I.VERIFIED, visible=False)

        def work():
            ui["working"] = True
            busy.visible, start.disabled, back.disabled = True, True, True
            save.visible = False
            log.controls.clear()
            new_devices.clear()
            page.update()
            try:
                job()
            except Exception as error:
                out(f"{ng.RED}Error: {error}")
            busy.visible, start.disabled, back.disabled = False, False, False
            ui["working"] = False
            save.visible = bool(new_devices)
            page.update()

        def save_devices(e):
            ng.save_known(ng.load_known() | new_devices)
            save.visible = False
            out("Saved.")

        def clear(e):
            ng.history.clear()
            ng.save_history()
            page.pop_dialog()
            log.controls.clear()
            out("History cleared!")

        def ask_clear(e):
            page.show_dialog(ft.AlertDialog(
                title=ft.Text("Clear history?"),
                actions=[ft.TextButton("No", on_click=lambda e: page.pop_dialog()),
                         ft.TextButton("Yes, clear", on_click=clear)]))

        def toggle_monitor(e):
            ui["monitor"] += 1
            me = ui["monitor"]

            def watch():
                last = None
                out("Monitoring... keep this screen open.")
                while ui["monitor"] == me:
                    online = ng.is_online()
                    if ui["monitor"] == me and online != last:
                        ng.log_outage("CONNECTED" if online else "DISCONNECTED")
                        last = online
                    time.sleep(5)

            if e.control.value:
                page.run_thread(watch)

        start.on_click = lambda e: page.run_thread(work)
        save.on_click = save_devices

        controls = [
            ft.Row([back, ft.Text(title, size=22, weight=ft.FontWeight.BOLD)]),
            ft.Container(
                padding=18, border_radius=22, bgcolor=CARD, shadow=glow(color, 0.3),
                content=ft.Row(spacing=14, controls=[
                    ft.Icon(icon, size=46, color=color),
                    ft.Text(about, color=DIM, expand=True)])),
        ]
        if kind == "router":
            controls.append(router)
        if kind == "monitor":
            controls.append(ft.Switch(label="Monitor internet", active_color=color,
                                      on_change=toggle_monitor))
        else:
            controls.append(start)
        if title == "Speed Test":
            ring = ft.ProgressRing(width=230, height=230, stroke_width=16, value=0,
                                   color=CYAN, bgcolor=CARD)
            number = ft.Text("0", size=50, weight=ft.FontWeight.W_900)
            ui["gauge"] = (ring, number)
            controls.append(ft.Row(alignment=ft.MainAxisAlignment.CENTER, controls=[
                ft.Stack(width=230, height=230, alignment=ft.Alignment(0, 0), controls=[
                    ring,
                    ft.Column(tight=True, spacing=0,
                              horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                              controls=[ft.Text("Download", color=CYAN), number,
                                        ft.Text("Mbps", color=DIM)])])]))
        controls += [busy, ft.Container(
            content=log, bgcolor="#02040A", border_radius=18, padding=12,
            border=ft.Border.all(1, ft.Colors.with_opacity(0.4, color))), save]
        if kind == "history":
            controls.append(ft.TextButton("Clear history", icon=I.DELETE,
                                          on_click=ask_clear))
        body.controls = controls
        page.update()
        if kind in ("auto", "history"):
            page.run_thread(work)

    def history():
        ng.show_history()
        ng.report()

    sections = [
        ("Devices", "Find devices on your Wi-Fi", I.RADAR, CYAN, ng.find_devices, "manual"),
        ("Router Check", "Look for open ports on your router", I.ROUTER, PINK, ng.check_router, "router"),
        ("Speed Test", "Downloads about 10 MB", I.SPEED, GOLD, speed_test, "manual"),
        ("Connection", "Measure response time", I.BOLT, GREEN, ng.connection_test, "auto"),
        ("Ping", "Ping 8.8.8.8 five times", I.SENSORS, VIOLET, ping, "auto"),
        ("Internet", "Check DNS status", I.PUBLIC, CYAN, ng.internet_check, "auto"),
        ("My IP", "Your local address", I.LAN, GREEN, ng.network_info, "auto"),
        ("Device Info", "Phone and network details", I.PHONE_ANDROID, VIOLET, ng.device_info, "auto"),
        ("History", "Past tests and report", I.HISTORY, GOLD, history, "history"),
        ("Save Report", "Save results to a file", I.SAVE, CYAN, ng.save_report, "manual"),
        ("Outage Monitor", "Log internet disconnects", I.MONITOR_HEART, PINK, None, "monitor"),
    ]

    def full_scan():
        for step in (ng.network_info, ng.internet_check, ng.connection_test,
                     ng.find_devices, ng.check_router):
            step()

    scan = ("Security Scan", "Network, devices and router check", I.MANAGE_SEARCH,
            BLUE, full_scan, "manual")

    def tile(section):
        title, about, icon, color = section[:4]
        return ft.Container(
            col=6, height=132, border_radius=24, bgcolor=CARD, ink=True, padding=16,
            on_click=lambda e: open_section(*section),
            content=ft.Column(spacing=8, controls=[
                ft.Container(width=46, height=46, border_radius=14, bgcolor=color,
                             alignment=ft.Alignment(0, 0),
                             content=ft.Icon(icon, color=BG, size=28)),
                ft.Text(title, size=15, weight=ft.FontWeight.BOLD),
                ft.Text(about, size=11, color=DIM, max_lines=2)]))

    def card(section, height, note=None, expand=True):
        title, about, icon, color = section[:4]
        items = [ft.Container(width=40, height=40, border_radius=12, bgcolor=color,
                              alignment=ft.Alignment(0, 0),
                              content=ft.Icon(icon, color=BG, size=24))]
        if note:
            items.append(ft.Text(title, size=15, weight=ft.FontWeight.BOLD))
            items.append(ft.Text(note, size=11, color=DIM))
        else:
            items.append(ft.Container(expand=True))
            items.append(ft.Text(title, size=14, weight=ft.FontWeight.BOLD))
        return ft.Container(height=height, expand=expand, bgcolor=CARD,
                            border_radius=20, padding=14, ink=True,
                            on_click=lambda e: open_section(*section),
                            content=ft.Column(spacing=6, controls=items))

    def column(*items):
        return ft.Column(expand=True, spacing=12, controls=list(items),
                         horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def show_tools():
        ui["log"], ui["gauge"] = None, None
        ui["monitor"] += 1
        status = ft.Container(
            border_radius=22, padding=18, bgcolor=CARD,
            border=ft.Border.all(1, "#3A2F78"),
            content=ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
                ft.Column(spacing=2, controls=[
                    ft.Text("Current Wi-Fi", size=12, color=DIM),
                    ft.Text(f"{ng.local_ip() or 'Not connected'}", size=19,
                            weight=ft.FontWeight.BOLD),
                    ft.Text("WiFi Sentry", size=12, color=CYAN)]),
                ft.Column(spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                          controls=[
                    ft.Text(ui.get("speed", "--"), size=34, weight=ft.FontWeight.W_900),
                    ft.Text("Mbps", size=11, color=DIM)])]))
        bento = ft.Row(spacing=12, vertical_alignment=ft.CrossAxisAlignment.START, controls=[
            column(card(sections[1], 232, "Check your router for open ports "
                        "that could let intruders in.", expand=False)),
            column(card(sections[2], 110, expand=False),
                   card(sections[0], 110, expand=False))])
        row = ft.Row(spacing=12, controls=[card(sections[10], 110),
                                           card(sections[4], 110)])
        hero = ft.Container(
            border_radius=22, padding=18, bgcolor=BLUE, shadow=glow(BLUE, 0.5),
            ink=True, on_click=lambda e: open_section(*scan),
            content=ft.Column(spacing=14,
                              horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                              controls=[
                ft.Row(spacing=14, controls=[
                    ft.Icon(I.MANAGE_SEARCH, size=48, color=ft.Colors.WHITE),
                    ft.Text("Comprehensive\nsecurity scan", size=18,
                            weight=ft.FontWeight.BOLD)]),
                ft.Container(bgcolor="#1E45D8", border_radius=12, height=40,
                             alignment=ft.Alignment(0, 0),
                             content=ft.Text("Start now", weight=ft.FontWeight.BOLD))]))
        more = ft.ResponsiveRow(spacing=12, run_spacing=12, controls=[
            tile(sections[i]) for i in (3, 5, 6, 7, 8, 9)])
        body.controls = [status, bento, row, hero,
                         ft.Text("More tools", size=16, weight=ft.FontWeight.BOLD), more]
        page.update()

    def pill(label, icon, color, section):
        return ft.Container(
            expand=True, height=64, border_radius=18, bgcolor="#1A1668", ink=True,
            border=ft.Border.all(1, "#3D37A8"),
            on_click=lambda e: open_section(*section),
            content=ft.Row(alignment=ft.MainAxisAlignment.CENTER, controls=[
                ft.Icon(icon, color=color, size=28),
                ft.Text(label, weight=ft.FontWeight.BOLD)]))

    def info(icon, text):
        return ft.Row(spacing=6, tight=True, controls=[
            ft.Icon(icon, size=14, color=CYAN), ft.Text(text, size=12)])

    def show_home():
        ui["log"], ui["gauge"] = None, None
        ui["monitor"] += 1
        ip = ng.local_ip()
        speed = ui.get("speed", "--")
        status = ft.Container(
            border_radius=20, padding=16, bgcolor="#1D1663", ink=True,
            on_click=lambda e: open_section(*sections[7]),
            content=ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
                ft.Column(spacing=8, controls=[
                    info(I.VERIFIED_USER, "Connected" if ip else "Not connected"),
                    ft.Text(ip or "--", size=12, color=DIM)]),
                ft.Column(spacing=8, controls=[
                    info(I.DOWNLOAD, f"{speed} Mbps"),
                    info(I.HOME, "Home Wi-Fi")])]))
        power = ft.Container(
            width=190, height=190, border_radius=95, ink=True, padding=12,
            shadow=ft.BoxShadow(blur_radius=45, color=ft.Colors.with_opacity(0.6, CYAN)),
            gradient=ft.LinearGradient(colors=[CYAN, "#7C3AED"],
                                       begin=ft.Alignment(-1, -1),
                                       end=ft.Alignment(1, 1)),
            on_click=lambda e: open_section(*scan),
            content=ft.Container(
                border_radius=90, bgcolor="#1B1570", alignment=ft.Alignment(0, 0),
                content=ft.Icon(I.POWER_SETTINGS_NEW, size=78, color=ft.Colors.WHITE)))
        speed_button = ft.Container(
            width=68, height=68, border_radius=22, bgcolor=CYAN, ink=True,
            alignment=ft.Alignment(0, 0), shadow=glow(CYAN, 0.6),
            on_click=lambda e: open_section(*sections[2]),
            content=ft.Icon(I.SPEED, size=38, color=ft.Colors.WHITE))
        space = ft.Container(
            border_radius=30, padding=18,
            gradient=ft.LinearGradient(colors=["#2B1785", "#170B52", "#0B0424"],
                                       begin=ft.Alignment(0, -1),
                                       end=ft.Alignment(0, 1)),
            content=ft.Column(
                spacing=18, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(spacing=10, alignment=ft.MainAxisAlignment.CENTER, controls=[
                        ft.Icon(I.PUBLIC, size=46, color=VIOLET),
                        ft.Column(spacing=0, controls=[
                            ft.Text("WiFi Sentry", size=26, weight=ft.FontWeight.W_900),
                            ft.Text("Network Master", color=DIM)])]),
                    status,
                    ft.Text("Scan nearby", weight=ft.FontWeight.BOLD),
                    power,
                    ft.Row(spacing=12, controls=[
                        pill("Security", I.SHIELD, VIOLET, sections[1]),
                        pill("Ping Test", I.SPEED, CYAN, sections[4])]),
                    ft.Row(alignment=ft.MainAxisAlignment.END,
                           controls=[speed_button])]))
        body.controls = [space]
        page.update()

    def navigate(e):
        index = e.control.selected_index
        if ui.get("working"):
            return
        ui["monitor"] += 1
        ui["gauge"] = None
        if index == 0:
            show_home()
        elif index == 1:
            show_tools()
        else:
            open_section(*[scan, sections[2], sections[8]][index - 2])

    page.navigation_bar = ft.NavigationBar(
        bgcolor=CARD, on_change=navigate,
        destinations=[
            ft.NavigationBarDestination(icon=I.GRID_VIEW, label="Home"),
            ft.NavigationBarDestination(icon=I.WIDGETS, label="Tools"),
            ft.NavigationBarDestination(icon=I.SHIELD, label="Scan"),
            ft.NavigationBarDestination(icon=I.SPEED, label="Speed"),
            ft.NavigationBarDestination(icon=I.HISTORY, label="History")])

    page.add(ft.SafeArea(expand=True, content=body))
    ng.load_history()
    show_home()


ft.run(main)
