import html
import re
import shutil
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET


PPTX_PATH = Path(r"C:\Users\petra\Downloads\E.ON Storytelling prezentace 28042026 logoHG.pptx")
OUT_DIR = Path(__file__).resolve().parent
ASSETS_DIR = OUT_DIR / "assets"
MEDIA_DIR = ASSETS_DIR / "media"

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def sanitize_name(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", name).strip("-")


def get_theme_colors(zf: zipfile.ZipFile) -> dict:
    fallback = {
        "primary": "#799b1b",
        "secondary": "#a1c442",
        "dark": "#1f2937",
        "light": "#f7f8fa",
    }
    theme_path = "ppt/theme/theme1.xml"
    if theme_path not in zf.namelist():
        return fallback

    root = ET.fromstring(zf.read(theme_path))
    color_map = {}
    for node in root.findall(".//a:clrScheme/*", NS):
        name = node.tag.split("}")[-1]
        srgb = node.find("a:srgbClr", NS)
        sysclr = node.find("a:sysClr", NS)
        if srgb is not None and srgb.get("val"):
            color_map[name] = f"#{srgb.get('val')}"
        elif sysclr is not None and sysclr.get("lastClr"):
            color_map[name] = f"#{sysclr.get('lastClr')}"

    return {
        "primary": color_map.get("accent1", fallback["primary"]),
        "secondary": color_map.get("accent2", fallback["secondary"]),
        "dark": color_map.get("dk1", fallback["dark"]),
        "light": color_map.get("lt1", fallback["light"]),
    }


def extract_slide_data(zf: zipfile.ZipFile, slide_no: int) -> dict:
    slide_xml = f"ppt/slides/slide{slide_no}.xml"
    rels_xml = f"ppt/slides/_rels/slide{slide_no}.xml.rels"
    if slide_xml not in zf.namelist():
        return {}

    root = ET.fromstring(zf.read(slide_xml))

    texts = []
    for t in root.findall(".//a:t", NS):
        text = (t.text or "").strip()
        if text:
            texts.append(text)

    title = texts[0] if texts else f"Snímek {slide_no}"
    bullets = texts[1:] if len(texts) > 1 else []

    rel_map = {}
    if rels_xml in zf.namelist():
        rel_root = ET.fromstring(zf.read(rels_xml))
        for rel in rel_root:
            rid = rel.get("Id")
            target = rel.get("Target", "")
            rel_map[rid] = target

    images = []
    for blip in root.findall(".//a:blip", NS):
        rid = blip.get(f"{{{NS['r']}}}embed")
        if not rid or rid not in rel_map:
            continue
        target = rel_map[rid].replace("\\", "/")
        if not target.startswith("../media/"):
            continue
        media_name = Path(target).name
        source_path = f"ppt/media/{media_name}"
        if source_path not in zf.namelist():
            continue

        source = zf.read(source_path)
        safe_name = sanitize_name(f"slide{slide_no}-{media_name}")
        dest_path = MEDIA_DIR / safe_name
        if not dest_path.exists():
            with dest_path.open("wb") as fw:
                fw.write(source)
        rel_asset = f"assets/media/{safe_name}"
        if rel_asset not in images:
            images.append(rel_asset)

    return {
        "number": slide_no,
        "title": title,
        "bullets": bullets,
        "images": images,
    }


def build_html(slides: list, colors: dict) -> str:
    slides_markup = []
    for i, slide in enumerate(slides):
        bullet_items = "".join(
            f"<li>{html.escape(item)}</li>" for item in slide["bullets"] if item.strip()
        )
        image_items = "".join(
            (
                '<figure class="img-wrap">'
                f'<img src="{html.escape(src)}" alt="Slide {slide["number"]} image" loading="lazy" />'
                "</figure>"
            )
            for src in slide["images"]
        )
        content_class = "slide-content with-images" if slide["images"] else "slide-content"
        slides_markup.append(
            f"""
            <section class="slide{' active' if i == 0 else ''}" data-index="{i}">
              <div class="{content_class}">
                <div class="text">
                  <p class="eyebrow">E.ON Storytelling</p>
                  <h2>{html.escape(slide["title"])}</h2>
                  {"<ul>" + bullet_items + "</ul>" if bullet_items else ""}
                </div>
                {"<div class='gallery'>" + image_items + "</div>" if image_items else ""}
              </div>
            </section>
            """
        )

    return f"""<!doctype html>
<html lang="cs">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>E.ON Storytelling | Web prezentace</title>
  <meta name="description" content="Moderní webová verze PPT prezentace." />
  <style>
    :root {{
      --primary: {colors["primary"]};
      --secondary: {colors["secondary"]};
      --dark: {colors["dark"]};
      --light: {colors["light"]};
      --card: rgba(255, 255, 255, 0.82);
      --shadow: 0 16px 40px rgba(0, 0, 0, 0.18);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Barlow", "Segoe UI", Arial, sans-serif;
      color: var(--dark);
      background: radial-gradient(circle at top right, var(--secondary), var(--primary));
      min-height: 100vh;
    }}
    .deck {{
      position: relative;
      min-height: 100vh;
      overflow: hidden;
    }}
    .slide {{
      position: absolute;
      inset: 0;
      opacity: 0;
      transform: translateX(30px) scale(0.98);
      transition: opacity 320ms ease, transform 320ms ease;
      pointer-events: none;
      display: grid;
      place-items: center;
      padding: 2rem;
    }}
    .slide.active {{
      opacity: 1;
      transform: translateX(0) scale(1);
      pointer-events: auto;
    }}
    .slide-content {{
      width: min(1200px, 95vw);
      min-height: min(78vh, 800px);
      display: grid;
      grid-template-columns: 1fr;
      gap: 1.4rem;
      padding: 2rem;
      border-radius: 24px;
      background: var(--card);
      backdrop-filter: blur(6px);
      box-shadow: var(--shadow);
      overflow: hidden;
    }}
    .slide-content.with-images {{
      grid-template-columns: 1.15fr 1fr;
    }}
    .eyebrow {{
      margin: 0 0 .7rem;
      font-weight: 700;
      letter-spacing: .08em;
      text-transform: uppercase;
      color: var(--primary);
      font-size: .85rem;
    }}
    h2 {{
      margin: 0 0 1rem;
      font-size: clamp(1.8rem, 3vw, 3rem);
      line-height: 1.1;
      color: #1d242a;
    }}
    ul {{
      margin: 0;
      padding-left: 1.2rem;
      display: grid;
      gap: .7rem;
      font-size: clamp(1rem, 1.5vw, 1.3rem);
      line-height: 1.45;
    }}
    .gallery {{
      display: grid;
      grid-template-columns: repeat(2, minmax(140px, 1fr));
      gap: .8rem;
      align-content: start;
      max-height: 100%;
      overflow: auto;
      padding-right: .4rem;
    }}
    .img-wrap {{
      margin: 0;
      border-radius: 14px;
      overflow: hidden;
      background: #edf1f4;
      border: 1px solid rgba(0,0,0,.06);
      min-height: 120px;
    }}
    .img-wrap img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    .controls {{
      position: fixed;
      right: 1rem;
      bottom: 1rem;
      display: flex;
      gap: .5rem;
      z-index: 20;
    }}
    button {{
      border: 0;
      border-radius: 999px;
      background: #172026;
      color: #fff;
      padding: .65rem 1rem;
      font-weight: 700;
      cursor: pointer;
      box-shadow: 0 8px 20px rgba(0,0,0,.25);
    }}
    .counter {{
      position: fixed;
      left: 1rem;
      bottom: 1rem;
      z-index: 20;
      background: rgba(0,0,0,.5);
      color: #fff;
      padding: .5rem .8rem;
      border-radius: 10px;
      font-size: .92rem;
    }}
    @media (max-width: 980px) {{
      .slide-content.with-images {{
        grid-template-columns: 1fr;
      }}
      .gallery {{
        grid-template-columns: repeat(2, minmax(120px, 1fr));
      }}
    }}
  </style>
</head>
<body>
  <main class="deck" id="deck">
    {''.join(slides_markup)}
  </main>
  <p class="counter" id="counter"></p>
  <nav class="controls">
    <button id="prevBtn" type="button">Predchozi</button>
    <button id="nextBtn" type="button">Dalsi</button>
  </nav>
  <script>
    const slides = Array.from(document.querySelectorAll('.slide'));
    const counter = document.getElementById('counter');
    const prevBtn = document.getElementById('prevBtn');
    const nextBtn = document.getElementById('nextBtn');
    let index = 0;

    function render() {{
      slides.forEach((slide, i) => slide.classList.toggle('active', i === index));
      counter.textContent = `Snimka ${{index + 1}} / ${{slides.length}}`;
    }}

    function next() {{
      index = (index + 1) % slides.length;
      render();
    }}

    function prev() {{
      index = (index - 1 + slides.length) % slides.length;
      render();
    }}

    nextBtn.addEventListener('click', next);
    prevBtn.addEventListener('click', prev);
    window.addEventListener('keydown', (e) => {{
      if (e.key === 'ArrowRight' || e.key === 'PageDown') next();
      if (e.key === 'ArrowLeft' || e.key === 'PageUp') prev();
    }});
    let touchStartX = 0;
    window.addEventListener('touchstart', (e) => {{
      touchStartX = e.changedTouches[0].screenX;
    }}, {{passive: true}});
    window.addEventListener('touchend', (e) => {{
      const deltaX = e.changedTouches[0].screenX - touchStartX;
      if (Math.abs(deltaX) < 50) return;
      if (deltaX < 0) next();
      else prev();
    }}, {{passive: true}});
    render();
  </script>
</body>
</html>
"""


def main() -> None:
    if not PPTX_PATH.exists():
        raise FileNotFoundError(f"Nenalezen soubor: {PPTX_PATH}")

    if OUT_DIR.exists():
        OUT_DIR.mkdir(parents=True, exist_ok=True)
    if ASSETS_DIR.exists():
        shutil.rmtree(ASSETS_DIR)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(PPTX_PATH) as zf:
        colors = get_theme_colors(zf)
        slide_count = len(
            [n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
        )
        slides = []
        for slide_no in range(1, slide_count + 1):
            slide = extract_slide_data(zf, slide_no)
            if slide:
                slides.append(slide)

    html_doc = build_html(slides, colors)
    (OUT_DIR / "index.html").write_text(html_doc, encoding="utf-8")

    readme = f"""# E.ON Storytelling, web verze

Generovano z:
`{PPTX_PATH}`

## Jak otevrit
1. Otevri `index.html` v prohlizeci.
2. Ovladej sipkami vlevo a vpravo.

## Jak publikovat online rychle
- GitHub Pages, Netlify nebo Vercel.
- Nahraj cely obsah slozky `{OUT_DIR}`.
"""
    (OUT_DIR / "README.md").write_text(readme, encoding="utf-8")

    print(f"Hotovo. Vystup: {OUT_DIR / 'index.html'}")
    print(f"Snimku: {len(slides)}")
    print(f"Barvy: {colors}")


if __name__ == "__main__":
    main()
