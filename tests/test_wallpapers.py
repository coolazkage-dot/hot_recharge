"""
Unit tests for Cool Wallpapers Feature
"""

from app.viewmodels.wallpaper_viewmodel import WallpaperViewModel
from app.models.wallpaper import WALLPAPERS_CATALOG

def test_wallpaper_catalog_integrity():
    vm = WallpaperViewModel()
    wallpapers = vm.get_wallpapers()
    assert len(wallpapers) >= 4
    for wp in wallpapers:
        assert wp.id.startswith("wp-")
        assert wp.title is not None
        assert "<svg" in wp.svg_data
        assert "</svg>" in wp.svg_data

def test_wallpaper_theme_and_data_uri():
    vm = WallpaperViewModel()
    first_id = WALLPAPERS_CATALOG[0].id
    assert vm.set_active_theme(first_id) is True
    assert vm.active_wallpaper_id == first_id

    uri = vm.get_wallpaper_data_uri(first_id)
    assert uri.startswith("data:image/svg+xml;base64,")
