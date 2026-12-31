
import os
import re
import subprocess
import time
import urllib.request

import flet as ft
import netguard as ng


os.chdir(os.getenv("FLET_APP_STORAGE_DATA", "."))


BG = "#070B16"
PANEL = "#10182B"
PANEL2 = "#151F36"
CYAN = "#22D3EE"
BLUE = "#397BFF"
PURPLE = "#9367FF"
GREEN = "#2BE6A6"
PINK = "#F052A5"
YELLOW = "#FFC857"
WHITE = "#F4F7FF"
MUTED = "#91A0BA"


def main(page: ft.Page):
    page.title = "WiFi Sentry"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = BG
    page.padding = 0
    page.rtl = False
    page.theme = ft.Theme(
        color_scheme_seed=CYAN,
        use_material3=True
    )

    busy = ft.ProgressBar(
        visible=False,
        color=CYAN,
        bgcolor="#26334D"
    )

    router_ip = ft.TextField(
        label="Router IP (blank = automatic)",
        hint_text="192.168.1.1",
        rtl=False,
        border_radius=12,
        bgcolor=PANEL2,
        border_color="#2C3A57",
        focused_border_color=CYAN,
    )

    dashboard_output = ft.ListView(
        expand=True,
        spacing=6,
        auto_scroll=True
    )

    devices_output = ft.ListView(
        expand=True,
        spacing=6,
        auto_scroll=True
    )

    router_output = ft.ListView(
        expand=True,
        spacing=6,
        auto_scroll=True
    )

    output_views = [
        dashboard_output,
        devices_output,
        router_output
    ]

    action_controls = []
    new_devices = set()

    monitor_state = {
        "running": False
    }

    current_screen = {
        "name": "home"
    }

    speed_values = {
        "download": 0.0,
        "upload": None,
        "ping": None
    }

    def add_output(*args, **kwargs):
        raw = " ".join(str(a) for a in args)
        clean = re.sub(r"\x1b\[[0-9;]*m", "", raw)

        color = (
            "#FF7588"
            if ng.RED in raw
            else "#B7C5DA"
        )

        for view in output_views:
            view.controls.append(
                ft.Container(
                    padding=ft.Padding(
                        left=10,
                        top=8,
                        right=10,
                        bottom=8
                    ),
                    bgcolor="#0A1222",
                    border_radius=9,
                    content=ft.Text(
                        clean,
                        size=12,
                        color=color,
                        selectable=True
                    ),
                )
            )

            if len(view.controls) > 150:
                del view.controls[:-150]

        page.update()

    ng.print = add_output

    ng.input = lambda prompt="": (
        router_ip.value or ""
        if "modem" in prompt.lower()
        else "no"
    )

    original_check_new = ng.check_new

    def check_new(found, me):
        new_devices.clear()

        new_devices.update(
            set(found) - ng.load_known() - {me}
        )

        original_check_new(found, me)

        save_devices_button.visible = bool(new_devices)
        page.update()

    ng.check_new = check_new

    def set_busy(value):
        busy.visible = value

        for control in action_controls:
            control.disabled = value

        speed_start.disabled = value
        page.update()

    def run_job(job):
        def worker():
            set_busy(True)

            try:
                job()

            except Exception as exc:
                add_output(f"Error: {exc}")

            finally:
                set_busy(False)

        page.run_thread(worker)

    def save_devices(e):
        ng.save_known(
            ng.load_known() | new_devices
        )

        save_devices_button.visible = False

        add_output("Devices saved successfully.")
        page.update()

    save_devices_button = ft.Button(
        "Save Detected Devices",
        icon=ft.Icons.SAVE_OUTLINED,
        visible=False,
        on_click=save_devices,
        style=ft.ButtonStyle(
            bgcolor=GREEN,
            color="#06251D"
        ),
    )

    def clear_history(e):
        def confirm(_):
            ng.history.clear()
            ng.save_history()

            page.pop_dialog()

            for view in output_views:
                view.controls.clear()

            add_output("History cleared.")
            page.update()

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Clear History"),
                content=ft.Text(
                    "Are you sure you want to clear the history?"
                ),
                actions=[
                    ft.TextButton(
                        "Cancel",
                        on_click=lambda e: page.pop_dialog()
                    ),
                    ft.TextButton(
                        "Clear",
                        on_click=confirm
                    ),
                ],
            )
        )

    def ping_job():
        add_output("Running ping test to 8.8.8.8...")

        result = subprocess.run(
            ["ping", "-c", "5", "8.8.8.8"],
            capture_output=True,
            text=True,
            timeout=25,
        )

        add_output(
            result.stdout or result.stderr
        )

    def speed_test_live():
        url = (
            "https://speed.cloudflare.com/"
            "__down?bytes=10000000"
        )

        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0"
            }
        )

        total = 0
        start = time.perf_counter()
        window_start = start
        window_bytes = 0

        speed_status.value = "Connecting to test server..."
        speed_number.value = "..."
        speed_ring.value = 0.02
        speed_ring.color = CYAN
        page.update()

        try:
            with urllib.request.urlopen(
                request,
                timeout=20
            ) as response:

                while True:
                    chunk = response.read(65536)

                    if not chunk:
                        break

                    now = time.perf_counter()

                    total += len(chunk)
                    window_bytes += len(chunk)

                    elapsed = now - window_start

                    if elapsed >= 0.25:
                        current_mbps = (
                            window_bytes * 8
                        ) / elapsed / 1_000_000

                        speed_ring.value = min(
                            current_mbps / 500.0,
                            1.0
                        )

                        speed_number.value = (
                            f"{current_mbps:.1f}"
                        )

                        speed_status.value = (
                            "Measuring download speed..."
                        )

                        window_start = now
                        window_bytes = 0

                        page.update()

            duration = max(
                time.perf_counter() - start,
                0.001
            )

            average = (
                total * 8
                / duration
                / 1_000_000
            )

            speed_values["download"] = average

            speed_ring.value = min(
                average / 500.0,
                1.0
            )

            speed_number.value = f"{average:.1f}"
            speed_status.value = "Download test completed"
            speed_ring.color = GREEN

            add_output(
                f"Download speed: {average:.2f} Mbps"
            )

            ng.save_line(
                f"Speed: {average:.2f} Mbps"
            )

            page.update()

        except Exception as exc:
            speed_status.value = "Speed test failed"
            speed_number.value = "--"
            speed_ring.value = 0
            speed_ring.color = PINK

            add_output(
                f"Speed test failed: {exc}"
            )

            page.update()

    def start_speed(e):
        run_job(speed_test_live)

    def monitor_changed(e):
        monitor_state["running"] = e.control.value

        def worker():
            last = None

            while monitor_state["running"]:
                online = ng.is_online()

                if online != last:
                    ng.log_outage(
                        "CONNECTED"
                        if online
                        else "DISCONNECTED"
                    )

                    last = online

                time.sleep(5)

        if monitor_state["running"]:
            page.run_thread(worker)

    def clear_output(e=None):
        for view in output_views:
            view.controls.clear()

        page.update()

    def make_action(label, icon, job, color=CYAN):
        control = ft.Container(
            width=155,
            height=112,
            padding=12,
            bgcolor=PANEL,
            border=ft.Border.all(
                1,
                "#263B59"
            ),
            border_radius=18,
            ink=True,
            on_click=lambda e: run_job(job),
            content=ft.Column(
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=9,
                controls=[
                    ft.Icon(
                        icon,
                        color=color,
                        size=29
                    ),
                    ft.Text(
                        label,
                        color=WHITE,
                        size=13,
                        weight=ft.FontWeight.BOLD,
                        text_align=ft.TextAlign.CENTER
                    ),
                ],
            ),
        )

        action_controls.append(control)

        return control

    def label_title(text):
        return ft.Container(
            padding=ft.Padding(
                left=0,
                top=4,
                right=0,
                bottom=2
            ),
            content=ft.Text(
                text,
                color=WHITE,
                size=17,
                weight=ft.FontWeight.BOLD
            ),
        )

    def info_tile(icon, title, subtitle, color):
        return ft.Container(
            expand=True,
            padding=12,
            bgcolor=PANEL,
            border=ft.Border.all(
                1,
                "#243653"
            ),
            border_radius=15,
            content=ft.Column(
                spacing=5,
                controls=[
                    ft.Icon(
                        icon,
                        color=color,
                        size=23
                    ),
                    ft.Text(
                        title,
                        color=WHITE,
                        size=12,
                        weight=ft.FontWeight.BOLD
                    ),
                    ft.Text(
                        subtitle,
                        color=MUTED,
                        size=10
                    ),
                ],
            ),
        )

    speed_ring = ft.ProgressRing(
        value=0,
        width=190,
        height=190,
        stroke_width=12,
        color=CYAN,
        bgcolor="#24324A",
    )

    speed_number = ft.Text(
        "--",
        size=36,
        color=WHITE,
        weight=ft.FontWeight.BOLD
    )

    speed_status = ft.Text(
        "Press the button to start the test",
        size=11,
        color=MUTED
    )

    speed_start = ft.Button(
        "Start Speed Test",
        icon=ft.Icons.PLAY_ARROW,
        on_click=start_speed,
        style=ft.ButtonStyle(
            bgcolor=CYAN,
            color="#04121D",
            padding=ft.Padding(
                left=24,
                top=15,
                right=24,
                bottom=15
            ),
        ),
    )

    speed_gauge = ft.Container(
        padding=20,
        bgcolor=PANEL,
        border=ft.Border.all(
            1,
            "#25445F"
        ),
        border_radius=22,
        content=ft.Column(
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
            controls=[
                ft.Text(
                    "SPEED TEST",
                    color=WHITE,
                    size=20,
                    weight=ft.FontWeight.BOLD
                ),
                ft.Stack(
                    width=210,
                    height=210,
                    controls=[
                        ft.Container(
                            width=210,
                            height=210,
                            alignment=ft.Alignment.center,
                            content=speed_ring
                        ),
                        ft.Container(
                            width=210,
                            height=210,
                            alignment=ft.Alignment.center,
                            content=ft.Column(
                                alignment=ft.MainAxisAlignment.CENTER,
                                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                spacing=2,
                                controls=[
                                    ft.Text(
                                        "Download",
                                        color=CYAN,
                                        size=12
                                    ),
                                    speed_number,
                                    ft.Text(
                                        "Mbps",
                                        color=MUTED,
                                        size=11
                                    ),
                                ],
                            ),
                        ),
                    ],
                ),
                speed_status,
                speed_start,
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                    controls=[
                        ft.Column(
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text(
                                    "UPLOAD",
                                    color=MUTED,
                                    size=10
                                ),
                                ft.Text(
                                    "-- Mbps",
                                    color=WHITE,
                                    size=13,
                                    weight=ft.FontWeight.BOLD
                                ),
                            ],
                        ),
                        ft.Container(
                            width=1,
                            height=32,
                            bgcolor="#2A3B56"
                        ),
                        ft.Column(
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text(
                                    "PING",
                                    color=MUTED,
                                    size=10
                                ),
                                ft.Text(
                                    "-- ms",
                                    color=WHITE,
                                    size=13,
                                    weight=ft.FontWeight.BOLD
                                ),
                            ],
                        ),
                    ],
                ),
            ],
        ),
    )

    header = ft.Container(
        padding=18,
        border_radius=24,
        gradient=ft.LinearGradient(
            begin=ft.Alignment.top_left,
            end=ft.Alignment.bottom_right,
            colors=[
                "#075B83",
                "#2456B7",
                "#6728C8"
            ],
        ),
        content=ft.Row(
            spacing=14,
            controls=[
                ft.Icon(
                    ft.Icons.SHIELD,
                    color=WHITE,
                    size=52
                ),
                ft.Column(
                    spacing=2,
                    controls=[
                        ft.Text(
                            "WIFI SENTRY",
                            color=WHITE,
                            size=23,
                            weight=ft.FontWeight.BOLD
                        ),
                        ft.Text(
                            "Your home Wi-Fi guardian",
                            color="#D6E5FF",
                            size=12
                        ),
                    ],
                ),
            ],
        ),
    )

    dashboard = ft.Column(
        spacing=14,
        controls=[
            header,

            ft.Row(
                spacing=10,
                controls=[
                    info_tile(
                        ft.Icons.WIFI,
                        "Network",
                        "Network monitoring tools",
                        CYAN
                    ),
                    info_tile(
                        ft.Icons.SHIELD_OUTLINED,
                        "Protection",
                        "Diagnostic tools",
                        GREEN
                    ),
                ],
            ),

            label_title("MAIN TOOLS"),

            ft.Row(
                wrap=True,
                spacing=10,
                run_spacing=10,
                controls=[
                    make_action(
                        "Devices",
                        ft.Icons.RADAR,
                        ng.find_devices,
                        CYAN
                    ),
                    make_action(
                        "Router Check",
                        ft.Icons.ROUTER,
                        ng.check_router,
                        PINK
                    ),
                    make_action(
                        "Speed Test",
                        ft.Icons.SPEED,
                        speed_test_live,
                        YELLOW
                    ),
                    make_action(
                        "Connection",
                        ft.Icons.BOLT,
                        ng.connection_test,
                        GREEN
                    ),
                    make_action(
                        "Ping",
                        ft.Icons.SENSORS,
                        ping_job,
                        PURPLE
                    ),
                    make_action(
                        "Internet",
                        ft.Icons.PUBLIC,
                        ng.internet_check,
                        CYAN
                    ),
                    make_action(
                        "My IP",
                        ft.Icons.LAN,
                        ng.network_info,
                        GREEN
                    ),
                    make_action(
                        "Phone Info",
                        ft.Icons.PHONE_ANDROID,
                        ng.device_info,
                        PURPLE
                    ),
                    make_action(
                        "History",
                        ft.Icons.HISTORY,
                        ng.show_history,
                        YELLOW
                    ),
                    make_action(
                        "Save Report",
                        ft.Icons.SAVE,
                        ng.save_report,
                        CYAN
                    ),
                    make_action(
                        "Network Report",
                        ft.Icons.BAR_CHART,
                        ng.report,
                        GREEN
                    ),
                ],
            ),

            label_title("LIVE OUTPUT"),

            ft.Container(
                height=190,
                padding=12,
                bgcolor=PANEL,
                border=ft.Border.all(
                    1,
                    "#263B59"
                ),
                border_radius=16,
                content=ft.Column(
                    expand=True,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(
                                    "Live Log",
                                    color=WHITE,
                                    weight=ft.FontWeight.BOLD
                                ),
                                ft.TextButton(
                                    "Clear",
                                    on_click=clear_output
                                ),
                            ],
                        ),
                        dashboard_output,
                    ],
                ),
            ),
        ],
    )

    speed_screen = ft.Column(
        spacing=14,
        controls=[
            ft.Text(
                "Speed Test",
                color=WHITE,
                size=22,
                weight=ft.FontWeight.BOLD
            ),
            ft.Text(
                "Measure your download speed in real time",
                color=MUTED,
                size=12
            ),
            speed_gauge,
            ft.Container(
                padding=14,
                bgcolor=PANEL,
                border_radius=16,
                content=ft.Column(
                    spacing=8,
                    controls=[
                        ft.Text(
                            "NOTE",
                            color=CYAN,
                            weight=ft.FontWeight.BOLD
                        ),
                        ft.Text(
                            "For better results, stop other downloads "
                            "and stay close to your router. "
                            "This version measures download speed only. "
                            "Upload speed and ping are not measured yet.",
                            color=MUTED,
                            size=11
                        ),
                    ],
                ),
            ),
        ],
    )

    devices_screen = ft.Column(
        spacing=14,
        controls=[
            ft.Text(
                "Devices",
                color=WHITE,
                size=22,
                weight=ft.FontWeight.BOLD
            ),

            ft.Container(
                padding=18,
                bgcolor=PANEL,
                border=ft.Border.all(
                    1,
                    "#21465B"
                ),
                border_radius=18,
                content=ft.Row(
                    spacing=12,
                    controls=[
                        ft.Icon(
                            ft.Icons.RADAR,
                            color=CYAN,
                            size=42
                        ),
                        ft.Column(
                            spacing=3,
                            controls=[
                                ft.Text(
                                    "Find Devices on Your Wi-Fi",
                                    color=WHITE,
                                    size=14,
                                    weight=ft.FontWeight.BOLD
                                ),
                                ft.Text(
                                    "Only scan your own network "
                                    "or networks you are authorized to check.",
                                    color=MUTED,
                                    size=10
                                ),
                            ],
                        ),
                    ],
                ),
            ),

            ft.Button(
                "Start Device Scan",
                icon=ft.Icons.PLAY_ARROW,
                on_click=lambda e: run_job(ng.find_devices),
                style=ft.ButtonStyle(
                    bgcolor=CYAN,
                    color="#04121D"
                ),
            ),

            save_devices_button,

            ft.Container(
                height=390,
                padding=12,
                bgcolor=PANEL,
                border=ft.Border.all(
                    1,
                    "#21465B"
                ),
                border_radius=16,
                content=ft.Column(
                    expand=True,
                    controls=[
                        ft.Text(
                            "Scan Results",
                            color=WHITE,
                            weight=ft.FontWeight.BOLD
                        ),
                        devices_output,
                    ],
                ),
            ),
        ],
    )

    router_screen = ft.Column(
        spacing=12,
        controls=[
            ft.Text(
                "Router Check",
                color=WHITE,
                size=22,
                weight=ft.FontWeight.BOLD
            ),

            ft.Text(
                "Check selected ports on your own home router",
                color=MUTED,
                size=12
            ),

            router_ip,

            ft.Button(
                "Start Router Check",
                icon=ft.Icons.ROUTER,
                on_click=lambda e: run_job(ng.check_router),
                style=ft.ButtonStyle(
                    bgcolor=PINK,
                    color=WHITE
                ),
            ),

            ft.Container(
                height=390,
                padding=12,
                bgcolor=PANEL,
                border=ft.Border.all(
                    1,
                    "#4B2948"
                ),
                border_radius=16,
                content=ft.Column(
                    expand=True,
                    controls=[
                        ft.Text(
                            "Router Results",
                            color=WHITE,
                            weight=ft.FontWeight.BOLD
                        ),
                        router_output,
                    ],
                ),
            ),
        ],
    )

    body = ft.Container(
        expand=True,
        padding=16,
        content=dashboard
    )

    def show_screen(name):
        current_screen["name"] = name

        if name == "home":
            body.content = dashboard

        elif name == "speed":
            body.content = speed_screen

        elif name == "devices":
            body.content = devices_screen

        elif name == "router":
            body.content = router_screen

        body.update()

    nav = ft.NavigationBar(
        selected_index=0,
        bgcolor="#0D1526",
        indicator_color="#173B55",
        destinations=[
            ft.NavigationBarDestination(
                icon=ft.Icons.HOME_OUTLINED,
                selected_icon=ft.Icons.HOME,
                label="Home"
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.SPEED,
                label="Speed"
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.DEVICES,
                label="Devices"
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.ROUTER,
                label="Router"
            ),
        ],
        on_change=lambda e: show_screen(
            [
                "home",
                "speed",
                "devices",
                "router"
            ][e.control.selected_index]
        ),
    )

    page.add(
        ft.Column(
            expand=True,
            spacing=0,
            controls=[
                body,

                ft.Container(
                    padding=ft.Padding(
                        left=16,
                        top=0,
                        right=16,
                        bottom=0
                    ),
                    content=busy
                ),

                nav,
            ],
        )
    )

    ng.load_history()


ft.run(main)
