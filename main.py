import os
import re
import subprocess
import time

import flet as ft

import netguard as ng

os.chdir(os.getenv("FLET_APP_STORAGE_DATA", "."))

BG, CARD, DIM = "#050914", "#0E1628", "#7C8BA8"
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

    def ping():
        out("Pinging 8.8.8.8 ...")
        result = subprocess.run(["ping", "-c", "5", "8.8.8.8"],
                                capture_output=True, text=True, timeout=20)
        out(result.stdout or result.stderr)

    def open_section(title, about, icon, color, job, kind):
        log = ft.ListView(height=330, auto_scroll=True, spacing=3)
        ui["log"] = log
        busy = ft.ProgressBar(visible=False, color=color)
        back = ft.IconButton(I.ARROW_BACK, icon_color=color,
                             on_click=lambda e: show_home())
        start = ft.Button("Run again" if kind == "auto" else "Start", icon=I.PLAY_ARROW,
                          color=BG, bgcolor=color, height=48)
        save = ft.Button("These are all mine - save", icon=I.VERIFIED, visible=False)

        def work():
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
        ("Speed Test", "Downloads about 10 MB", I.SPEED, GOLD, ng.speed_test, "manual"),
        ("Connection", "Measure response time", I.BOLT, GREEN, ng.connection_test, "auto"),
        ("Ping", "Ping 8.8.8.8 five times", I.SENSORS, VIOLET, ping, "auto"),
        ("Internet", "Check DNS status", I.PUBLIC, CYAN, ng.internet_check, "auto"),
        ("My IP", "Your local address", I.LAN, GREEN, ng.network_info, "auto"),
        ("Phone Info", "System details", I.PHONE_ANDROID, VIOLET, ng.device_info, "auto"),
        ("History", "Past tests and report", I.HISTORY, GOLD, history, "history"),
        ("Save Report", "Save results to a file", I.SAVE, CYAN, ng.save_report, "manual"),
        ("Outage Monitor", "Log internet disconnects", I.MONITOR_HEART, PINK, None, "monitor"),
    ]

    def tile(section):
        title, about, icon, color = section[:4]
        return ft.Container(
            col=6, height=112, border_radius=22, bgcolor=CARD, ink=True,
            border=ft.Border.all(1, ft.Colors.with_opacity(0.45, color)),
            shadow=glow(color, 0.15), on_click=lambda e: open_section(*section),
            content=ft.Column(
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[ft.Icon(icon, color=color, size=38),
                          ft.Text(title, size=14, weight=ft.FontWeight.BOLD)]))

    def show_home():
        ui["log"] = None
        ui["monitor"] += 1
        header = ft.Container(
            border_radius=26, padding=22, shadow=glow(CYAN, 0.4),
            gradient=ft.LinearGradient(colors=["#0369A1", "#6D28D9"],
                                       begin=ft.Alignment(-1, -1),
                                       end=ft.Alignment(1, 1)),
            content=ft.Row(spacing=14, controls=[
                ft.Icon(I.SHIELD, size=56, color=ft.Colors.WHITE),
                ft.Column(spacing=0, controls=[
                    ft.Text("WIFI SENTRY", size=28, weight=ft.FontWeight.W_900),
                    ft.Text("Your home Wi-Fi guardian", color=ft.Colors.WHITE_70)])]))
        body.controls = [header, ft.ResponsiveRow(
            spacing=12, run_spacing=12, controls=[tile(s) for s in sections])]
        page.update()

    page.add(ft.SafeArea(expand=True, content=body))
    ng.load_history()
    show_home()


ft.run(main)
