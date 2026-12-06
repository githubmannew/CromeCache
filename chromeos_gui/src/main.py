import flet as ft
from chromeosurlscraper import ReleaseData

CHROMEBOOKS = {"Dell Chromebook 3100": "octopus", "Dell Chromebook 3110": "dedede"}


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

    state = {"model": None, "board": None, "image": None}
    releases = ReleaseData()

    model_list = ft.Column(spacing=8)
    status = ft.Text()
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

    #Drive Select Page
    #def page_drive():

    #Other pages (placeholders)
    steps = [
        ("Chromebook", ft.Icons.LAPTOP_CHROMEBOOK, page_chromebooks),
        ("Drive",      ft.Icons.USB,          lambda: ft.Text("Drive page (todo)")),
        ("Confirm",    ft.Icons.CHECK_CIRCLE, lambda: ft.Text(f"Flash {state['model']}? (todo)")),
        ("Flash",      ft.Icons.FLASH_ON,     lambda: ft.Text("Flash page (todo)")),
    ]

    # Navigation
    def show(i):
        rail.selected_index = i
        content.content = steps[i][2]()
        back.disabled = i == 0
        nxt.disabled = i == len(steps) - 1 or (i == 0 and state["image"] is None)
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