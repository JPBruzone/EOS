"""Resolve EOS default and optional application packages."""
OPTIONAL = {
    "brave": "brave-origin-bin",
    "spotifast": "spotifast-bin",
    "youtfast": "youtfast",
    "zapfast": "zapfast-bin",
    "neovim": "neovim",
}


def read_packages(path):
    """Read package names from a manifest, skipping blank lines and comments."""
    packages = set()
    for number, line in enumerate(path.read_text().splitlines(), 1):
        name = line.strip()
        if not name or name.startswith("#"):
            continue
        if any(character.isspace() for character in name):
            raise ValueError(f"Invalid package in {path}:{number}: {line!r}")
        packages.add(name)
    return packages


def checked_packages(packages, stage):
    """Reject invalid Pacman targets, including names introduced outside manifests."""
    invalid = [name for name in packages if
               not isinstance(name, str) or not name or name != name.strip()
               or any(character.isspace() for character in name)]
    if invalid:
        raise ValueError(f"Invalid {stage} package targets: {invalid!r}")
    return sorted(packages)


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

    defaults = read_packages(project / "profiles/default-packages.txt")
    return selected, defaults | {OPTIONAL[name] for name in selected}
