"""Optional second screen instance. Legacy Kit A retains its identities."""

def init_parent(base, hass, settings, cfg, children_screen):
    screen=base(hass, settings, profile="parents")
    screen.parent_config=cfg
    screen.children_screen=children_screen
    return screen
