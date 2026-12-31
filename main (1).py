import os
import re
import subprocess
import time

import flet as ft

import netguard as ng

# روی اندروید فقط پوشه‌ی داده‌ی برنامه قابل نوشتن است
os.chdir(os.getenv("FLET_APP_STORAGE_DATA", "."))


def main(page: ft.Page):
    page.title = "Net Guard"
    page.rtl = True
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = ft.Theme(color_scheme_seed=ft.Colors.CYAN)

    log = ft.ListView(expand=True, auto_scroll=True, rtl=False, spacing=2)
    busy = ft.ProgressBar(visible=False)
    router = ft.TextField(label="IP مودم (خالی = خودکار)", rtl=False, dense=True)
    buttons = []
    new_devices = set()
    state = {"monitor": False}

    def out(*args, **kwargs):
        raw = " ".join(str(a) for a in args)
        color = ft.Colors.RED_300 if ng.RED in raw else None
        text = re.sub(r"\x1b\[[0-9;]*m", "", raw)
        log.controls.append(ft.Text(text, color=color, selectable=True))
        del log.controls[:-200]
        page.update()

    # خروجی و ورودی کد ترمینالی به رابط وصل می‌شود
    ng.print = out
    ng.input = lambda prompt="": (router.value or "") if "modem" in prompt else "no"

    original_check_new = ng.check_new

    def check_new(found, me):
        new_devices.clear()
        new_devices.update(set(found) - ng.load_known() - {me})
        original_check_new(found, me)
        save_button.visible = bool(new_devices)

    ng.check_new = check_new

    def ping():
        out("Pinging 8.8.8.8 ...")
        result = subprocess.run(["ping", "-c", "5", "8.8.8.8"],
                                capture_output=True, text=True, timeout=20)
        out(result.stdout or result.stderr)

    def set_busy(value):
        busy.visible = value
        for b in buttons:
            b.disabled = value
        page.update()

    def run(job):
        def work():
            set_busy(True)
            try:
                job()
            except Exception as error:
                out(f"{ng.RED}Error: {error}")
            finally:
                set_busy(False)
        page.run_thread(work)

    def button(label, icon, job):
        b = ft.Button(label, icon=icon, on_click=lambda e: run(job))
        buttons.append(b)
        return b

    def save_devices(e):
        ng.save_known(ng.load_known() | new_devices)
        save_button.visible = False
        out("Saved.")

    save_button = ft.Button("همه مال خودم‌اند، ذخیره کن",
                            visible=False, on_click=save_devices)

    def clear(e):
        def yes(e):
            ng.history.clear()
            ng.save_history()
            page.pop_dialog()
            log.controls.clear()
            out("History cleared!")

        page.show_dialog(ft.AlertDialog(
            title=ft.Text("تاریخچه پاک شود؟"),
            actions=[ft.TextButton("نه", on_click=lambda e: page.pop_dialog()),
                     ft.TextButton("بله، پاک کن", on_click=yes)]))

    def monitor(e):
        state["monitor"] = e.control.value

        def work():
            last = None
            while state["monitor"]:
                online = ng.is_online()
                if online != last:
                    ng.log_outage("CONNECTED" if online else "DISCONNECTED")
                    last = online
                time.sleep(5)

        if state["monitor"]:
            page.run_thread(work)

    I = ft.Icons
    page.add(ft.SafeArea(expand=True, content=ft.Column(expand=True, controls=[
        ft.Text("🛡 Net Guard", size=26, weight=ft.FontWeight.BOLD),
        ft.Row(wrap=True, controls=[
            button("اطلاعات گوشی", I.PHONE_ANDROID, ng.device_info),
            button("وضعیت اینترنت", I.PUBLIC, ng.internet_check),
            button("IP من", I.LAN, ng.network_info),
            button("تست اتصال", I.NETWORK_CHECK, ng.connection_test),
            button("پینگ", I.SENSORS, ping),
            button("تست سرعت", I.SPEED, ng.speed_test),
            button("دستگاه‌ها", I.DEVICES, ng.find_devices),
            button("پورت مودم", I.ROUTER, ng.check_router),
            button("تاریخچه", I.HISTORY, ng.show_history),
            button("گزارش", I.BAR_CHART, ng.report),
            button("ذخیره گزارش", I.SAVE, ng.save_report),
            ft.TextButton("پاک کردن تاریخچه", on_click=clear),
        ]),
        router,
        ft.Switch(label="پایش قطعی اینترنت", on_change=monitor),
        save_button,
        busy,
        ft.Container(log, expand=True, padding=10, border_radius=10,
                     bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST),
    ])))
    ng.load_history()


ft.run(main)
