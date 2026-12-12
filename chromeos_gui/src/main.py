import threading
import flet as ft
from chromeosurlscraper import ReleaseData
from flasher import list_drives, flash

CHROMEBOOKS = {"Dell Chromebook 3100": "octopus", "Dell Chromebook 3110": "dedede", "Lenovo Chromebook 500e": "skywalker", "Lenovo Chromebook 300e" : "corsola" ,"Acer Chromebook N15": "nirva"}
gb = lambda n: f"{n / 1e9:.1f} GB"


def _ver(s):
    return tuple(int(p) if p.isdigit() else 0 for p in str(s or "").split("."))


def find_image(data, board, channel="stable"):
    images = [i for i in ((data or {}).get(board) or {}).get("images", []) if i.get("url")]
    preferred = [i for i in images if i.get("channel") == channel] or images
    return max(
        preferred,
        key=lambda i: (_ver(i.get("chrome_version")), _ver(i.get("platform_version"))),
        default=None,
    )


def main(page: ft.Page):
    page.title = "CromeCacher"
    page.theme_mode = ft.ThemeMode.DARK

    state = {"model": None, "board": None, "image": None, "drive": None, "drives": [], "busy": False}
    releases = ReleaseData()

    model_list = ft.Column(spacing=8)
    status = ft.Text()
    drive_list = ft.Column(spacing=8)
    drive_status = ft.Text()
    prog = ft.ProgressBar(value=0, width=480)
    flash_status = ft.Text("Nothing flashed yet.")
    content = ft.Container(expand=True, padding=20)

    # Chromebook Model Select Page
    def build_list():
        model_list.controls.clear()
        data = releases.data
        if not data:
            status.value = "Loading release data..."
        for name, board in CHROMEBOOKS.items():
            model_list.controls.append(
                ft.Button(
                    name,
                    icon=ft.Icons.LAPTOP_CHROMEBOOK,
                    width=320,
                    disabled=data is None,
                    bgcolor=ft.Colors.PRIMARY_CONTAINER if state["model"] == name else None,
                    on_click=lambda e, n=name, b=board: pick(n, b),
                )
            )

    def pick(name, board):
        image = find_image(releases.data, board)
        if image is None:
            status.value = f"No image found for {name} ({board})"
        else:
            state.update(model=name, board=board, image=image)
            status.value = f"Selected: {name} (Chrome {image.get('chrome_version')})"
            nxt.disabled = False
        build_list()
        page.update()

    def page_chromebooks():
        build_list()
        return ft.Column([ft.Text("Which Chromebook?", size=20), model_list, status])

    # Drive Select Page (USB sticks + USB NVMe enclosures)
    def build_drives():
        drive_list.controls.clear()
        for d in state["drives"]:
            drive_list.controls.append(
                ft.Button(
                    f"{d['name']} - {gb(d['size'])} ({d['id']})",
                    icon=ft.Icons.USB,
                    width=480,
                    bgcolor=ft.Colors.PRIMARY_CONTAINER if state["drive"] == d else None,
                    on_click=lambda e, d=d: pick_drive(d),
                )
            )

    def scan(e=None):
        try:
            state["drives"] = list_drives()
            drive_status.value = "" if state["drives"] else "No USB drives found. Plug one in and refresh."
        except Exception as ex:
            state["drives"] = []
            drive_status.value = f"Drive scan failed: {ex}"
        if state["drive"] not in state["drives"]:
            state["drive"] = None
        nxt.disabled = state["drive"] is None
        build_drives()
        if e:
            page.update()

    def pick_drive(d):
        state["drive"] = d
        nxt.disabled = False
        build_drives()
        page.update()

    def page_drive():
        scan()
        return ft.Column([
            ft.Text("Which drive?", size=20), drive_list, drive_status,
            ft.OutlinedButton("Refresh", icon=ft.Icons.REFRESH, on_click=scan),
        ])

    # Confirm + Flash Pages
    def page_confirm():
        d, img = state["drive"], state["image"]
        return ft.Column([
            ft.Text("Confirm", size=20),
            ft.Text(f"{state['model']} - Chrome {img.get('chrome_version')}\n"
                    f"-> {d['name']} ({gb(d['size'])}, {d['id']})"),
            ft.Text("ALL DATA ON THIS DRIVE WILL BE ERASED.", color=ft.Colors.ERROR, weight=ft.FontWeight.BOLD),
            ft.Button("Erase & Flash", icon=ft.Icons.WARNING, bgcolor=ft.Colors.ERROR, on_click=start_flash),
        ])

    def page_flash():
        return ft.Column([ft.Text("Flashing", size=20), prog, flash_status])

    def start_flash(e):
        state["busy"] = True
        prog.value = 0
        show(3)

        def progress(stage, frac):
            flash_status.value, prog.value = stage, frac
            page.update()

        def work():
            try:
                flash(state["image"]["url"], state["drive"], progress)
                flash_status.value, prog.value = "Done! Safe to remove the drive.", 1
            except Exception as ex:
                flash_status.value = f"Failed: {ex}"
            state["busy"] = False
            back.disabled = False
            page.update()

        threading.Thread(target=work, daemon=True).start()

    steps = [
        ("Chromebook", ft.Icons.LAPTOP_CHROMEBOOK, page_chromebooks),
        ("Drive", ft.Icons.USB, page_drive),
        ("Confirm", ft.Icons.CHECK_CIRCLE, page_confirm),
        ("Flash", ft.Icons.FLASH_ON, page_flash),
    ]

    # Navigation
    def show(i):
        if state["busy"] and i != 3:        # locked while flashing
            rail.selected_index = 3
            page.update()
            return
        rail.selected_index = i
        content.content = steps[i][2]()
        back.disabled = i == 0 or state["busy"]
        nxt.disabled = i >= 2 or (i == 0 and state["image"] is None) or (i == 1 and state["drive"] is None)
        page.update()

    rail = ft.NavigationRail(
        selected_index=0,
        label_type=ft.NavigationRailLabelType.ALL,
        destinations=[ft.NavigationRailDestination(icon=ic, label=n) for n, ic, _ in steps],
        on_change=lambda e: show(e.control.selected_index),
    )
    back = ft.OutlinedButton("Back", on_click=lambda e: show(rail.selected_index - 1))
    nxt = ft.Button("Next", on_click=lambda e: show(rail.selected_index + 1))

    page.add(
        ft.Row(
            [
                rail,
                ft.VerticalDivider(width=1),
                ft.Column(
                    [
                        content,
                        ft.Row([back, nxt], alignment=ft.MainAxisAlignment.END),
                        ft.Text(
                            "Release data: MercuryWorkshop/chromeos-releases-data",
                            size=20,
                        ),
                    ],
                    expand=True,
                ),
            ],
            expand=True,
        )
    )

    show(0)

    # Refreshing
    def on_update(_data):
        if rail.selected_index == 0:
            build_list()
            page.update()

    releases.on_update = on_update
    releases.start()


if __name__ == "__main__":
    ft.run(main, view=ft.AppView.WEB_BROWSER)
