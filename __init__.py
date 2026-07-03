#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nhentai 元数据源 Calibre 插件。

从 nhentai.net 官方 API v2 下载元数据与封面。
"""

from __future__ import (unicode_literals, division, absolute_import, print_function)

__license__ = 'GPL v3'
__docformat__ = 'restructuredtext en'

import importlib.util
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

from calibre.ebooks.metadata.book.base import Metadata
from calibre.ebooks.metadata.sources.base import Source, Option

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    from calibre import _
except ImportError:
    def _(text):
        return text


def import_local_module(module_name, class_names):
    """从插件目录加载本地模块（兼容 zip 安装与开发目录）。"""
    plugin_dir = os.path.dirname(os.path.abspath(__file__))
    if plugin_dir not in sys.path:
        sys.path.insert(0, plugin_dir)
    try:
        module = __import__(module_name, fromlist=class_names)
        return tuple(getattr(module, name) for name in class_names)
    except ImportError:
        module_path = os.path.join(plugin_dir, f'{module_name}.py')
        spec = importlib.util.spec_from_file_location(module_name, module_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return tuple(getattr(module, name) for name in class_names)


(
    NetworkClient,
    ProxyConfig,
    TranslationService,
    NhentaiClient,
    get_tags_by_type,
    build_media_url,
    GalleryDetail,
) = import_local_module(
    'net', ['NetworkClient']
) + import_local_module(
    'proxy', ['ProxyConfig']
) + import_local_module(
    'translation', ['TranslationService']
) + import_local_module(
    'nhentai_client', ['NhentaiClient', 'get_tags_by_type', 'build_media_url']
) + import_local_module(
    'nhentai_models', ['GalleryDetail']
)

# nhentai 图库 URL
NHENTAI_URL_RE = re.compile(r'https?://nhentai\.net/g/(\d+)/?', re.IGNORECASE)
# API 搜索一次取 25 条；从中筛出前 3 个标题匹配用于合并 tags
SEARCH_PAGE_SIZE = 25
SEARCH_MERGE_LIMIT = 3


def query_has_cjk(query: str) -> bool:
    """判断 query 是否含 CJK 字符（汉字/假名/韩文）。"""
    if not query:
        return False
    for ch in query:
        code = ord(ch)
        if (
            0x4E00 <= code <= 0x9FFF
            or 0x3040 <= code <= 0x309F
            or 0x30A0 <= code <= 0x30FF
            or 0xAC00 <= code <= 0xD7AF
        ):
            return True
    return False


def clean_search_query(query: str, strip_terms: str = '') -> str:
    """按配置清洗搜索词。"""
    original = (query or '').strip()
    cleaned = original
    for term in (strip_terms or '').split(','):
        term = term.strip()
        if term:
            cleaned = cleaned.replace(term, '')
    cleaned = cleaned.strip()
    return cleaned or original


def gallery_has_japanese(gallery: GalleryDetail) -> bool:
    """判断图库是否包含日语 language 标签。"""
    return 'japanese' in get_tags_by_type(gallery, 'language')


def gallery_has_chinese(gallery: GalleryDetail) -> bool:
    """判断图库是否包含中文 language 标签。"""
    return 'chinese' in get_tags_by_type(gallery, 'language')


def gallery_has_chinese_or_japanese(gallery: GalleryDetail) -> bool:
    """判断图库是否含中文或日语 language 标签。"""
    return gallery_has_chinese(gallery) or gallery_has_japanese(gallery)


def gallery_language_rank(gallery: GalleryDetail) -> int:
    """语言优先级：中文(0) > 日语(1) > 其他(2)。"""
    langs = set(get_tags_by_type(gallery, 'language'))
    if 'chinese' in langs:
        return 0
    if 'japanese' in langs:
        return 1
    return 2


def pick_primary_gallery(galleries: List[GalleryDetail]) -> GalleryDetail:
    """在匹配结果中按语言优先级选取主图库。"""
    return min(galleries, key=gallery_language_rank)


def resolve_series_name(gallery: GalleryDetail) -> Optional[str]:
    """唯一非 original 的 parody → series；否则 None。"""
    parodies = [
        name for name in get_tags_by_type(gallery, 'parody')
        if name.lower() != 'original'
    ]
    if len(parodies) == 1:
        return parodies[0]
    return None


def merge_tag_strings(galleries: List[GalleryDetail], series_parody: Optional[str]) -> List[str]:
    """合并多个图库的 tags（不含 artist/group/language；已进 series 的 parody 除外）。"""
    seen: set[Tuple[str, str]] = set()
    merged: List[str] = []
    for gallery in galleries:
        for tag in gallery.tags:
            if tag.type in ('artist', 'group', 'language'):
                continue
            if series_parody and tag.type == 'parody' and tag.name == series_parody:
                continue
            key = (tag.type, tag.name)
            if key in seen:
                continue
            seen.add(key)
            merged.append(f'{tag.type}:{tag.name}')
    return merged


def should_update_title(query_is_english: bool, has_localized_match: bool) -> bool:
    """英文搜索且命中含中文/日语 language 的图库时更新书名。"""
    return query_is_english and has_localized_match


def pick_title_gallery(
    matched_galleries: List[GalleryDetail],
    primary: GalleryDetail,
) -> GalleryDetail:
    """取用于书名的图库：优先主图库；否则按中文 → 日语在匹配列表中选取。"""
    if gallery_has_chinese_or_japanese(primary):
        return primary
    for gallery in matched_galleries:
        if gallery_has_chinese(gallery):
            return gallery
    for gallery in matched_galleries:
        if gallery_has_japanese(gallery):
            return gallery
    return primary


def resolve_authors_publisher(
    artists: List[str],
    groups: List[str],
    current_authors: Optional[List[str]] = None,
) -> Tuple[List[str], Optional[str], bool]:
    """解析作者与社团字段。

    无 artist 仅有 group 时，将社团视为作者（一人社团）；此时不写 publisher。
    两者皆无且 Calibre 已有作者时，保留原作者。
    返回 (authors, publisher, group_as_author)。
    """
    if artists:
        publisher = '&'.join(groups) if groups else None
        return artists, publisher, False
    if groups:
        return list(groups), None, True
    if current_authors:
        return list(current_authors), None, False
    return ['Unknown'], None, False


def gallery_to_metadata(
    gallery: GalleryDetail,
    *,
    current_title: str = '',
    current_authors: Optional[List[str]] = None,
    update_title: bool = False,
    title_gallery: Optional[GalleryDetail] = None,
    merged_tags: Optional[List[str]] = None,
    cover_url: Optional[str] = None,
) -> Metadata:
    """将图库详情转换为 Calibre 元数据对象。"""
    artists = get_tags_by_type(gallery, 'artist')
    groups = get_tags_by_type(gallery, 'group')
    series_name = resolve_series_name(gallery)
    authors, publisher, _ = resolve_authors_publisher(
        artists, groups, current_authors,
    )

    if update_title:
        src = title_gallery or gallery
        title = src.title.pretty or src.title.japanese or src.title.english
    else:
        title = current_title or gallery.title.japanese or gallery.title.pretty or gallery.title.english

    tags = merged_tags if merged_tags is not None else merge_tag_strings([gallery], series_name)

    mi = Metadata(title, authors)
    if publisher:
        mi.publisher = publisher
    if series_name:
        mi.series = series_name
    mi.tags = tags
    mi.identifiers = {'nhentai': str(gallery.id)}
    if cover_url:
        mi.has_nhentai_cover = cover_url
    return mi


class Nhentai(Source):
    """nhentai 元数据源插件。"""

    name = 'nhentai Galleries'
    author = 'originalMemory'
    version = (1, 1, 0)
    minimum_calibre_version = (9, 0, 0)
    description = _('从 nhentai.net 下载元数据与封面（官方 API v2）')

    capabilities = frozenset(['identify', 'cover'])
    touched_fields = frozenset([
        'title', 'authors', 'publisher', 'series', 'tags', 'identifier:nhentai',
    ])
    supports_gzip_transfer_encoding = True
    cached_cover_url_is_reliable = True

    NHENTAI_GALLERY_URL = 'https://nhentai.net/g/%s/'

    options = (
        Option('nhentai_api_key', 'string', None,
               _('nhentai API Key'),
               _('在 https://nhentai.net/user/settings#apikeys 生成；请求头 Authorization: Key …')),
        Option('translate_tags', 'bool', False,
               _('标签翻译为中文'),
               _('从 GitHub EhTagTranslation 拉取翻译，本地缓存 24 小时')),
        Option('strip_female_tag_prefix', 'bool', False,
               _('移除女性标签前缀'),
               _('中译后去掉 tags 里「女性:」前缀，仅保留译名（需开启标签翻译）')),
        Option('search_strip_terms', 'string', '',
               _('搜索删除词'),
               _('搜索前删除这些文本，英文逗号分隔，例如：黑白版,全彩版')),
        Option('use_proxy', 'bool', False,
               _('使用代理'),
               _('为所有请求启用代理')),
        Option('proxy_url', 'string', None,
               _('代理 URL'),
               _('格式：[user:pass@]host:port 或 http://host:port')),
    )

    def __init__(self, *args, **kwargs):
        Source.__init__(self, *args, **kwargs)
        self._init_services()

    def _get_cache_directory(self) -> str:
        """获取可写缓存目录（插件 zip 运行时用 Calibre 配置目录）。"""
        import tempfile
        if getattr(self, 'plugin_path', None):
            try:
                from calibre.utils.config import config_dir
                cache_dir = os.path.join(config_dir, 'plugins', 'nhentai_metadata', 'cache')
                os.makedirs(cache_dir, exist_ok=True)
                return cache_dir
            except ImportError:
                temp_dir = os.path.join(tempfile.gettempdir(), 'calibre_nhentai_cache')
                os.makedirs(temp_dir, exist_ok=True)
                return temp_dir
        cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.cache')
        os.makedirs(cache_dir, exist_ok=True)
        return cache_dir

    def _init_services(self):
        self.net = NetworkClient(self.browser, rate_limit_seconds=1.0)
        self.proxy_config = ProxyConfig(
            self.prefs.get('proxy_url') if self.prefs.get('use_proxy') else None
        )
        self.translation = TranslationService(self._get_cache_directory(), log=None)

    def _get_client(self, log) -> Optional[NhentaiClient]:
        """按当前配置创建 API 客户端。"""
        api_key = (self.prefs.get('nhentai_api_key') or '').strip()
        if not api_key:
            log.error('未配置 nhentai API Key，请在插件设置中填写 nhentai_api_key')
            return None
        return NhentaiClient(api_key, self.net, log=log)

    def _proxy(self):
        return self.proxy_config.get_proxy_dict()

    def _build_metadata(
        self,
        primary: GalleryDetail,
        matched_galleries: List[GalleryDetail],
        *,
        current_title: str,
        current_authors: Optional[List[str]],
        query_is_english: bool,
        cover_url: str,
        log,
    ) -> Metadata:
        """构建 Metadata 并应用中译。"""
        has_localized_match = any(
            gallery_has_chinese_or_japanese(g) for g in matched_galleries
        )
        update_title = should_update_title(query_is_english, has_localized_match)
        title_gallery = pick_title_gallery(matched_galleries, primary)
        series_name = resolve_series_name(primary)
        merged_tags = merge_tag_strings(matched_galleries, series_name)

        mi = gallery_to_metadata(
            primary,
            current_title=current_title,
            current_authors=current_authors,
            update_title=update_title,
            title_gallery=title_gallery,
            merged_tags=merged_tags,
            cover_url=cover_url,
        )

        raw_artists = get_tags_by_type(primary, 'artist')
        raw_groups = get_tags_by_type(primary, 'group')
        _, raw_publisher, group_as_author = resolve_authors_publisher(
            raw_artists, raw_groups, current_authors,
        )
        raw_series = series_name
        self._apply_translation(
            mi, raw_artists, raw_groups, raw_publisher, group_as_author, raw_series, log,
        )
        return mi

    def identify(self, log, result_queue, abort, title=None, authors=None,
                 identifiers=None, timeout=30):
        """元数据识别入口。"""
        self.translation.log = log
        identifiers = identifiers or {}
        current_title = title or ''
        current_authors = list(authors) if authors else []
        search_query = clean_search_query(
            current_title, self.prefs.get('search_strip_terms') or '',
        )
        query_is_english = not query_has_cjk(search_query)

        client = self._get_client(log)
        if client is None:
            return

        proxy = self._proxy()
        matched_galleries: List[GalleryDetail] = []

        # 1. identifier 或 URL 精确匹配
        gallery_id = identifiers.get('nhentai')
        if not gallery_id and current_title:
            url_match = NHENTAI_URL_RE.match(current_title.strip())
            if url_match:
                gallery_id = url_match.group(1)

        if gallery_id:
            try:
                gid = int(gallery_id)
                if client.gallery_exists(gid, proxy=proxy, timeout=timeout, abort=abort):
                    matched_galleries = [
                        client.get_gallery(gid, proxy=proxy, timeout=timeout, abort=abort)
                    ]
            except (ValueError, TypeError) as exc:
                log.error(f'无效的 nhentai identifier: {gallery_id} ({exc})')
                return
        elif search_query:
            matched_galleries = self._resolve_galleries(
                client, search_query, log, proxy=proxy, timeout=timeout, abort=abort,
            )
        else:
            log.error('缺少足够信息：请提供书名或 nhentai identifier/URL')
            return

        if not matched_galleries:
            log.error('未找到匹配的 nhentai 图库')
            return

        if abort.is_set():
            return

        try:
            primary = pick_primary_gallery(matched_galleries)
            cdn = client.get_cdn_config(proxy=proxy, timeout=timeout, abort=abort)
            cover_url = build_media_url(cdn, primary.cover.path, thumb=True)
            mi = self._build_metadata(
                primary,
                matched_galleries,
                current_title=current_title,
                current_authors=current_authors,
                query_is_english=query_is_english,
                cover_url=cover_url,
                log=log,
            )
            identifier = mi.identifiers.get('nhentai')
            if identifier and cover_url:
                self.cache_identifier_to_cover_url(identifier, cover_url)
            result_queue.put(mi)
        except Exception as exc:
            log.exception(f'处理图库元数据失败: {exc}')

    def _resolve_galleries(
        self,
        client: NhentaiClient,
        query: str,
        log,
        *,
        proxy,
        timeout,
        abort,
        match_limit: int = SEARCH_MERGE_LIMIT,
    ) -> List[GalleryDetail]:
        """搜索一页（25 条），从中筛出前 match_limit 个标题匹配项。"""
        query_is_english = not query_has_cjk(query)
        try:
            search_result = client.search_galleries(
                query,
                per_page=SEARCH_PAGE_SIZE,
                proxy=proxy,
                timeout=timeout,
                abort=abort,
            )
        except Exception as exc:
            log.error(f'nhentai 搜索失败: {exc}')
            return []

        if not search_result.result:
            return []

        galleries: List[GalleryDetail] = []
        query_lower = query.lower()

        # 遍历 API 返回的全部 25 条，收集前 match_limit 个标题匹配
        for item in search_result.result:
            if query_is_english:
                english = item.english_title or ''
                if query_lower not in english.lower():
                    continue
            else:
                jp_title = item.japanese_title or ''
                if query not in jp_title:
                    continue
            try:
                galleries.append(
                    client.get_gallery(item.id, proxy=proxy, timeout=timeout, abort=abort)
                )
            except Exception as exc:
                log.warning(f'获取图库 {item.id} 详情失败: {exc}')
                continue
            if len(galleries) >= match_limit:
                break
        return galleries

    def _apply_translation(
        self,
        mi: Metadata,
        raw_artists: List[str],
        raw_groups: List[str],
        raw_publisher: Optional[str],
        group_as_author: bool,
        raw_series: Optional[str],
        log,
    ) -> None:
        """可选 EhTag 中译：作者、社团、tags、series（不写入 Calibre 语言字段）。"""
        if not self.prefs.get('translate_tags'):
            return

        if not self.translation._loaded:
            self.translation.load(self.browser, self._proxy())

        saved_tags = [t for t in mi.tags if not t.startswith('language:')]

        if group_as_author:
            mi.authors = [
                self.translation.lookup('group', g, g) for g in raw_groups
            ]
            mi.tags = saved_tags
            self.translation.translate_tags_only(mi)
        else:
            extra_tags: List[str] = []
            for author in raw_artists:
                if author:
                    extra_tags.append(f'artist:{author}')
            if raw_publisher:
                for group in raw_publisher.split('&'):
                    group = group.strip()
                    if group:
                        extra_tags.append(f'group:{group}')
            mi.tags = extra_tags + saved_tags
            self.translation.translate(mi)

        if raw_series and self.translation._loaded:
            mi.series = self.translation.lookup('parody', raw_series, raw_series)

        if self.prefs.get('strip_female_tag_prefix'):
            mi.tags = self.translation.strip_female_tag_prefix(mi.tags)

    def download_cover(self, log, result_queue, abort, title=None, authors=None,
                       identifiers=None, timeout=30, get_best_cover=False):
        """下载封面图片。"""
        identifiers = identifiers or {}
        cached_url = self.get_cached_cover_url(identifiers)
        if not cached_url or abort.is_set():
            return

        try:
            headers = {
                'User-Agent': NhentaiClient.DEFAULT_USER_AGENT,
                'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8',
                'Referer': 'https://nhentai.net/',
            }
            resp = self.net.request(
                cached_url,
                headers=headers,
                proxy=self._proxy(),
                timeout=timeout,
                abort=abort,
            )
            cdata = resp.read()
            if not cdata:
                return
            cdata = self._convert_cover_to_jpeg(cdata, log)
            result_queue.put((self, cdata))
        except Exception as exc:
            log.exception(f'封面下载失败: {exc}')

    def get_cached_cover_url(self, identifiers: Dict) -> Optional[str]:
        db = identifiers.get('nhentai')
        if db:
            return self.cached_identifier_to_cover_url(db)
        return None

    def get_book_url(self, identifiers: Dict):
        db = identifiers.get('nhentai')
        if not db:
            return None
        return ('nhentai', db, self.NHENTAI_GALLERY_URL % db)

    def _convert_cover_to_jpeg(self, image_data: bytes, log) -> bytes:
        """非 JPEG 封面转为 JPEG（Calibre 兼容）。"""
        if not image_data or image_data[:2] == b'\xff\xd8':
            return image_data
        if not PIL_AVAILABLE:
            log.warning('未安装 PIL，无法转换非 JPEG 封面')
            return image_data
        try:
            from io import BytesIO
            img = Image.open(BytesIO(image_data))
            if img.format == 'JPEG':
                return image_data
            if img.mode in ('RGBA', 'LA', 'P'):
                if img.mode == 'RGBA':
                    background = Image.new('RGB', img.size, (255, 255, 255))
                    background.paste(img, mask=img.split()[3])
                    img = background
                else:
                    img = img.convert('RGB')
            elif img.mode != 'RGB':
                img = img.convert('RGB')
            output = BytesIO()
            img.save(output, format='JPEG', quality=85, optimize=True)
            return output.getvalue()
        except Exception as exc:
            log.warning(f'封面格式转换失败: {exc}')
            return image_data
