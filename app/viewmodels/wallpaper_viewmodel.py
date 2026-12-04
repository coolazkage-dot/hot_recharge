"""
Wallpaper ViewModel (MVVM Architecture)
Manages wallpaper catalog, theme application, and export.
"""

from typing import List, Optional
import base64
from app.models.wallpaper import WallpaperItem, WALLPAPERS_CATALOG

class WallpaperViewModel:
    def __init__(self):
        self.wallpapers: List[WallpaperItem] = WALLPAPERS_CATALOG
        self.selected_category: str = "ALL"
        self.active_wallpaper_id: str = "wp-hot-cyber"

    def get_wallpapers(self) -> List[WallpaperItem]:
        if self.selected_category == "ALL":
            return self.wallpapers
        return [w for w in self.wallpapers if w.category == self.selected_category]

    def set_category(self, category: str):
        self.selected_category = category.upper()

    def get_wallpaper_by_id(self, wp_id: str) -> Optional[WallpaperItem]:
        for w in self.wallpapers:
            if w.id == wp_id:
                return w
        return None

    def set_active_theme(self, wp_id: str) -> bool:
        wp = self.get_wallpaper_by_id(wp_id)
        if wp:
            self.active_wallpaper_id = wp.id
            return True
        return False

    def get_wallpaper_data_uri(self, wp_id: str) -> Optional[str]:
        wp = self.get_wallpaper_by_id(wp_id)
        if not wp:
            return None
        b64 = base64.b64encode(wp.svg_data.encode("utf-8")).decode("utf-8")
        return f"data:image/svg+xml;base64,{b64}"
