#!/usr/bin/env python3
"""
Script para descargar entradas de blog de Blogger a Markdown
Descarga el contenido y las imágenes, organizándolas en carpetas
"""

import requests
from bs4 import BeautifulSoup
import os
import re
from urllib.parse import urljoin, urlparse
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

def download_image(img_url, images_folder, index):
    """Descarga una imagen y retorna el nombre del archivo local"""
    try:
        response = requests.get(img_url, timeout=10)
        response.raise_for_status()
        
        # Obtener extensión del archivo
        parsed_url = urlparse(img_url)
        path = parsed_url.path
        ext = os.path.splitext(path)[1]
        
        # Si no hay extensión, intentar obtenerla del Content-Type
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
                ext = '.jpg'  # Por defecto
        
        # Crear nombre de archivo
        filename = f"image_{index:03d}{ext}"
        filepath = os.path.join(images_folder, filename)
        
        # Guardar imagen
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
                  date_format='YYYYMMDD', max_posts=None):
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
            base_dir=blog_folder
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


def fix_markdown_formatting(text):
    """
    Corrige artefactos comunes de html2text en el Markdown generado:
    - Desenvuelve imágenes enlazadas: [![alt](local)](url) -> ![alt](local)
    - Quita el guion escapado al inicio de listas: "* \\- item" -> "* - item"
    - Elimina líneas vacías entre viñetas consecutivas de la misma lista
    """
    image_pattern = re.compile(r'\[([_*\s]*)(!\[[^\]]*\]\([^)]+\))([_*\s]*)\]\([^)]+\)[_*]?')
    list_item_re = re.compile(r'^(\s*)([*+-]|\d+\.)\s+')

    def marker_kind(match):
        return 'ordered' if match.group(2).endswith('.') else 'bullet'

    # Primera pasada: imágenes y guiones escapados (respetando bloques de código)
    processed = []
    in_code = False
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            in_code = not in_code
            processed.append(line)
            continue
        if not in_code:
            line = image_pattern.sub(lambda m: m.group(2), line)
            line = re.sub(r'^(\s*(?:[*+-]|\d+\.)\s+)\\-', r'\1-', line)
        processed.append(line)

    # Segunda pasada: unir listas separadas por líneas vacías
    result = []
    in_code = False
    i = 0
    n = len(processed)
    while i < n:
        line = processed[i]
        stripped = line.lstrip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            in_code = not in_code
            result.append(line)
            i += 1
            continue
        if not in_code and line.strip() == '':
            prev = None
            for p in reversed(result):
                if p.strip():
                    prev = p
                    break
            j = i + 1
            while j < n and processed[j].strip() == '':
                j += 1
            nxt = processed[j] if j < n else None
            if prev and nxt:
                pm = list_item_re.match(prev)
                nm = list_item_re.match(nxt)
                if pm and nm and marker_kind(pm) == marker_kind(nm):
                    i += 1
                    continue
        result.append(line)
        i += 1

    return '\n'.join(result)


def download_blog_post(url, output_folder=None, add_date_prefix=False, date_format='YYYYMMDD', base_dir="conversions"):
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
            local_filename = download_image(img_url, images_folder, idx)
            
            if local_filename:
                image_map[img_url] = f"images/{local_filename}"
                # Actualizar el src en el HTML
                img['src'] = f"images/{local_filename}"
        
        # Convertir a Markdown
        print("\n📝 Convirtiendo a Markdown...")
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
            max_posts=args.max_posts
        )
    else:
        success = download_blog_post(
            args.url, 
            args.output_folder,
            add_date_prefix=args.add_date,
            date_format=args.date_format
        )
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
