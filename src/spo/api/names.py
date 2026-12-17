"""Display labels for IFC inventory entities."""


def display_name(entity: dict) -> str:
    """Show both IFC names when distinct, or the available name or GlobalId."""
    long_name, name = entity.get("long_name"), entity.get("name")
    if long_name and name and long_name != name:
        return f"{long_name} ({name})"
    return long_name or name or entity["guid"]
