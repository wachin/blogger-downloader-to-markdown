#!/usr/bin/env python3
"""
Script para descargar entradas de blog de Blogger a Markdown
Descarga el contenido y las imágenes, organizándolas en carpetas
"""

import requests
from bs4 import BeautifulSoup
from io import BytesIO
try:
    from PIL import Image
    _PIL_AVAILABLE = True
except Exception:
    _PIL_AVAILABLE = False
import os
import re
from urllib.parse import urljoin, urlparse, parse_qs
import html2text
import sys
from datetime import datetime
from dateutil import parser as date_parser

def sanitize_filename(filename):
    """Limpia el nombre del archivo para que sea válido en el sistema de archivos"""
    # Reemplaza caracteres no válidos
    filename = re.sub(r'[<>:"/\\|?*]', '-', filename)
    # Limita la longitud
    if len(filename) > 200:
        filename = filename[:200]
    return filename

def extract_publication_date(soup, url):
    """
    Extrae la fecha de publicación del post desde el HTML o URL
    
    Args:
        soup: BeautifulSoup object del HTML
        url: URL del post
    
    Returns:
        datetime object o None si no se puede extraer
    """
    # Método 1: Buscar en meta tags
    meta_date = None
    
    # Blogger format
    meta_tags = [
        ('meta', {'property': 'article:published_time'}),
        ('meta', {'property': 'og:published_time'}),
        ('meta', {'name': 'date'}),
        ('meta', {'itemprop': 'datePublished'}),
    ]
    
    for tag_name, attrs in meta_tags:
        meta_tag = soup.find(tag_name, attrs)
        if meta_tag and meta_tag.get('content'):
            try:
                meta_date = date_parser.parse(meta_tag.get('content'))
                print(f"  ✓ Fecha encontrada en meta tag: {meta_date.strftime('%Y-%m-%d')}")
                return meta_date
            except:
                pass
    
    # Método 2: Buscar en el contenido del post (Blogger específico)
    # Blogger suele tener la fecha en un span con class 'date-header' o similar
    date_selectors = [
        ('span', 'date-header'),
        ('span', 'post-date'),
        ('time', 'published'),
        ('span', 'published'),
        ('abbr', 'published'),
        ('time', 'entry-date'),
    ]
    
    for tag, class_name in date_selectors:
        date_elem = soup.find(tag, class_=class_name)
        if date_elem:
            date_text = date_elem.get_text().strip()
            try:
                parsed_date = date_parser.parse(date_text, fuzzy=True)
                print(f"  ✓ Fecha encontrada en contenido: {parsed_date.strftime('%Y-%m-%d')}")
                return parsed_date
            except:
                pass
    
    # Método 3: Extraer desde la URL (formato Blogger: /YYYY/MM/titulo.html)
    url_patterns = [
        r'/(\d{4})/(\d{2})/',  # /2023/11/
        r'(\d{4})-(\d{2})-(\d{2})',  # 2023-11-07
        r'/(\d{4})/(\d{2})/(\d{2})/',  # /2023/11/07/
    ]
    
    for pattern in url_patterns:
        match = re.search(pattern, url)
        if match:
            try:
                if len(match.groups()) == 2:
                    year, month = match.groups()
                    date_from_url = datetime(int(year), int(month), 1)
                else:
                    year, month, day = match.groups()
                    date_from_url = datetime(int(year), int(month), int(day))
                
                print(f"  ✓ Fecha extraída de URL: {date_from_url.strftime('%Y-%m-%d')}")
                return date_from_url
            except:
                pass
    
    print("  ⚠ No se encontró fecha, usando fecha actual")
    return None

def generate_slug(title):
    """
    Genera un slug URL-friendly a partir del título
    
    Args:
        title: Título del post
    
    Returns:
        String slug en minúsculas con guiones
    """
    # Convertir a minúsculas
    slug = title.lower()
    
    # Reemplazar caracteres acentuados comunes
    char_map = {
        'á': 'a', 'é': 'e', 'í': 'i', 'ó': 'o', 'ú': 'u',
        'à': 'a', 'è': 'e', 'ì': 'i', 'ò': 'o', 'ù': 'u',
        'ä': 'a', 'ë': 'e', 'ï': 'i', 'ö': 'o', 'ü': 'u',
        'ñ': 'n', 'ç': 'c',
    }
    
    for char, replacement in char_map.items():
        slug = slug.replace(char, replacement)
    
    # Reemplazar caracteres no alfanuméricos con guiones
    slug = re.sub(r'[^a-z0-9\s-]', '', slug)
    
    # Reemplazar espacios y múltiples guiones con un solo guión
    slug = re.sub(r'[\s_]+', '-', slug)
    slug = re.sub(r'-+', '-', slug)
    
    # Eliminar guiones al inicio y final
    slug = slug.strip('-')
    
    # Limitar longitud
    if len(slug) > 100:
        slug = slug[:100].rstrip('-')
    
    return slug

def format_date_folder_name(date_obj, slug, date_format='YYYYMMDD'):
    """
    Formatea el nombre de la carpeta con fecha y slug
    
    Args:
        date_obj: datetime object
        slug: String slug del título
        date_format: Formato de fecha ('YYYYMMDD', 'YYYY-MM-DD', etc.)
    
    Returns:
        String con nombre de carpeta formateado
    """
    if not date_obj:
        return slug
    
    if date_format == 'YYYYMMDD':
        date_prefix = date_obj.strftime('%Y%m%d')
    elif date_format == 'YYYY-MM-DD':
        date_prefix = date_obj.strftime('%Y-%m-%d')
    else:
        date_prefix = date_obj.strftime('%Y%m%d')
    
    return f"{date_prefix}-{slug}"

def download_image(img_url, images_folder, index, convert_to_webp=False):
    """Descarga una imagen y retorna el nombre del archivo local.

    Si convert_to_webp es True, convierte la imagen a formato WebP (o la
    conserva como WebP si ya lo es) y guarda el archivo con extensión .webp.
    """
    try:
        response = requests.get(img_url, timeout=10)
        response.raise_for_status()

        # Determinar extensión original
        parsed_url = urlparse(img_url)
        path = parsed_url.path
        ext = os.path.splitext(path)[1].lower()
        if not ext:
            content_type = response.headers.get('content-type', '')
            if 'jpeg' in content_type or 'jpg' in content_type:
                ext = '.jpg'
            elif 'png' in content_type:
                ext = '.png'
            elif 'gif' in content_type:
                ext = '.gif'
            elif 'webp' in content_type:
                ext = '.webp'
            else:
                ext = '.jpg'

        # Convertir a WebP si se solicita y es posible
        converted = False
        if convert_to_webp and _PIL_AVAILABLE:
            try:
                im = Image.open(BytesIO(response.content))
                im.load()
                filename = f"image_{index:03d}.webp"
                filepath = os.path.join(images_folder, filename)
                # Soporte para imágenes animadas (GIF/WebP animado)
                n_frames = getattr(im, 'n_frames', 1) or 1
                if n_frames > 1:
                    im.save(filepath, 'WEBP', save_all=True, loop=0, quality=85)
                else:
                    # Normalizar modo a uno soportado por WebP
                    if im.mode == 'P':
                        im = im.convert('RGBA')
                    elif im.mode in ('CMYK',):
                        im = im.convert('RGB')
                    elif im.mode not in ('RGB', 'RGBA', 'L', 'LA'):
                        im = im.convert('RGB')
                    im.save(filepath, 'WEBP', quality=85)
                converted = True
                print(f"  ✓ Imagen descargada: {filename}")
                return filename
            except Exception as conv_err:
                # Último intento: convertir a RGB y guardar como WebP
                try:
                    im = Image.open(BytesIO(response.content)).convert('RGB')
                    filename = f"image_{index:03d}.webp"
                    filepath = os.path.join(images_folder, filename)
                    im.save(filepath, 'WEBP', quality=85)
                    converted = True
                    print(f"  ✓ Imagen descargada: {filename}")
                    return filename
                except Exception:
                    print(f"  ⚠ No se pudo convertir a WebP ({conv_err}), guardando original")

        # Si se pedía WebP y la conversión falló, no guardar original
        # (así la carpeta images queda solo con archivos .webp)
        if convert_to_webp and _PIL_AVAILABLE and not converted:
            return None

        # Guardar imagen original (solo si la conversión está desactivada o falló)
        filename = f"image_{index:03d}{ext if ext else '.jpg'}"
        filepath = os.path.join(images_folder, filename)
        with open(filepath, 'wb') as f:
            f.write(response.content)

        print(f"  ✓ Imagen descargada: {filename}")
        return filename

    except Exception as e:
        print(f"  ✗ Error descargando imagen {img_url}: {str(e)}")
        return None

def normalize_blog_url(blog_url):
    """Normaliza la URL de un blog (agrega esquema y quita barra final)"""
    url = blog_url.strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    return url.rstrip('/')


def get_blog_name(blog_url):
    """Obtiene un nombre de carpeta válido a partir de la URL del blog"""
    host = urlparse(normalize_blog_url(blog_url)).netloc.lower()
    if host.startswith('www.'):
        host = host[4:]
    for suffix in ('.blogspot.com', '.blogspot.com.es', '.blogspot.es'):
        if host.endswith(suffix):
            host = host[:-len(suffix)]
            break
    return generate_slug(host) or 'blog'


def fetch_blog_entries(blog_url, max_posts=None):
    """
    Obtiene la lista de entradas de un blog de Blogger mediante su feed JSON
    
    Args:
        blog_url: URL del blog (ej: https://mi-blog.blogspot.com/)
        max_posts: Número máximo de entradas a obtener (opcional)
    
    Returns:
        Lista de diccionarios con 'title', 'url' y 'published'
    """
    base = normalize_blog_url(blog_url)
    if '/feeds/posts/default' in base:
        feed_url = base
    else:
        feed_url = f"{base}/feeds/posts/default"

    if 'alt=json' not in feed_url:
        sep = '&' if '?' in feed_url else '?'
        feed_url += f"{sep}alt=json"
    if 'max-results=' not in feed_url:
        feed_url += '&max-results=150'

    entries = []
    seen_urls = set()
    session = requests.Session()

    while feed_url:
        response = session.get(feed_url, timeout=30)
        response.raise_for_status()
        feed = response.json().get('feed', {})

        for entry in feed.get('entry', []):
            post_url = None
            for link in entry.get('link', []):
                if link.get('rel') == 'alternate':
                    post_url = link.get('href')
                    break
            if not post_url or post_url in seen_urls:
                continue
            seen_urls.add(post_url)
            entries.append({
                'title': entry.get('title', {}).get('$t', 'Sin título'),
                'url': post_url,
                'published': entry.get('published', {}).get('$t'),
            })
            if max_posts and len(entries) >= max_posts:
                return entries

        next_url = None
        for link in feed.get('link', []):
            if link.get('rel') == 'next':
                next_url = link.get('href')
                break
        if next_url and 'alt=json' not in next_url:
            next_url += ('&' if '?' in next_url else '?') + 'alt=json'
        feed_url = next_url

    return entries


def download_blog(blog_url, output_dir="conversions", add_date_prefix=False,
                  date_format='YYYYMMDD', max_posts=None, convert_to_webp=False):
    """
    Descarga todas las entradas de un blog de Blogger a Markdown
    
    Args:
        blog_url: URL del blog
        output_dir: Carpeta base donde se creará la carpeta del blog
        add_date_prefix: Si es True, agrega prefijo de fecha a cada entrada
        date_format: Formato de fecha ('YYYYMMDD', 'YYYY-MM-DD')
        max_posts: Número máximo de entradas a descargar (opcional)
    """
    print(f"\n🌐 Obteniendo lista de entradas de: {blog_url}")

    try:
        entries = fetch_blog_entries(blog_url, max_posts)
    except Exception as e:
        print(f"❌ Error al obtener el feed del blog: {str(e)}")
        return False

    if not entries:
        print("❌ No se encontraron entradas en el blog")
        return False

    blog_folder = os.path.join(output_dir, get_blog_name(blog_url))
    os.makedirs(blog_folder, exist_ok=True)

    print(f"📚 {len(entries)} entradas encontradas")
    print(f"📁 Carpeta del blog: {blog_folder}/")

    success_count = 0
    failed = []

    for i, entry in enumerate(entries, 1):
        print(f"\n[{i}/{len(entries)}] {entry['title']}")
        ok = download_blog_post(
            entry['url'],
            output_folder=None,
            add_date_prefix=add_date_prefix,
            date_format=date_format,
            base_dir=blog_folder,
            convert_to_webp=convert_to_webp
        )
        if ok:
            success_count += 1
        else:
            failed.append(entry['url'])

    print(f"\n✅ Blog descargado: {success_count}/{len(entries)} entradas")
    print(f"📁 Guardado en: {blog_folder}/")
    if failed:
        print("⚠ Entradas fallidas:")
        for url in failed:
            print(f"   - {url}")

    return success_count > 0


def get_embed_link(src):
    """Devuelve (texto, url) para un iframe embebido (YouTube, Google Docs, etc.)"""
    m = re.search(r'youtube\.com/embed/([A-Za-z0-9_-]{11})', src)
    if not m:
        m = re.search(r'youtu\.be/([A-Za-z0-9_-]{11})', src)
    if m:
        yid = m.group(1)
        qs = parse_qs(urlparse(src).query)
        url = f'https://www.youtube.com/watch?v={yid}'
        if qs.get('t'):
            url += f"&t={qs['t'][0]}"
        elif qs.get('start'):
            url += f"&t={qs['start'][0]}"
        return 'Ver video en YouTube', url
    if 'docs.google.com' in src:
        return 'Ver documento en Google Docs', src
    return 'Ver contenido embebido', src


def replace_iframes_with_links(soup, post_body):
    """
    Reemplaza los iframes del contenido por enlaces Markdown.
    html2text descarta los iframes, perdiendo videos de YouTube o documentos
    embebidos; convertirlos a <a> permite conservarlos como enlace.
    """
    if post_body is None:
        return
    for iframe in post_body.find_all('iframe'):
        src = iframe.get('src') or iframe.get('data-src')
        if not src:
            continue
        label, url = get_embed_link(src)
        wrapper = soup.new_tag('div')
        link = soup.new_tag('a', href=url)
        link.string = label
        wrapper.append(link)
        iframe.replace_with(wrapper)


_INLINE_CODE_RE = re.compile(r'(`+)(.+?)\1')


def _mask_inline_code(line):
    """Reemplaza los tramos de código inline por marcadores para no alterarlos"""
    tokens = []

    def repl(match):
        tokens.append(match.group(0))
        return f'\x00{len(tokens) - 1}\x00'

    return _INLINE_CODE_RE.sub(repl, line), tokens


def _unmask_inline_code(line, tokens):
    return re.sub(r'\x00(\d+)\x00', lambda m: tokens[int(m.group(1))], line)


_LIST_ITEM_RE = re.compile(r'^(\s*)([*+-]|\d+\.)\s+')


def _is_indented_code(line):
    return bool(re.match(r'^(?: {4}|\t)', line)) and not _LIST_ITEM_RE.match(line)


def fix_markdown_formatting(text):
    """
    Corrige artefactos comunes de html2text en el Markdown generado:
    - Desenvuelve imágenes enlazadas: [![alt](local)](url) -> ![alt](local)
    - Quita el guion escapado al inicio de listas: "* \\- item" -> "* - item"
    - Elimina líneas vacías entre viñetas consecutivas de la misma lista
    - Elimina caracteres invisibles (conserva ZWJ de emojis)
    - Quita escapes innecesarios (\\., \\_, \\+, \\(, \\[, \\], \\-)
    - Limpia énfasis pegado a imágenes, espacios antes de puntuación,
      líneas de énfasis sueltas, encabezados vacíos y enlaces huérfanos
    - Repara marcadores ** partidos o desbalanceados
    Respetando bloques de código (``` / ~~~) y código indentado.
    """
    image_pattern = re.compile(r'\[([_*\s]*)(!\[[^\]]*\]\([^)]+\))([_*\s]*)\]\([^)]+\)[_*]?')
    list_item_re = _LIST_ITEM_RE
    unescape_re = re.compile(r'\\([._+()\[\]-])')
    image_emph_re = re.compile(r'[*_]+(!\[[^\]]*\]\([^)]+\))[*_]*')
    punct_re = re.compile(r'(\*\*|__|\*|_)[ \t]+([,.;:!?])')
    empty_link_re = re.compile(r'(?<!!)\[\]\([^)]*\)')
    invisible_re = re.compile(r'[\u200b\u200e\u200f\u202a-\u202e\ufeff]')

    def transform_inline(line):
        masked, tokens = _mask_inline_code(line)
        masked = image_pattern.sub(lambda m: m.group(2), masked)
        masked = empty_link_re.sub('', masked)
        masked = unescape_re.sub(r'\1', masked)
        masked = image_emph_re.sub(r'\1', masked)
        masked = punct_re.sub(r'\1\2', masked)
        masked = re.sub(r'^(#{1,6})[ \t]{2,}', r'\1 ', masked)
        return _unmask_inline_code(masked, tokens)

    def starts_bold_content(line):
        s = re.sub(r'^\s*(?:#{1,6}\s+|[*+-]\s+|\d+\.\s+)?', '', line)
        return s.startswith('**')

    def strip_leading_bold(line):
        m = re.match(r'^(\s*(?:#{1,6}\s+|[*+-]\s+|\d+\.\s+)?)\*\*[ ]?(.*)$', line)
        return m.group(1) + m.group(2) if m else line

    def marker_kind(match):
        return 'ordered' if match.group(2).endswith('.') else 'bullet'

    def remove_last_bold(line):
        masked, tokens = _mask_inline_code(line)
        occ = list(re.finditer(r'\*\*', masked))
        if not occ:
            return line
        m = occ[-1]
        masked = masked[:m.start()] + masked[m.end():]
        return _unmask_inline_code(masked, tokens)

    def append_marker(line, marker):
        m_end = re.search(r'([ \t]*)$', line)
        return line[:m_end.start()] + marker + m_end.group(1)

    def marker_count(masked, marker):
        cleaned = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', masked)
        cleaned = re.sub(r'\]\([^)]*\)', '', cleaned)
        if marker == '__':
            return cleaned.count('__')
        return len(re.findall(r'(?<!_)_(?!_)', cleaned))

    # Primera pasada: limpieza por línea (respetando bloques de código)
    processed = []
    in_fence = False
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            in_fence = not in_fence
            processed.append(line.rstrip())
            continue
        line = invisible_re.sub('', line)
        if not in_fence and not _is_indented_code(line):
            line = transform_inline(line)
        if line.strip() == '':
            line = ''
        processed.append(line)

    # Segunda pasada: reparar enlaces partidos o huérfanos
    repaired = []
    i = 0
    n = len(processed)
    while i < n:
        line = processed[i]
        # línea que termina en <url>[ y la siguiente empieza con ](url)
        m = re.match(r'^(.*<[^>\n]+>[*_]*)\[[ \t]*$', line)
        if m:
            j = i + 1
            while j < n and processed[j].strip() == '':
                j += 1
            if j < n:
                m2 = re.match(r'^\]\([^)\n]*\)(.*)$', processed[j])
                if m2:
                    repaired.append(m.group(1))
                    repaired.extend(processed[i + 1:j])
                    rem = m2.group(1).strip()
                    if rem:
                        repaired.append(rem)
                    i = j + 1
                    continue
        # línea que es solo '[' y la siguiente es 'url](url)'
        if re.match(r'^\s*\[\s*$', line):
            j = i + 1
            while j < n and processed[j].strip() == '':
                j += 1
            if j < n:
                m2 = re.match(r'^\s*(https?://[^\s\]]+)\]\([^)\n]+\)\s*$', processed[j])
                if m2:
                    repaired.append('<' + m2.group(1) + '>')
                    i = j + 1
                    continue
        # línea que es solo '](url)'
        if re.match(r'^\s*\]\([^)]*\)\s*$', line):
            i += 1
            continue
        repaired.append(line)
        i += 1

    # Marcar líneas de código (cercas e indentadas) tras los arreglos
    is_code = []
    in_fence = False
    for line in repaired:
        s = line.lstrip()
        if s.startswith('```') or s.startswith('~~~'):
            in_fence = not in_fence
            is_code.append(True)
            continue
        is_code.append(in_fence or _is_indented_code(line))

    # Tercera pasada: reparar negritas partidas/desbalanceadas
    lines = list(repaired)
    i = 0
    while i < len(lines):
        line = lines[i]
        if is_code[i]:
            i += 1
            continue
        masked, _ = _mask_inline_code(line)
        st = masked.strip()

        # línea que solo contiene un marcador de énfasis
        if re.match(r'^\*{2,}$', st) or re.match(r'^[*_]{2,}$', st) or re.match(r'^_{1,2}$', st):
            if '*' in st and '_' in st:
                lines[i] = ''
                i += 1
                continue
            if st.startswith('_') and '*' not in st:
                # cursiva suelta: emparejar solo con la línea de texto anterior si quedó abierta
                marker = st
                prev_idx = None
                for k in range(i - 1, -1, -1):
                    if lines[k].strip() != '':
                        prev_idx = k
                        break
                if prev_idx is not None and not is_code[prev_idx]:
                    pm, _ = _mask_inline_code(lines[prev_idx])
                    if marker_count(pm, marker) % 2 == 1:
                        lines[prev_idx] = append_marker(lines[prev_idx], marker)
                lines[i] = ''
                i += 1
                continue
            if '*' not in st:
                # marcador mixto raro (p. ej. '**_'): descartar
                lines[i] = ''
                i += 1
                continue
            marker = '**'
            prev_idx = None
            for k in range(i - 1, -1, -1):
                if lines[k].strip() != '':
                    prev_idx = k
                    break
            if prev_idx is not None and not is_code[prev_idx]:
                pm, _ = _mask_inline_code(lines[prev_idx])
                if pm.count('**') % 2 == 1:
                    pl = lines[prev_idx]
                    if starts_bold_content(pm):
                        lines[prev_idx] = append_marker(pl, marker)
                    else:
                        lines[prev_idx] = remove_last_bold(pl)
                    lines[i] = ''
                    i += 1
                    continue
            nxt_idx = None
            for k in range(i + 1, len(lines)):
                if lines[k].strip() != '':
                    nxt_idx = k
                    break
            if nxt_idx is not None and not is_code[nxt_idx]:
                nm, _ = _mask_inline_code(lines[nxt_idx])
                if nm.count('**') % 2 == 1 and not starts_bold_content(nm):
                    nl = lines[nxt_idx]
                    m_ind = re.match(r'^(\s*)', nl)
                    lines[nxt_idx] = m_ind.group(1) + marker + nl[len(m_ind.group(1)):]
                    lines[i] = ''
                    i += 1
                    continue
            lines[i] = ''
            i += 1
            continue

        count = masked.count('**')
        # línea que empieza en negrita y la siguiente empieza con ** desbalanceado
        if count % 2 == 1 and starts_bold_content(masked):
            if i + 1 < len(lines) and not is_code[i + 1]:
                nl = lines[i + 1]
                nm, _ = _mask_inline_code(nl)
                if nm.lstrip().startswith('**') and nm.strip() not in ('**', '**  ') and nm.count('**') % 2 == 1:
                    m_end = re.search(r'([ \t]*)$', line)
                    lines[i] = line[:m_end.start()] + '**' + m_end.group(1)
                    lines[i + 1] = strip_leading_bold(nl)
                    i += 2
                    continue
        # ** huérfano en una línea que no abre negrita: quitar el último
        if count % 2 == 1 and not starts_bold_content(masked):
            lines[i] = remove_last_bold(line)
            i += 1
            continue
        i += 1

    # Cuarta pasada: artefactos de negritas en línea y encabezados vacíos
    for idx, line in enumerate(lines):
        if is_code[idx] or line.strip() == '':
            continue
        masked, tokens = _mask_inline_code(line)
        # **texto****texto** -> **textotexto**
        masked = re.sub(r'\*\*([^*\n]+)\*\*\*\*([^*\n]+)\*\*', r'**\1\2**', masked)
        # **2. **Texto -> **2.** Texto
        masked = re.sub(r'\*\*(\d+\.)[ \t]+\*\*', r'**\1** ', masked)
        # )****( -> ) (
        masked = re.sub(r'([)\]}.,;:!?])\*{4,}([(\[{])', r'\1 \2', masked)
        # runs de 4+ asteriscos restantes -> **
        masked = re.sub(r'\*{4,}', '**', masked)
        # línea que abre negrita con ** impar: quitar el marcador sobrante
        if starts_bold_content(masked):
            occ = [m.start() for m in re.finditer(r'\*\*', masked)]
            if len(occ) % 2 == 1 and len(occ) >= 3:
                if re.search(r'[ \t]\*\*[ \t]*$', masked):
                    masked = re.sub(r'[ \t]\*\*([ \t]*)$', r'\1', masked)
                else:
                    pos = occ[1]
                    sep = ' '
                    if not (pos > 0 and pos + 2 < len(masked)
                            and masked[pos - 1].isalnum() and masked[pos + 2].isalnum()):
                        sep = ''
                    masked = masked[:pos] + sep + masked[pos + 2:]
        # cierre de negrita pegado a '(' -> agregar espacio
        if '**(' in masked:
            pieces = []
            last = 0
            for m in re.finditer(r'\*\*\(', masked):
                before = masked[:m.start()].count('**')
                pieces.append(masked[last:m.start()])
                pieces.append('** (' if before % 2 == 1 else '**(')
                last = m.end()
            pieces.append(masked[last:])
            masked = ''.join(pieces)
        line = _unmask_inline_code(masked, tokens)
        if re.match(r'^#{1,6}\s*[*_]*\s*$', line):
            line = ''
        if re.match(r'^\s*(?:\*{2,}|_{1,2})\s*$', line):
            line = ''
        lines[idx] = line

    # Quinta pasada: unir listas separadas por líneas vacías y normalizar blancos
    result = []
    in_fence = False
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.lstrip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            in_fence = not in_fence
            result.append(line)
            i += 1
            continue
        if not in_fence and line.strip() == '':
            if result and result[-1] == '':
                i += 1
                continue
            prev = None
            for p in reversed(result):
                if p.strip():
                    prev = p
                    break
            j = i + 1
            while j < n and lines[j].strip() == '':
                j += 1
            nxt = lines[j] if j < n else None
            if prev and nxt:
                pm = list_item_re.match(prev)
                nm = list_item_re.match(nxt)
                if pm and nm and marker_kind(pm) == marker_kind(nm):
                    i += 1
                    continue
        result.append(line)
        i += 1

    while result and result[0] == '':
        result.pop(0)
    while result and result[-1] == '':
        result.pop()

    return ('\n'.join(result) + '\n') if result else ''


def download_blog_post(url, output_folder=None, add_date_prefix=False, date_format='YYYYMMDD', base_dir="conversions", convert_to_webp=False):
    """
    Descarga una entrada de blog y la convierte a Markdown
    
    Args:
        url: URL de la entrada del blog
        output_folder: Carpeta donde guardar los archivos (opcional)
        add_date_prefix: Si es True, agrega prefijo de fecha al nombre de la carpeta
        date_format: Formato de fecha ('YYYYMMDD', 'YYYY-MM-DD')
        base_dir: Carpeta base para salidas relativas (default: conversions)
    """
    print(f"\n📥 Descargando entrada desde: {url}")
    
    try:
        # Descargar la página
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Extraer el título
        title_tag = soup.find('h3', class_='post-title')
        if not title_tag:
            title_tag = soup.find('h1', class_='post-title')
        if not title_tag:
            title_tag = soup.find('title')
        
        title = title_tag.get_text().strip() if title_tag else "Sin título"
        print(f"📄 Título: {title}")
        
        # Extraer fecha de publicación si está habilitado
        post_date = None
        if add_date_prefix:
            print("📅 Extrayendo fecha de publicación...")
            post_date = extract_publication_date(soup, url)
        
        # Crear carpeta de salida (todas las conversiones van bajo conversions/)
        if output_folder is None:
            # Generar slug desde el título
            slug = generate_slug(title)

            # Si está habilitado el prefijo de fecha, usar formato con fecha
            if add_date_prefix and post_date:
                folder_name = format_date_folder_name(post_date, slug, date_format)
            else:
                folder_name = slug

            output_folder = os.path.join(base_dir, folder_name)
        else:
            # Si se especifica una carpeta explícita, mantener rutas absolutas
            # o anclarlas a base_dir si son relativas
            if not os.path.isabs(output_folder):
                output_folder = os.path.join(base_dir, output_folder)

        if not os.path.exists(output_folder):
            os.makedirs(output_folder, exist_ok=True)
        
        images_folder = os.path.join(output_folder, "images")
        if not os.path.exists(images_folder):
            os.makedirs(images_folder)
        
        # Extraer el contenido del post
        post_body = soup.find('div', class_='post-body')
        if not post_body:
            post_body = soup.find('article')
        if not post_body:
            post_body = soup.find('div', class_='entry-content')
        
        if not post_body:
            print("❌ No se pudo encontrar el contenido del post")
            return False
        
        # Descargar imágenes y actualizar referencias
        images = post_body.find_all('img')
        print(f"\n🖼️  Encontradas {len(images)} imágenes")
        
        image_map = {}
        for idx, img in enumerate(images, 1):
            img_url = img.get('src')
            if not img_url:
                continue
            
            # Convertir URL relativa a absoluta
            img_url = urljoin(url, img_url)
            
            # Descargar imagen
            local_filename = download_image(img_url, images_folder, idx, convert_to_webp=convert_to_webp)
            
            if local_filename:
                image_map[img_url] = f"images/{local_filename}"
                # Actualizar el src en el HTML
                img['src'] = f"images/{local_filename}"
        # Asegurar que la carpeta images contenga solo archivos .webp
        # (solo si Pillow está disponible y se pidió conversión)
        if convert_to_webp and _PIL_AVAILABLE:
            for _name in os.listdir(images_folder):
                if not _name.lower().endswith('.webp'):
                    try:
                        os.remove(os.path.join(images_folder, _name))
                    except Exception:
                        pass

        # Convertir a Markdown
        print("\n📝 Convirtiendo a Markdown...")
        replace_iframes_with_links(soup, post_body)
        h = html2text.HTML2Text()
        h.ignore_links = False
        h.ignore_images = False
        h.ignore_emphasis = False
        h.body_width = 0  # No limitar el ancho
        h.unicode_snob = True
        h.escape_snob = False  # Evita escapar \(, \) en textos con paréntesis

        # Convertir el contenido y limpiar artefactos de html2text
        markdown_content = fix_markdown_formatting(h.handle(str(post_body)))

        # Construir el documento final
        final_markdown = f"# {title}\n\n"
        final_markdown += f"**Fuente:** {url}\n\n"
        final_markdown += "---\n\n"
        final_markdown += markdown_content
        
        # Guardar el archivo Markdown
        markdown_filename = os.path.join(output_folder, "README.md")
        with open(markdown_filename, 'w', encoding='utf-8') as f:
            f.write(final_markdown)
        
        print(f"\n✅ Descarga completada!")
        print(f"📁 Archivos guardados en: {output_folder}/")
        print(f"   - README.md")
        print(f"   - images/ ({len(image_map)} imágenes)")
        
        return True
    
    except requests.RequestException as e:
        print(f"❌ Error al descargar la página: {str(e)}")
        return False
    except Exception as e:
        print(f"❌ Error inesperado: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Función principal del script"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Descarga entradas de blog y las convierte a Markdown',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Ejemplos:
  python3 blog_downloader.py 'https://facilitarelsoftwarelibre.blogspot.com/2023/11/como-configurar-la-cartera-kwallet-de-KDE.html'
  python3 blog_downloader.py 'https://tu-blog.com/entrada' --add-date
  python3 blog_downloader.py 'https://tu-blog.com/entrada' --add-date --date-format YYYY-MM-DD
  python3 blog_downloader.py 'https://tu-blog.com/entrada' 'mi-carpeta'
  python3 blog_downloader.py --whole-blog 'https://tu-blog.blogspot.com/'
  python3 blog_downloader.py --whole-blog 'https://tu-blog.blogspot.com/' --add-date --max-posts 10
        '''
    )
    
    parser.add_argument('url', help='URL de la entrada del blog o del blog completo (con --whole-blog)')
    parser.add_argument('output_folder', nargs='?', help='Carpeta de salida (opcional)')
    parser.add_argument('--add-date', action='store_true', 
                        help='Agrega prefijo de fecha al nombre de la carpeta (formato: YYYYMMDD-titulo)')
    parser.add_argument('--date-format', choices=['YYYYMMDD', 'YYYY-MM-DD'], default='YYYYMMDD',
                        help='Formato de fecha para el prefijo (default: YYYYMMDD)')
    parser.add_argument('--whole-blog', action='store_true',
                        help='Descarga todas las entradas del blog indicado en la URL')
    parser.add_argument('--max-posts', type=int,
                        help='Número máximo de entradas a descargar (solo con --whole-blog)')
    parser.add_argument('--no-webp', action='store_true',
                        help='Desactiva la conversión de imágenes a WebP (por defecto se convierten)')
    
    args = parser.parse_args()
    
    if args.whole_blog:
        output_dir = "conversions"
        if args.output_folder:
            output_dir = args.output_folder if os.path.isabs(args.output_folder) else os.path.join("conversions", args.output_folder)
        success = download_blog(
            args.url,
            output_dir=output_dir,
            add_date_prefix=args.add_date,
            date_format=args.date_format,
            max_posts=args.max_posts,
            convert_to_webp=not args.no_webp
        )
    else:
        success = download_blog_post(
            args.url, 
            args.output_folder,
            add_date_prefix=args.add_date,
            date_format=args.date_format,
            convert_to_webp=not args.no_webp
        )
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
