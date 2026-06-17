#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EhTagTranslation 标签中译服务（GitHub 拉取 + 本地缓存）。"""

from __future__ import (unicode_literals, division, absolute_import, print_function)

import gzip
import json
import os
from datetime import datetime, timedelta
from typing import Dict, List, Optional

__license__ = 'GPL v3'

# EhTagTranslation 发布镜像（db.text.json.gz）
_RELEASE_URL = (
    'https://raw.githubusercontent.com/EhTagTranslation/DatabaseReleases/'
    'master/db.text.json.gz'
)
_CACHE_TTL_HOURS = 24

# 映射到 Calibre 字段的 namespace
_NS_AUTHORS = 'artist'
_NS_PUBLISHER = 'group'
_NS_LANGUAGE = 'language'

# nhentai category → EhTag reclass
_NAMESPACE_MAPPING: Dict[str, str] = {
    'category': 'reclass',
    'parody': 'parody',
    'character': 'character',
    'group': 'group',
    'artist': 'artist',
    'female': 'female',
    'male': 'male',
    'mixed': 'mixed',
    'other': 'other',
    'cosplayer': 'cosplayer',
    'location': 'location',
    'language': 'language',
    'translator': 'translator',
    'digital': 'digital',
}

_HARDCODED_TRANSLATIONS: Dict[str, Dict[str, str]] = {
    'rows': {
        'translator': '翻译',
        'digital': '数字',
    },
    'translator': {
        'ehnd': 'EHND',
        'c.c': 'C.C',
        'fakku': 'Fakku',
        'irodori': 'Irodori',
        'project-h': 'Project-H',
    },
    'digital': {
        'version': '版本',
        'original': '原版',
        'scan': '扫描版',
        'web': '网页版',
        'digital': '数字版',
    },
}


def _parse_db(raw_json: bytes) -> Dict[str, Dict[str, str]]:
    """解析 db.text.json 为 {namespace: {raw_tag: translated_name}}。"""
    result: Dict[str, Dict[str, str]] = {}
    root = json.loads(raw_json.decode('utf-8'))
    for ns_block in root.get('data', []):
        ns = ns_block.get('namespace', '')
        ns_data = ns_block.get('data', {})
        mapping: Dict[str, str] = {}
        for raw_tag, tag_info in ns_data.items():
            name = tag_info.get('name', '') if isinstance(tag_info, dict) else str(tag_info)
            if name:
                mapping[raw_tag] = name
        result[ns] = mapping
    return result


class TranslationService:
    """从 GitHub 拉取 EhTag 翻译并缓存，供 Metadata 就地中译。"""

    def __init__(self, cache_dir: str, log=None):
        self.cache_dir = cache_dir
        self.log = log
        self.cache_file = os.path.join(cache_dir, 'translation_cache.json')
        self._ttl = timedelta(hours=_CACHE_TTL_HOURS)
        self._db: Dict[str, Dict[str, str]] = {}
        self._loaded = False

    def load(self, browser=None, proxy: Optional[Dict] = None) -> bool:
        """从缓存或 GitHub 加载翻译表。"""
        cached = self._load_cache()

        if not self._needs_refresh(cached):
            self._db = cached.get('data', {})
            self._loaded = bool(self._db)
            return self._loaded

        if browser is None:
            self._db = cached.get('data', {})
            self._loaded = bool(self._db)
            return self._loaded

        return self._fetch(browser, cached.get('etag'), proxy)

    def translate_tags_only(self, mi) -> None:
        """仅翻译 mi.tags，不修改 authors / publisher。"""
        if not self._loaded or not self._db:
            return
        mi.tags = self._translate_tag_list(mi.tags)

    def translate(self, mi) -> None:
        """翻译 tags、authors、publisher；不写入 mi.languages；跳过 language 标签。"""
        if not self._loaded or not self._db:
            return

        translated_tags: List[str] = []
        authors: List[str] = []
        groups: List[str] = []

        for tag in mi.tags:
            parts = tag.split(':', 1)
            if len(parts) == 1:
                name = self._lookup('reclass', parts[0], parts[0])
                translated_tags.append(name)
                continue

            ns_raw, raw_value = parts[0].strip(), parts[1].strip()

            if ns_raw == _NS_LANGUAGE:
                continue

            for raw in raw_value.split(','):
                raw = raw.strip()
                ns_lookup = self._resolve_lookup_namespace(ns_raw, raw)
                name = self._lookup(ns_lookup, raw, raw)

                if ns_raw == _NS_AUTHORS:
                    authors.append(name)
                elif ns_raw == _NS_PUBLISHER:
                    groups.append(name)
                else:
                    ns_display = self._lookup('rows', ns_lookup, ns_lookup)
                    translated_tags.append(f'{ns_display}:{name}')

        if authors:
            mi.authors = authors
        if groups:
            mi.publisher = '&'.join(groups)
        mi.tags = translated_tags

    def _translate_tag_list(self, tags: List[str]) -> List[str]:
        """翻译内容 tag 列表（跳过 language / artist / group 注入项）。"""
        translated: List[str] = []
        for tag in tags:
            parts = tag.split(':', 1)
            if len(parts) == 1:
                translated.append(self._lookup('reclass', parts[0], parts[0]))
                continue

            ns_raw, raw_value = parts[0].strip(), parts[1].strip()
            if ns_raw in (_NS_LANGUAGE, _NS_AUTHORS, _NS_PUBLISHER):
                continue

            for raw in raw_value.split(','):
                raw = raw.strip()
                ns_lookup = self._resolve_lookup_namespace(ns_raw, raw)
                name = self._lookup(ns_lookup, raw, raw)
                ns_display = self._lookup('rows', ns_lookup, ns_lookup)
                translated.append(f'{ns_display}:{name}')
        return translated

    def strip_female_tag_prefix(self, tags: List[str]) -> List[str]:
        """移除翻译后女性标签的 namespace 前缀（如「女性:眼镜」→「眼镜」）。"""
        if not self._loaded or not self._db:
            return tags
        female_label = self._lookup('rows', 'female', '女性')
        prefix = f'{female_label}:'
        return [tag[len(prefix):] if tag.startswith(prefix) else tag for tag in tags]

    def _has_in_namespace(self, namespace: str, raw: str) -> bool:
        """EhTag 库中是否存在该 namespace 下的 raw 条目。"""
        ns_data = self._db.get(namespace, {})
        if raw in ns_data:
            return True
        raw_lower = raw.lower()
        return any(k.lower() == raw_lower for k in ns_data)

    def _resolve_lookup_namespace(self, ns_raw: str, raw: str) -> str:
        """解析 EhTag 查找用的 namespace。

        nhentai 常把男女/混合/其他向标签放在 type=tag 下，需映射到
        female / male / mixed / other。
        """
        if ns_raw in ('tag', 'mixed'):
            for candidate in ('female', 'male', 'mixed', 'other'):
                if self._has_in_namespace(candidate, raw):
                    return candidate
            return ns_raw
        return _NAMESPACE_MAPPING.get(ns_raw, ns_raw)

    def lookup(self, namespace: str, raw: str, default: str = None) -> str:
        """公开的单条标签查找（如 series 的 parody 中译）。"""
        if default is None:
            default = raw
        return self._lookup(namespace, raw, default)

    def _lookup(self, namespace: str, raw: str, default: str) -> str:
        if namespace in _HARDCODED_TRANSLATIONS:
            hc_data = _HARDCODED_TRANSLATIONS[namespace]
            if raw in hc_data:
                return hc_data[raw]
            raw_lower = raw.lower()
            for k, v in hc_data.items():
                if k.lower() == raw_lower:
                    return v

        ns_data = self._db.get(namespace, {})
        if raw in ns_data:
            return ns_data[raw]
        raw_lower = raw.lower()
        for k, v in ns_data.items():
            if k.lower() == raw_lower:
                return v
        return default

    def _needs_refresh(self, cached: Dict) -> bool:
        if not cached or 'cached_at' not in cached:
            return True
        try:
            cached_time = datetime.fromisoformat(cached['cached_at'])
            return datetime.now() - cached_time > self._ttl
        except (ValueError, KeyError):
            return True

    def _load_cache(self) -> Dict:
        if not os.path.exists(self.cache_file):
            return {}
        try:
            with open(self.cache_file, 'r', encoding='utf-8') as fh:
                return json.load(fh)
        except (IOError, json.JSONDecodeError) as exc:
            if self.log:
                self.log.error(f'读取翻译缓存失败: {exc}')
            return {}

    def _save_cache(self, data: Dict, etag: Optional[str]) -> None:
        cache_data = {
            'data': data,
            'etag': etag,
            'cached_at': datetime.now().isoformat(),
        }
        os.makedirs(self.cache_dir, exist_ok=True)
        tmp = self.cache_file + '.tmp'
        try:
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(cache_data, fh, ensure_ascii=False)
            if os.path.exists(self.cache_file):
                os.remove(self.cache_file)
            os.rename(tmp, self.cache_file)
        except IOError as exc:
            if self.log:
                self.log.error(f'保存翻译缓存失败: {exc}')
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def _fetch(self, browser, etag: Optional[str], proxy: Optional[Dict]) -> bool:
        try:
            br = browser.clone_browser()
            if proxy:
                br.set_proxies(proxies=proxy, proxy_bypass=lambda h: False)

            headers = [('Accept-Encoding', 'gzip')]
            if etag:
                headers.append(('If-None-Match', etag))
            br.addheaders = headers

            response = br.open_novisit(_RELEASE_URL, timeout=60)
            status = getattr(response, 'getcode', lambda: 200)()
            raw_bytes = response.read()
            new_etag = None
            info = getattr(response, 'info', lambda: None)()
            if info:
                new_etag = info.get('ETag') or info.get('etag')

            if status == 304:
                cached = self._load_cache()
                self._db = cached.get('data', {})
                self._loaded = bool(self._db)
                self._save_cache(self._db, etag)
                return self._loaded

            try:
                decompressed = gzip.decompress(raw_bytes)
            except (OSError, EOFError):
                decompressed = raw_bytes

            self._db = _parse_db(decompressed)
            self._loaded = bool(self._db)
            self._save_cache(self._db, new_etag)
            if self.log:
                self.log.info(
                    f'已加载 {sum(len(v) for v in self._db.values())} 条 EhTag 翻译'
                )
            return self._loaded

        except Exception as exc:  # noqa: BLE001
            if self.log:
                self.log.error(f'拉取 EhTag 翻译失败: {exc}')
            cached = self._load_cache()
            self._db = cached.get('data', {})
            self._loaded = bool(self._db)
            return self._loaded
