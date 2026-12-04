"""
Cool Wallpaper Models
Procedural, ultra-lightweight SVG wallpapers optimized for low-end mobile devices (<2GB RAM).
Zero network download required; rendered instantly at any DPI.
"""

from typing import Optional, List
from pydantic import BaseModel, Field

class WallpaperItem(BaseModel):
    id: str
    title: str
    category: str  # "CYBER_AFRICA", "ENERGY_GRID", "AMOLED_DARK", "HACKATHON"
    description: str
    accent_color: str
    background_color: str
    svg_data: str

# Procedural high-contrast wallpapers designed specifically for African tech aesthetic
WALLPAPERS_CATALOG: List[WallpaperItem] = [
    WallpaperItem(
        id="wp-hot-cyber",
        title="Your Code. The Next Recharge",
        category="HACKATHON",
        description="Official CSZ Hackathon glowing flame & circuit board matrix",
        accent_color="#FF3B30",
        background_color="#0F0F14",
        svg_data="""<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 800' width='100%' height='100%'>
  <defs>
    <linearGradient id='bgGrad1' x1='0' y1='0' x2='1' y2='1'>
      <stop offset='0%' stop-color='#0b0c10'/>
      <stop offset='50%' stop-color='#1f1122'/>
      <stop offset='100%' stop-color='#0a0a0f'/>
    </linearGradient>
    <linearGradient id='fireGrad' x1='0' y1='1' x2='0' y2='0'>
      <stop offset='0%' stop-color='#ff3b30'/>
      <stop offset='50%' stop-color='#ff9500'/>
      <stop offset='100%' stop-color='#ffd60a'/>
    </linearGradient>
    <pattern id='grid1' width='40' height='40' patternUnits='userSpaceOnUse'>
      <path d='M 40 0 L 0 0 0 40' fill='none' stroke='rgba(255, 59, 48, 0.08)' stroke-width='1'/>
    </pattern>
  </defs>
  <rect width='100%' height='100%' fill='url(#bgGrad1)'/>
  <rect width='100%' height='100%' fill='url(#grid1)'/>
  <circle cx='200' cy='320' r='140' fill='url(#fireGrad)' opacity='0.15' filter='blur(40px)'/>
  <path d='M200 180 L230 280 L290 290 L240 330 L260 390 L200 350 L140 390 L160 330 L110 290 L170 280 Z' fill='url(#fireGrad)' opacity='0.9'/>
  <path d='M50 500 Q 200 450 350 500 T 200 700' fill='none' stroke='#ff3b30' stroke-width='2' stroke-dasharray='6,6' opacity='0.4'/>
  <text x='200' y='580' font-family='sans-serif' font-weight='900' font-size='22' fill='#ffffff' text-anchor='middle' letter-spacing='3'>HOT RECHARGE</text>
  <text x='200' y='615' font-family='sans-serif' font-weight='600' font-size='12' fill='#ff9500' text-anchor='middle' letter-spacing='2'>YOUR CODE. NEXT RECHARGE.</text>
</svg>"""
    ),
    WallpaperItem(
        id="wp-kariba-grid",
        title="Kariba Power & Voltage",
        category="ENERGY_GRID",
        description="ZESA hydro-electric circuit lines with cyber cyan energy pulses",
        accent_color="#00F0FF",
        background_color="#050B14",
        svg_data="""<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 800' width='100%' height='100%'>
  <defs>
    <linearGradient id='cyanGrad' x1='0' y1='0' x2='1' y2='1'>
      <stop offset='0%' stop-color='#030b1e'/>
      <stop offset='100%' stop-color='#002a4a'/>
    </linearGradient>
    <linearGradient id='glowPulse' x1='0' y1='0' x2='0' y2='1'>
      <stop offset='0%' stop-color='#00f0ff'/>
      <stop offset='100%' stop-color='#0072ff'/>
    </linearGradient>
  </defs>
  <rect width='100%' height='100%' fill='url(#cyanGrad)'/>
  <!-- Circuit grid -->
  <polyline points='50,100 50,300 180,300 180,450 320,450 320,700' fill='none' stroke='#00f0ff' stroke-width='2' opacity='0.6'/>
  <polyline points='350,120 280,120 280,260 120,260 120,550 50,550' fill='none' stroke='#0072ff' stroke-width='2' opacity='0.5'/>
  <circle cx='180' cy='450' r='8' fill='#00f0ff'/>
  <circle cx='280' cy='260' r='6' fill='#0072ff'/>
  <circle cx='120' cy='550' r='7' fill='#00f0ff'/>
  <path d='M 190 200 L 210 200 L 195 240 L 220 240 L 180 300 L 195 255 L 175 255 Z' fill='url(#glowPulse)' filter='drop-shadow(0 0 10px #00f0ff)'/>
  <text x='200' y='640' font-family='sans-serif' font-weight='800' font-size='20' fill='#00f0ff' text-anchor='middle' letter-spacing='4'>ZESA SMART GRID</text>
  <text x='200' y='670' font-family='sans-serif' font-size='11' fill='rgba(255,255,255,0.7)' text-anchor='middle'>330kV INTERCONNECTED NETWORK</text>
</svg>"""
    ),
    WallpaperItem(
        id="wp-harare-sunset",
        title="Harare Jacaranda Sunset",
        category="CYBER_AFRICA",
        description="Warm purple and amber gradient inspired by Harare's iconic spring bloom",
        accent_color="#AF52DE",
        background_color="#170B20",
        svg_data="""<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 800' width='100%' height='100%'>
  <defs>
    <linearGradient id='sunset' x1='0' y1='0' x2='0' y2='1'>
      <stop offset='0%' stop-color='#1a0933'/>
      <stop offset='40%' stop-color='#581845'/>
      <stop offset='70%' stop-color='#c70039'/>
      <stop offset='100%' stop-color='#ff5733'/>
    </linearGradient>
  </defs>
  <rect width='100%' height='100%' fill='url(#sunset)'/>
  <circle cx='200' cy='480' r='110' fill='#ffc300' opacity='0.85'/>
  <!-- Stylized African Acacia Silhouette -->
  <path d='M200 680 L200 520 Q160 480 120 460 Q140 430 200 450 Q260 430 280 460 Q240 480 200 520' fill='#1a0933'/>
  <ellipse cx='120' cy='450' rx='50' ry='15' fill='#1a0933'/>
  <ellipse cx='280' cy='450' rx='50' ry='15' fill='#1a0933'/>
  <ellipse cx='200' cy='430' rx='70' ry='20' fill='#1a0933'/>
  <text x='200' y='720' font-family='sans-serif' font-weight='700' font-size='20' fill='#ffffff' text-anchor='middle' letter-spacing='3'>SUNSHINE CITY</text>
  <text x='200' y='745' font-family='sans-serif' font-size='12' fill='#ffc300' text-anchor='middle'>HARARE, ZIMBABWE</text>
</svg>"""
    ),
    WallpaperItem(
        id="wp-amoled-matrix",
        title="Pure AMOLED Matrix",
        category="AMOLED_DARK",
        description="True pitch-black 0% battery consumption wallpaper for OLED screens",
        accent_color="#30D158",
        background_color="#000000",
        svg_data="""<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 800' width='100%' height='100%'>
  <rect width='100%' height='100%' fill='#000000'/>
  <g fill='#30d158' opacity='0.7' font-family='monospace' font-size='14'>
    <text x='40' y='120'>1010011 01001000 01001111 01010100</text>
    <text x='40' y='160'>01010010 01000101 01000011 01001000</text>
    <text x='40' y='200'>01000001 01010010 01000111 01000101</text>
    <text x='40' y='320' fill='#ffffff' font-weight='bold'>&gt; HOT_API_V3_ONLINE</text>
    <text x='40' y='350' fill='#30d158'>&gt; LOW_MEM_OPTIMIZED: 48MB / 2048MB</text>
    <text x='40' y='380' fill='#30d158'>&gt; ZERO_DATA_FALLBACK: ACTIVE</text>
    <text x='40' y='410' fill='#30d158'>&gt; CSZ_HACKATHON_ID: HOT-123456789-1.0</text>
    <circle cx='200' cy='560' r='50' fill='none' stroke='#30d158' stroke-width='2' stroke-dasharray='4,4'/>
    <path d='M195 540 L210 560 L190 560 L205 580' fill='none' stroke='#ffffff' stroke-width='3'/>
    <text x='200' y='650' text-anchor='middle' fill='#30d158' font-size='12' letter-spacing='2'>ULTRA LOW POWER MODE</text>
  </g>
</svg>"""
    )
]
