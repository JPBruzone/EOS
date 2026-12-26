"""Resolve EOS default and optional application packages."""
OPTIONAL = {
    "brave": "brave-origin-bin",
    "spotifast": "spotifast-bin",
    "youtfast": "youtfast",
    "zapfast": "zapfast-bin",
    "neovim": "neovim",
}

def resolve_profile(project, apps, choose):
    selected = set(apps or [])
    if choose:
        names = list(OPTIONAL)
        for index, name in enumerate(names, 1):
            print(f"{index}. {name}")
        answer = input("Select numbers separated by commas, or Enter for none: ")
        for item in filter(None, map(str.strip, answer.split(","))):
            if not item.isdigit() or not 1 <= int(item) <= len(names):
                raise SystemExit("Invalid selection.")
            selected.add(names[int(item) - 1])

    defaults = set(
        (project / "profiles/default-packages.txt").read_text().splitlines()
    )
    return selected, defaults | {OPTIONAL[name] for name in selected}
